"""Hang/crash containment for trusted Python. This is NOT a security sandbox."""

from __future__ import annotations

import base64
import contextlib
import io
import json
import math
import os
import queue
import signal
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import asdict

LIMIT = 32 * 1024**2
MEMORY = 6 * 1024**3


def _linux_limits():
    import ctypes as ct
    import resource

    resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_FSIZE, (LIMIT, LIMIT))
    resource.setrlimit(resource.RLIMIT_NPROC, (1024, 1024))
    # Disallow creating further processes, including when running as root.
    # Allow native kernel threads (CLONE_THREAD). clone3 falls back to clone.
    lib = ct.CDLL("libseccomp.so.2")

    class Cmp(ct.Structure):
        _fields_ = [
            ("arg", ct.c_uint),
            ("op", ct.c_uint),
            ("mask", ct.c_uint64),
            ("value", ct.c_uint64),
        ]

    lib.seccomp_init.restype = ct.c_void_p
    ctx = ct.c_void_p(lib.seccomp_init(0x7FFF0000))
    if not ctx:
        raise OSError("no syscall filter")
    try:
        for call in (b"fork", b"vfork", b"clone", b"clone3"):
            nr = lib.seccomp_syscall_resolve_name(call)
            if nr < 0:
                continue
            cmp = Cmp(0, 7, 0x10000, 0)
            if lib.seccomp_rule_add_array(
                ctx,
                0x50000 | (38 if call == b"clone3" else 1),
                nr,
                int(call == b"clone"),
                ct.byref(cmp),
            ):
                raise OSError("cannot limit child processes")
        if lib.seccomp_load(ctx):
            raise OSError("cannot activate child process limits")
    finally:
        lib.seccomp_release(ctx)


def _windows_job(proc):
    import win32api
    import win32job as jobs
    import win32con

    job = jobs.CreateJobObject(None, "")
    kind = jobs.JobObjectExtendedLimitInformation
    info = jobs.QueryInformationJobObject(job, kind)
    info["BasicLimitInformation"].update(
        LimitFlags=jobs.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        | jobs.JOB_OBJECT_LIMIT_ACTIVE_PROCESS
        | jobs.JOB_OBJECT_LIMIT_JOB_MEMORY,
        ActiveProcessLimit=1,
    )
    info["JobMemoryLimit"] = MEMORY
    jobs.SetInformationJobObject(job, kind, info)
    handle = win32api.OpenProcess(
        win32con.PROCESS_SET_QUOTA | win32con.PROCESS_TERMINATE, False, proc.pid
    )
    try:
        jobs.AssignProcessToJobObject(job, handle)
    finally:
        win32api.CloseHandle(handle)
    return job


def _one(step, terminal):
    import cadquery as cq
    from .geometry import current_shape, measure
    from .types import Snapshot

    started = time.perf_counter()
    ns = {"cq": cq, "cadquery": cq, "math": math, "__name__": "__main__"}
    snap = Snapshot(step, False)
    try:
        exec(compile(step.prefix_source, "<candidate>", "exec", dont_inherit=True), ns)
    except BaseException as err:
        snap.failure_kind = "exception"
        snap.error = f"{type(err).__name__}: {err}"[:1000]
    else:
        try:
            shape = current_shape(ns.get(step.target))
            if shape is not None and not shape.isNull() and shape.Volume() > 0:
                snap.props = measure(shape)
                snap.shape = shape
            if terminal and (snap.props is None or not snap.props.is_valid):
                snap.failure_kind = "invalid_output"
                snap.error = f"{step.target} must hold a nonempty, valid solid on its current stack"
            else:
                snap.ok = True
        except Exception as exc:
            snap.failure_kind = "infrastructure"
            snap.error = f"measurement error: {type(exc).__name__}: {exc}"[:1000]
    snap.exec_time_ms = round((time.perf_counter() - started) * 1000, 3)
    return snap


def _worker():
    # Keep native output, Python print and worker protocol on distinct handles.
    fd = os.dup(1)
    with open(os.devnull, "wb") as sink:
        os.dup2(sink.fileno(), 1)
    stream = os.fdopen(fd, "wb")

    def send(obj):
        payload = json.dumps(obj, allow_nan=False, separators=(",", ":")).encode()
        if len(payload) > LIMIT - 2:
            raise ValueError("worker frame too large")
        stream.write(payload + b"\n")
        stream.flush()

    request = json.load(sys.stdin.buffer)
    if sys.platform == "linux":
        _linux_limits()
    from .types import Step

    send({"ready": True})
    for item in request["steps"]:
        step = Step(**item)
        snap = _one(step, request["terminal"])
        data = io.BytesIO()
        if snap.shape is not None:
            snap.shape.exportBin(data)
        send(
            dict(
                index=step.index,
                ok=snap.ok,
                error=snap.error,
                kind=snap.failure_kind,
                elapsed=snap.exec_time_ms,
                props=asdict(snap.props) if snap.props else None,
                brep=base64.b64encode(data.getvalue()).decode("ascii"),
            )
        )
        if not snap.ok:
            break


