"""Check the exact historical inputs, current working bytes and optional Git index.

The historical sandbox has its own byte-for-byte archive. The active sandbox
has a distinct digest in paired-nine-1. The original root uv.lock is shared.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]
CRLF = {"eval/aggregate.py", "src/geoassert/exporter.py"}
MANIFESTS = ("eval/freeze.json", "eval/protocol.json", "eval/nine/protocol.json")


def require(value, message):
    if not value:
        raise ValueError(message)


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def pinned(root=ROOT):
    files = {}
    for name in MANIFESTS:
        doc = json.loads((root / name).read_bytes())
        base = root if "hashes" in doc else (root / name).parent
        for key, expected in doc.get("hashes", doc.get("sha256")).items():
            path = (base / key).resolve()
            if key == "../src/geoassert/sandbox.py" and name == "eval/protocol.json":
                path = root / "eval/nine/history/sandbox.py.txt"
            logical = path.relative_to(root).as_posix()
            require(
                files.setdefault(logical, expected) == expected,
                "conflicting pins " + logical,
            )
            require(
                path.is_file() and file_hash(path) == expected,
                "frozen input changed: " + logical,
            )
    return files


def inspect(root=ROOT, index=False):
    def git(*args, stdin=None):
        return subprocess.check_output(
            ["git", "--no-optional-locks", *args], cwd=root, input=stdin
        )

    pins = pinned(root)
    report = {}
    exceptions = {name for name in pins if b"\r\n" in (root / name).read_bytes()}
    require(exceptions == CRLF, "unexpected CRLF inputs: " + str(exceptions))
    if index:
        listed = git("ls-files", "--eol", "--", *pins).decode().splitlines()
        eols = {s.split("\t", 1)[1]: s.split("\t", 1)[0] for s in listed}
        filtered = (
            git("hash-object", "--stdin-paths", stdin=("\n".join(pins) + "\n").encode())
            .decode()
            .splitlines()
        )
        records = git("ls-files", "--stage", "--", *pins).decode().splitlines()
        objects = {s.split("\t", 1)[1]: s.split()[1] for s in records}
        require(
            len(pins) == len(filtered) == len(objects) == len(eols),
            "missing index entries",
        )
        for (name, expected), oid in zip(pins.items(), filtered, strict=True):
            require(objects[name] == oid, "clean-filter or index mismatch: " + name)
            if name in CRLF:
                attrs = (
                    git("check-attr", "text", "eol", "--", name).decode().splitlines()
                )
                explicit = (
                    git("hash-object", "--path=" + name, "--", name).decode().strip()
                )
                raw = git("hash-object", "--no-filters", "--", name).decode().strip()
                require(
                    attrs[0].endswith(": unset") and attrs[1].endswith(": unspecified"),
                    "missing byte-preserving attributes: " + name,
                )
                require(
                    explicit == raw == oid
                    and "i/crlf" in eols[name]
                    and "w/crlf" in eols[name],
                    "CRLF did not survive: " + name,
                )
                report[name] = dict(
                    attributes=attrs,
                    raw=raw,
                    filtered=explicit,
                    sha256=expected,
                    eol=eols[name],
                )
        # Read actual blobs, independent of Git's object hash algorithm.
        blob = git("cat-file", "--batch", stdin=("\n".join(filtered) + "\n").encode())
        for (name, expected), oid in zip(pins.items(), filtered, strict=True):
            header, blob = blob.split(b"\n", 1)
            found, kind, size = header.decode().split()
            n = int(size)
            require(
                found == oid
                and kind == "blob"
                and sha256(blob[:n]).hexdigest() == expected,
                "frozen blob differs: " + name,
            )
            require(blob[n : n + 1] == b"\n", "malformed blob stream")
            blob = blob[n + 1 :]
        require(not blob, "unexpected Git objects")
    return dict(
        verified=len(pins),
        index=index,
        crlf=report,
        manifests={f: file_hash(root / f) for f in MANIFESTS},
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--index",
        action="store_true",
        help="Also check indexed blobs on a clean checkout",
    )
    print(json.dumps(inspect(index=p.parse_args().index), indent=2))
