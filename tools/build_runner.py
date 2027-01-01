"""Build a local, mount-free runtime from a dedicated Linux Python and wheel tree.

Run with the dedicated CPython 3.11 interpreter. Never pass an existing project environment.
"""

from __future__ import annotations
import io
import os
from pathlib import Path
import sys
import subprocess
import tarfile

import cadquery
import scipy.spatial
import trimesh
import rtree
import ctypes

ROOT = Path(__file__).resolve().parents[1]
MODULES = "__init__ types splitter geometry assertions checker sandbox exporter runner_child".split()
DOCKER = ["docker", "-H", "unix:///var/run/docker.sock"]
ctypes.CDLL("libseccomp.so.2")


def contents(archive, path, body):
    info = tarfile.TarInfo(path)
    info.size = len(body)
    info.mode = 0o444
    archive.addfile(info, io.BytesIO(body))


def safe(member):
    if member.name.endswith((".pth", ".pyc")) or "__pycache__" in member.name:
        return None
    if member.issym() and member.linkname.startswith("/"):
        raise ValueError("unexpected absolute link")
    member.uid = member.gid = 0
    member.uname = member.gname = ""
    member.mode = 0o755 if member.isdir() or member.mode & 0o111 else 0o644
    return member


def main():
    runtime = Path(sys.prefix)
    deps = Path(cadquery.__file__).parents[1]
    if runtime.name != "python" or deps.name != "site" or deps.parent != runtime.parent:
        raise ValueError("a dedicated python/ and site/ pair is required")
    libs = Path("/usr/lib/x86_64-linux-gnu")
    required = {
        Path(line.split()[-1]).resolve()
        for line in Path("/proc/self/maps").read_text().splitlines()
        if "/usr/lib/x86_64-linux-gnu/" in line
    }
    required.update(
        (libs / n).resolve()
        for n in [
            "libpthread.so.0",
            "libdl.so.2",
            "libutil.so.1",
            "librt.so.1",
            "libz.so.1",
        ]
    )
    proc = subprocess.Popen(
        [*DOCKER, "image", "import", "-"], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    )
    with (
        proc.stdin,
        tarfile.open(mode="w|", fileobj=proc.stdin, bufsize=1024 * 1024) as archive,
    ):
        archive.add(runtime, arcname="python", filter=safe)
        archive.add(deps, arcname="site", filter=safe)
        contents(
            archive, "python/lib/python3.11/site-packages/geoassert.pth", b"/site\n"
        )
        for m in MODULES:
            contents(
                archive,
                "site/geoassert/" + m + ".py",
                (ROOT / "src/geoassert" / (m + ".py")).read_bytes(),
            )
        contents(archive, "etc/passwd", b"cad:x:65534:65534:CAD:/tmp:/nonexistent\n")
        contents(archive, "etc/group", b"cad:x:65534:\n")
        for file in libs.glob("*.so*"):
            if (
                file.resolve() in required
                and file.is_file()
                and file.name != "ld-linux-x86-64.so.2"
            ):
                archive.add(
                    file, arcname="lib/x86_64-linux-gnu/" + file.name, filter=safe
                )
        # The ELF loader must be executable.
        archive.add(
            (libs / "ld-linux-x86-64.so.2").resolve(),
            arcname="lib64/ld-linux-x86-64.so.2",
            filter=safe,
        )
    result = proc.stdout.read().decode().strip()
    if proc.wait() or not result.startswith("sha256:"):
        raise RuntimeError("local image import failed")
    print(result)
    (ROOT / ".cache/runner.id").write_text(result + "\n")


if __name__ == "__main__":
    main()