def _decode(frame, step):
    import cadquery as cq
    from .types import Snapshot, BBox, GeoProps

    if (
        set(frame) != {"index", "ok", "error", "kind", "elapsed", "props", "brep"}
        or frame["index"] != step.index
    ):
        raise ValueError("unexpected worker frame")
    if type(frame["ok"]) is not bool or frame["kind"] not in {
        None,
        "exception",
        "invalid_output",
        "infrastructure",
    }:
        raise ValueError("invalid worker outcome")
    if frame["ok"] != (frame["kind"] is None) or not math.isfinite(frame["elapsed"]):
        raise ValueError("inconsistent worker outcome")
    props = shape = None
    if frame["props"] is not None:
        fields = frame["props"]
        fields["bbox"] = BBox(**fields["bbox"])
        for key in ("center", "bbox_min", "bbox_max"):
            fields[key] = tuple(fields[key])
        props = GeoProps(**fields)
        shape = cq.Shape.importBin(
            io.BytesIO(base64.b64decode(frame["brep"], validate=True))
        )
    return Snapshot(
        step, frame["ok"], props, shape, frame["error"], frame["kind"], frame["elapsed"]
    )


def _environment():
    env = {
        k: os.environ[k]
        for k in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "LANG")
        if k in os.environ
    }
    env.update(USERPROFILE=tempfile.gettempdir(), HOME=tempfile.gettempdir(),
        OPENBLAS_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
        PYTHONUTF8="1",
        PYTHONNOUSERSITE="1",
        MALLOC_ARENA_MAX="2",
    )
    if os.name=="nt":
        # Bypass the venv launcher process, which would count as a child
        # and could start outside our job before the parent assigns it.
        env["__PYVENV_LAUNCHER__"]=sys.executable
    return env


def supervise(
    steps, timeout=30.0, *, terminal=False, in_process=False, cancel=None, on_step=None
):
    """Budget is for a worker including import time. Frames survive later failure."""
    from .types import Snapshot

    snaps = []

    def accept(snap):
        snaps.append(snap)
        if on_step:
            on_step(snap)

    if not steps:
        return snaps
    if in_process:
        for step in steps:
            if cancel and cancel.is_set():
                accept(
                    Snapshot(step, False, error="cancelled", failure_kind="cancelled")
                )
                break
            accept(_one(step, terminal))
            if not snaps[-1].ok:
                break
        return snaps
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be positive and finite")
    deadline = time.monotonic() + timeout
    frames = queue.Queue(maxsize=4)
    payload = json.dumps(
        dict(steps=[asdict(step) for step in steps], terminal=terminal)
    ).encode()
    if len(payload) > LIMIT:
        raise ValueError("source prefixes exceed worker input limit")
    proc = job = None
    ready = False
    kind, reason = None, None
    done = threading.Event()

    def enqueue(frame):
        # A malformed frame must not displace a completed measurement.
        while not done.is_set():
            try:
                frames.put(frame, timeout=0.1)
                return
            except queue.Full:
                continue

    def pump():
        try:
            with proc.stdin:
                proc.stdin.write(payload)
            with proc.stdout:
                while not done.is_set():
                    line = proc.stdout.readline(LIMIT + 1)
                    if not line:
                        break
                    if len(line) > LIMIT:
                        raise ValueError("worker output exceeds limit")
                    enqueue(json.loads(line))
        except Exception:
            enqueue({"bad_frame": True})
        finally:
            done.set()

    try:
        proc = subprocess.Popen(
            [sys._base_executable if os.name=="nt" else sys.executable, "-I", "-m", "geoassert.sandbox", "--worker"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            start_new_session=os.name != "nt",
            env=_environment(),
            cwd=tempfile.gettempdir(),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if os.name == "nt":
            job = _windows_job(proc)
        reader = threading.Thread(target=pump, daemon=True)
        reader.start()
        while True:
            if cancel and cancel.is_set():
                kind, reason = "cancelled", "cancelled"
                break
            if time.monotonic() >= deadline:
                kind, reason = "timeout", f"worker exceeded {timeout:g} s"
                break
            if done.is_set() and frames.empty() and proc.poll() is not None:
                if not ready:
                    kind, reason = "infrastructure", "worker bootstrap failed"
                elif (
                    proc.returncode
                    or not snaps
                    or (len(snaps) < len(steps) and snaps[-1].ok)
                ):
                    kind, reason = (
                        "native_crash",
                        f"worker terminated unexpectedly (exit {proc.returncode})",
                    )
                break
            try:
                frame = frames.get(timeout=0.03)
            except queue.Empty:
                continue
            if not ready and frame == {"ready": True}:
                ready = True
                continue
            if not ready or len(snaps) >= len(steps):
                raise ValueError("invalid protocol")
            accept(_decode(frame, steps[len(snaps)]))
    except Exception as exc:
        kind, reason = (
            "infrastructure",
            f"worker unavailable: {type(exc).__name__}: {exc}",
        )
    finally:
        done.set()
        if proc:
            if os.name != "nt":
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(proc.pid, signal.SIGKILL)
            if job:
                job.Close()
            if proc.poll() is None:
                proc.kill()
            proc.wait()
            if "reader" in locals():
                reader.join(1)
            proc.stdin.close()
            proc.stdout.close()
    if kind:
        if len(snaps) == len(steps):
            snaps.pop()
        accept(Snapshot(steps[len(snaps)], False, error=reason, failure_kind=kind))
    return snaps


if __name__ == "__main__" and sys.argv[1:] == ["--worker"]:
    _worker()
