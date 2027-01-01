"""Build three local candidate files in a new directory. No upload or publication."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from versioning import ROOT, check_sums, names, require, version


def invoke(*args):
    subprocess.run([sys.executable, *map(str, args)], cwd=ROOT, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out", type=Path, required=True, help="New, empty output directory"
    )
    parser.add_argument(
        "--receipt", type=Path, help="Evidence path outside the upload directory"
    )
    parser.add_argument(
        "--commit", help="Require this exact checked-out commit and a clean index"
    )
    args = parser.parse_args()
    dest = args.out.resolve()
    require(not dest.exists(), "refusing to reuse or overwrite a release folder")
    if args.receipt:
        require(
            not args.receipt.exists()
            and not args.receipt.resolve().is_relative_to(dest),
            "invalid receipt destination",
        )

    def git(*cmd):
        return (
            subprocess.check_output(["git", "--no-optional-locks", *cmd], cwd=ROOT)
            .decode()
            .strip()
        )

    tag = version()
    if args.commit:
        require(
            git("rev-parse", "HEAD") == args.commit
            and not git("status", "--porcelain"),
            "commit or working tree differs",
        )
    invoke("tools/check_frozen.py", "--index")
    invoke("tools/bundle.py")
    dest.mkdir(parents=True)
    invoke("-m", "build", "-o", dest)
    invoke("tools/package_pages.py", "--out", dest / names(tag)[2])
    with (dest / "SHA256SUMS.txt").open("x", encoding="ascii", newline="\n") as stream:
        for filename in names(tag):
            stream.write(
                sha256((dest / filename).read_bytes()).hexdigest()
                + "  "
                + filename
                + "\n"
            )
    verified = check_sums(dest, tag)
    invoke("tools/validate_release.py", "--dist", dest)
    if args.commit:
        require(
            git("rev-parse", "HEAD") == args.commit
            and not git("status", "--porcelain"),
            "verified artifacts no longer match checkout",
        )
    if args.receipt:
        files = {
            file.relative_to(ROOT / "web/dist").as_posix(): sha256(
                file.read_bytes()
            ).hexdigest()
            for file in sorted((ROOT / "web/dist").rglob("*"))
            if file.is_file()
        }
        record = dict(version=tag, commit=args.commit, hashes=verified, site=files)
        args.receipt.parent.mkdir(parents=True, exist_ok=True)
        with args.receipt.open("x", encoding="utf8", newline="\n") as f:
            json.dump(record, f, sort_keys=True, indent=2)
            f.write("\n")
    print("Validated local candidate", tag)


if __name__ == "__main__":
    main()
