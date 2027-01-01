"""Build a new staging tree only. Never overwrite archived replays or results."""

from __future__ import annotations

import argparse
from pathlib import Path

from parts_v21 import prototypes
from produce import export_case
from qualify import qualify

from geoassert.contracts import validator
from geoassert.exporter import write_json

ROOT = Path(__file__).resolve().parents[2]


def generate(stage: Path, prototype=False, output=None):
    if prototype:
        cases = prototypes()
    else:
        from parts_v21 import cases

        cases = cases()
    runs = qualify(cases, stage)
    stage = output or stage
    public = stage / ("prototype" if prototype else "public")
    cards, entries, inventory = zip(
        *(export_case(c, runs[c.id], public) for c in cases)
    )
    cards, entries = list(cards), list(entries)
    target = stage / ("prototype-inventory.json" if prototype else "inventory.json")
    write_json(target, list(inventory))
    if prototype:
        # Never treat a three-part composition as a release manifest.
        write_json(stage / "preview.json", {"cards": cards, "cases": entries})
    else:
        listing = {"schema_version": "2.0", "cases": cards}
        validator("manifest").validate(listing)
        write_json(public / "traces/v21.json", listing)
        write_json(stage / "stations.json", entries)
    files = [p for p in public.rglob("*") if p.is_file()]
    print(
        public,
        len(files),
        "files",
        sum(p.stat().st_size for p in files),
        "bytes",
        "max GLB",
        max(p.stat().st_size for p in files if p.suffix == ".glb"),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--stage",
        type=Path,
        required=True,
        help="dedicated output root with retained run history",
    )
    parser.add_argument("--prototype", action="store_true")
    parser.add_argument(
        "--output", type=Path, help="fresh export folder, reuse qualified runs"
    )
    args = parser.parse_args()
    if (
        args.stage.resolve().is_relative_to(ROOT / "web")
        or args.stage.resolve() == ROOT
    ):
        parser.error("generate outside the release tree")
    if args.output and (
        args.output.exists() or args.output.resolve().is_relative_to(ROOT / "web")
    ):
        parser.error("choose a fresh export directory outside web/")
    generate(args.stage, args.prototype, args.output)
