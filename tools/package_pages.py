"""Produce a root-relative Pages ZIP and compare every byte with the Vite output."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from geoassert.contracts import require

ROOT = Path(__file__).resolve().parents[1]


def hashes(tree):
    return {
        p.relative_to(tree).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(tree.rglob("*"))
        if p.is_file()
    }


def pages_archive(site, path, create=True):
    require(
        not path.resolve().is_relative_to(site.resolve()), "archive inside the site"
    )
    expected = hashes(site)
    html = (site / "index.html").read_text(encoding="utf8")
    require(
        all(
            key in expected
            for key in (
                "LICENSE",
                "THIRD_PARTY_NOTICES.txt",
                "index.html",
                "benchmark.html",
                "benchmark/v2/index.json",
                "benchmark/v2/protocol.json",
                "stage.js",
                "presentation.json",
                "media/showreel.mp4",
            )
        ),
        "missing Pages sources",
    )
    require(
        (site / "LICENSE").read_bytes() == (ROOT / "LICENSE").read_bytes(),
        "license mismatch",
    )
    require(
        (site / "THIRD_PARTY_NOTICES.txt").read_bytes()
        == (ROOT / "web/THIRD_PARTY_NOTICES.txt").read_bytes(),
        "notice mismatch",
    )
    require(
        "/GeoAssert/assets/" in html
        and "/GeoAssert/assets/" in (site / "benchmark.html").read_text(encoding="utf8")
        and all(
            ref.startswith("/GeoAssert/")
            and ref.removeprefix("/GeoAssert/") in expected
            for ref in re.findall(
                r'(?:href|src)="([^"]+)"',
                html + (site / "benchmark.html").read_text(encoding="utf8"),
            )
        ),
        "invalid Pages base or link",
    )
    require(not any(p.is_symlink() for p in site.rglob("*")), "symlink in site")
    if create:
        path.parent.mkdir(exist_ok=True, parents=True)
        with ZipFile(path, "x", compression=ZIP_DEFLATED, compresslevel=8) as z:
            # Path ordering and the ZIP host field otherwise differ across operating systems.
            for name in sorted(expected):
                record = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                record.create_system = 3
                record.compress_type = ZIP_DEFLATED
                record.external_attr = 0o100644 << 16
                z.writestr(record, (site / name).read_bytes())
    with ZipFile(path) as z:
        require(
            z.testzip() is None and z.namelist() == sorted(expected),
            "bad Pages inventory",
        )
        for file in z.infolist():
            require(
                file.create_system == 3 and file.date_time == (1980, 1, 1, 0, 0, 0),
                "unstable Pages metadata",
            )
            require(file.external_attr >> 28 != 10, "Pages symlink")
            require(
                hashlib.sha256(z.read(file)).hexdigest() == expected[file.filename],
                "Pages byte drift",
            )
    return {
        "entries": len(expected),
        "bytes": path.stat().st_size,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "files": expected,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, default=ROOT / "web/dist")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--inventory", type=Path)
    args = parser.parse_args()
    result = pages_archive(args.site, args.out, not args.verify)
    if args.inventory:
        args.inventory.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    print(
        "Pages", result["entries"], "paths", result["bytes"], "bytes", result["sha256"]
    )
