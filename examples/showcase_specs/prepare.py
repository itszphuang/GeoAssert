"""Bind fresh presentations to the union of the new and two archived manifests."""

import argparse
import shutil
from pathlib import Path

from produce import registration

from geoassert.contracts import assets, require
from geoassert.exporter import write_json
from geoassert.presentation import (
    COLLECTIONS,
    film_for,
    read,
    sha,
    validate_presentation,
)

ARCHIVE = Path(__file__).resolve().parents[2] / "web/public"


def prepare(stage, finish=False):
    public = stage / "public"
    if finish:
        index = read(stage / "draft.json")
        sets = validate_presentation(index, public)
        write_json(public / "presentation.json", index)
        print("Registered distinct paths", len(set.union(*sets.values())))
        return
    require(public.resolve() != ARCHIVE.resolve(), "use a fresh staging tree")

    def copy(path):
        out = public / path.relative_to(ARCHIVE)
        if out.exists():
            require(sha(out) == sha(path), "stale archived copy")
        else:
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, out)

    entries = read(stage / "stations.json")
    groups = []
    for key, (manifest, mode, label) in COLLECTIONS.items():
        if key != "v21":
            copy(ARCHIVE / manifest)
            listing = read(ARCHIVE / manifest)
            entries = []
            for path in set(assets(listing, ARCHIVE)):
                copy(path)
            for item in listing["cases"]:
                url = item["trace_url"]
                trace = read(ARCHIVE / url)
                for path in set(assets(trace, ARCHIVE)):
                    copy(path)
                entries.append(registration(trace, public, url, key))
        else:
            port = next(c for c in entries if c["role"] == "port")
            url = next(
                c["trace_url"]
                for c in read(public / manifest)["cases"]
                if c["id"] == port["case_id"]
            )
            film = film_for(read(public / url), port)
        groups.append(
            {
                "collection_id": key,
                "mode": mode,
                "label": label,
                "manifest_url": manifest,
                "manifest_sha256": sha(public / manifest),
                "cases": entries,
            }
        )
    index = {
        "presentation_version": "2.1",
        "default_collection": "v21",
        "collections": groups,
        "film": film,
    }
    validate_presentation(index, public, images=False)
    write_json(stage / "draft.json", index)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    parser.add_argument("--finish", action="store_true")
    args = parser.parse_args()
    prepare(args.stage, args.finish)
