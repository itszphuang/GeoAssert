"""Run model programs in a local, immutable, networkless Linux container.

Only bounded JSON, mesh bytes and opaque B-Rep bytes cross back. The caller
never deserializes model geometry into its own native CAD runtime.
"""

from __future__ import annotations

import base64
import json
import math
import os
import re
import subprocess
import threading
import time
from pathlib import Path
from uuid import uuid4

from .repair import steps_of
from .types import BBox, CheckResult, GeoProps, Report, Snapshot, Step
from .assertions import parse_assertions

MAX_BYTES = 32 * 1024**2


class IsolationError(RuntimeError):
    pass


class DockerRunner:
    def __init__(self, image: str, *, export=False, distro="Ubuntu-24.04"):
        if not re.fullmatch("sha256:[a-f0-9]{64}", image):
            raise ValueError("pin the immutable local image ID")
        self.image = image
        self.export = export
        launch = (
            [
                "wsl.exe",
                "-d",
                distro,
                "--exec",
                "/usr/bin/env",
                "-i",
                "PATH=/usr/bin:/bin",
            ]
            if os.name == "nt"
            else []
        )
        self.docker = [*launch, "/usr/bin/docker", "-H", "unix:///var/run/docker.sock"]
        self.env = {
            k: os.environ[k]
            for k in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP", "PATH")
            if k in os.environ
        }

    def _rpc(self, request, cancel=None):
        name = "geoassert-" + uuid4().hex
        cmd = [
            *self.docker,
            "run",
            "--name",
            name,
            "--rm",
            "--pull=never",
            "-i",
            "--log-driver=none",
            "--network=none",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges:true",
            "--user=65534:65534",
            "--read-only",
            "--pids-limit=256",
            "--memory=2g",
            "--memory-swap=2g",
            "--cpus=2",
            "--ulimit",
            "nofile=256:256",
            "--ulimit",
            "core=0:0",
            "--ipc=private",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,nodev,size=96m,mode=1777",
            "-w",
            "/tmp",
            "-e",
            "HOME=/tmp",
            "-e",
            "OPENBLAS_NUM_THREADS=1",
            "-e",
            "OMP_NUM_THREADS=1",
            "-e",
            "MALLOC_ARENA_MAX=2",
            self.image,
            "/python/bin/python3",
            "-I",
            "-B",
            "-m",
            "geoassert.runner_child",
        ]
        payload = json.dumps(request, allow_nan=False).encode()
        if len(payload) > MAX_BYTES:
            raise IsolationError("input limit")
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=self.env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        response = bytearray()

        def io():
            try:
                with proc.stdin:
                    proc.stdin.write(payload)
                with proc.stdout:
                    response.extend(proc.stdout.read(MAX_BYTES + 1))
            except OSError:
                pass

        thread = threading.Thread(target=io, daemon=True)
        thread.start()
        deadline = time.monotonic() + request.get("timeout", 30) + 30
        while proc.poll() is None:
            if (
                time.monotonic() >= deadline
                or len(response) > MAX_BYTES
                or cancel
                and cancel.is_set()
            ):
                try:
                    subprocess.run(
                        [*self.docker, "kill", name],
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        env=self.env,
                        timeout=15,
                    )
                finally:
                    proc.kill()
                    proc.wait()
                raise IsolationError("container cancelled or resource limit reached")
            thread.join(0.05)
            if not thread.is_alive():
                time.sleep(0.02)
        thread.join(2)
        if proc.returncode or len(response) > MAX_BYTES or not response:
            raise IsolationError(
                f"isolated verifier unavailable (exit {proc.returncode})"
            )
        data = json.loads(response)
        json.dumps(data, allow_nan=False)
        return data

    def terminal(self, code, *, capture=False, timeout=30):
        return self._rpc(
            dict(mode="terminal" if capture else "execute", code=code, timeout=timeout)
        )

    def inspect(self, brep, points):
        return self._rpc(dict(mode="inspect", brep=brep, points=points))

    def __call__(
        self,
        code,
        checks,
        *,
        timeout=30,
        cancel=None,
        on_step=None,
        remap=False,
        in_process=False,
    ):
        if in_process:
            raise IsolationError("model programs require isolated execution")
        checks = parse_assertions(checks) if isinstance(checks, str) else checks
        public = [
            dict(
                text=a.scope_text + " " + a.raw,
                id=a.id,
                required=a.required,
                anchor=a.anchor,
            )
            for a in checks
        ]
        data = self._rpc(
            dict(
                mode="verify",
                code=code,
                checks=public,
                timeout=timeout,
                remap=remap,
                export=self.export,
            ),
            cancel,
        )
        steps = {s.index: s for s in steps_of(code)}

        def restore(row, step):
            fields = row["props"]
            if fields:
                fields["bbox"] = BBox(**fields["bbox"])
                props = GeoProps(**fields)
            else:
                props = None
            artifacts = {}
            if self.export and "mesh" in row:
                mesh = base64.b64decode(row["mesh"], validate=True)
                if not mesh.startswith(b"glTF"):
                    raise IsolationError("invalid mesh")
                artifacts = dict(mesh=mesh, edges=row["edges"], focus=row.get("focus"))
                if row.get("step"):
                    artifacts["step"] = base64.b64decode(row["step"], validate=True)
            return Snapshot(
                step,
                row["ok"],
                props,
                None,
                row["error"],
                row["kind"],
                row["elapsed"],
                artifacts,
            )

        snapshots = []
        for row in data["steps"]:
            snap = restore(row, steps[row["index"]])
            snapshots.append(snap)
            if on_step:
                on_step(snap)
        terminal = restore(
            data["terminal"], Step(len(steps) + 1, "terminal", "result", code, code)
        )
        results = []
        for r, a in zip(data["results"], checks, strict=True):
            if r.pop("id") != a.id:
                raise IsolationError("missing check")
            index = r.pop("step")
            results.append(CheckResult(a, step=steps.get(index), **r))
        error = None
        if terminal.failure_kind in {
            "timeout",
            "native_crash",
            "exception",
            "cancelled",
        }:
            error = next(
                (s for s in snapshots if s.failure_kind == terminal.failure_kind),
                terminal,
            )
        report = Report(results, snapshots, error, terminal, data["infra"])
        if report.verdict.value != data["verdict"]:
            raise IsolationError("round-trip mismatch")
        return report
