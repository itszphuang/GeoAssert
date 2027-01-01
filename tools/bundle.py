"""Bundle the checked local Vite output into an initially clean Python source tree."""

import hashlib
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "src/geoassert/resources"


def bundle():
    ui = ROOT / "web/local-dist"
    if not (ui / "index.html").exists():
        raise ValueError("run npm run local in web/ first")
    from geoassert.benchmark import load_index, load_records

    if not (ui / "benchmark.html").is_file():
        raise ValueError("missing benchmark entry")
    data = load_index(ui / "benchmark/v2")
    for model in data["models"]:
        load_records(ui / "benchmark/v2", data, model)
    if (
        hashlib.sha256((ui / "benchmark/v2/protocol.json").read_bytes()).hexdigest()
        != data["protocol_sha256"]
    ):
        raise ValueError("benchmark protocol differs")
    files = [p for p in ui.rglob("*") if p.is_file()]
    media = json.loads((ROOT / "web/approved-media.json").read_text(encoding="utf8"))
    actual = {
        p.relative_to(ui).as_posix()
        for p in files
        if p.suffix in {".webm", ".mp4"} or (ui / "media") in p.parents
    }
    if actual != set(media["files"]):
        raise ValueError("missing or unregistered film assets")
    for name, item in media["files"].items():
        data = (ui / name).read_bytes()
        if (
            len(data) != item["bytes"]
            or hashlib.sha256(data).hexdigest() != item["sha256"]
        ):
            raise ValueError("stale film asset: " + name)
    if (
        hashlib.sha256((ui / "presentation.json").read_bytes()).hexdigest()
        != media["presentation_sha256"]
    ):
        raise ValueError("film and presentation are from different builds")
    files.extend((ROOT / "schemas").glob("*.schema.json"))
    files.extend((ROOT / "eval").glob("summary*.json"))
    files.append(ROOT / "eval/protocol.json")
    for src in files:
        if src.is_symlink() or src.suffix not in {
            "",
            ".html",
            ".json",
            ".js",
            ".css",
            ".woff2",
            ".svg",
            ".glb",
            ".txt",
            ".webp",
            ".webm",
            ".mp4",
        }:
            raise ValueError("unexpected local asset: " + src.name)
        if not src.suffix and src.name != "LICENSE":
            raise ValueError("unregistered file")
    expected = {DEST / p.relative_to(ROOT) for p in files}
    stale = [p for p in DEST.rglob("*") if p.is_file() and p not in expected]
    if stale:
        raise ValueError("stale bundle, use a fresh release staging tree")
    for p in files:
        dest = DEST / p.relative_to(ROOT)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, dest)
    print(f"{len(files)} bundled files")


if __name__ == "__main__":
    bundle()
