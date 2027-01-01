"""Read-only check of the exact Pages tree against the release ZIP and SHA receipt."""

import argparse
import json
from pathlib import Path
import subprocess
from package_pages import hashes, pages_archive
from versioning import ROOT, check_sums, names, require, version


def verify(folder, receipt, commit=None):
    data = json.loads(receipt.read_bytes())
    tag = version()
    require(
        data["version"] == tag and data["hashes"] == check_sums(folder, tag),
        "candidate identity changed",
    )
    if commit:
        head = (
            subprocess.check_output(
                ["git", "--no-optional-locks", "rev-parse", "HEAD"], cwd=ROOT
            )
            .decode()
            .strip()
        )
        require(data["commit"] == commit == head, "deployment revision mismatch")
    else:
        require(data["commit"] is None, "provide the CI commit for this receipt")
    site = ROOT / "web/dist"
    require(data["site"] == hashes(site), "Pages directory changed after verification")
    require(
        not any(
            part.startswith(".") for key in data["site"] for part in Path(key).parts
        ),
        "hidden files would change the Pages upload",
    )
    archive = pages_archive(site, folder / names(tag)[2], False)
    require(data["hashes"][names(tag)[2]] == archive["sha256"], "Pages archive changed")
    return len(data["site"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--commit")
    args = parser.parse_args()
    print("Verified Pages entries", verify(args.dist, args.receipt, args.commit))
