"""Stage a previously checked site only after the acceptance matrix succeeds.

No network, package installation, credential or deployment steps exist here.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
from zipfile import ZipFile


def require(ok, why):
    if not ok:
        raise ValueError(why)


def stage(archive, receipt, commit, dest):
    data = json.loads(receipt.read_bytes())
    require(
        re.fullmatch("[0-9a-f]{40}", commit) and data["commit"] == commit,
        "wrong source revision",
    )
    require(
        archive.name == "geoassert-pages-" + data["version"] + ".zip",
        "wrong Pages archive",
    )
    require(
        data["hashes"][archive.name] == sha256(archive.read_bytes()).hexdigest(),
        "changed Pages ZIP",
    )
    require(
        not dest.exists() and not dest.is_symlink(), "staging directory already exists"
    )
    expected = data["site"]
    require(
        {"index.html", "benchmark.html", "benchmark/v2/index.json", "LICENSE"}
        <= set(expected),
        "incomplete site receipt",
    )
    with ZipFile(archive) as z:
        records = z.infolist()
        require(
            len(expected)
            == len(records)
            == len({f.filename.casefold() for f in records})
            and set(z.namelist()) == set(expected),
            "changed Pages inventory",
        )
        for f in records:
            p = PurePosixPath(f.filename)
            require(
                f.filename == p.as_posix()
                and not p.is_absolute()
                and "\\" not in f.filename
                and ":" not in f.filename
                and all(not k.startswith(".") for k in p.parts)
                and (f.external_attr >> 16) & 0o170000 in (0, 0o100000),
                "unexpected archive entry",
            )
            require(
                sha256(z.read(f)).hexdigest() == expected[f.filename], "wrong site file"
            )
        dest.mkdir(parents=True)
        for f in records:
            target = dest / f.filename
            target.parent.mkdir(parents=True, exist_ok=True)
            require(
                target.resolve().is_relative_to(dest.resolve()), "unexpected target"
            )
            with target.open("xb") as stream:
                stream.write(z.read(f))
    staged = {
        p.relative_to(dest).as_posix(): sha256(p.read_bytes()).hexdigest()
        for p in dest.rglob("*")
        if p.is_file()
    }
    require(staged == expected, "staged content differs")
    return len(staged)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--dest", type=Path, required=True)
    args = parser.parse_args()
    print(
        "Verified Pages staging",
        stage(args.archive, args.receipt, args.commit, args.dest),
        args.commit,
    )
