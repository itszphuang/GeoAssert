"""Build-only 60 Hz capture. The evidence and renderer are locked before frame 0."""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

from geoassert.contracts import require
from geoassert.exporter import write_json
from geoassert.presentation import read, sha, validate_presentation

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


def run(*args):
    subprocess.run([str(a) for a in args], check=True, cwd=WEB)


def probe(path):
    data = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_streams",
                "-count_frames",
                "-show_format",
                "-of",
                "json",
                str(path),
            ]
        )
    )
    require(len(data["streams"]) == 1, "film must be silent")
    stream = data["streams"][0]
    require(
        stream["codec_type"] == "video"
        and stream.get("field_order", "progressive") in ("progressive", "unknown")
        and stream["r_frame_rate"] == "60/1"
        and int(stream["nb_read_frames"]) == 840
        and abs(float(data["format"]["duration"]) - 14) < 0.002,
        "invalid frame clock",
    )
    return {
        "codec": stream["codec_name"],
        "width": stream["width"],
        "height": stream["height"],
        "fps": 60,
        "frames": 840,
        "duration": float(data["format"]["duration"]),
        "audio": False,
        "bytes": path.stat().st_size,
        "sha256": sha(path),
    }


def compile_media(public, work, frames):
    media = public / "media"
    media.mkdir(exist_ok=True)
    master = work / "master-1080p60.mkv"
    inputs = [
        "-framerate",
        60,
        "-start_number",
        0,
        "-i",
        frames / "%04d.png",
        "-an",
        "-frames:v",
        840,
    ]
    previous = read(work / "encodes.json") if (work / "encodes.json").exists() else {}
    records = dict(previous)

    def encode(path, options, video=True):
        output = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-n"]
        params = inputs if video else ["-i", frames / "0000.png", "-frames:v", 1]
        # Avoid random Matroska segment and track IDs on repeated exports.
        if path.suffix in {".webm", ".mkv"}:
            options = [*options, "-fflags", "+bitexact", "-map_metadata", -1]
        command = [*output, *params, *options, path]
        if path.exists():
            prior = previous.get(path.name, {})
            require(
                prior.get("sha256") == sha(path)
                and prior.get("options") == list(map(str, options)),
                "unverified prior encoding. Use a fresh work and media tree",
            )
        else:
            run(*command)
        record = (
            probe(path)
            if video
            else {"bytes": path.stat().st_size, "sha256": sha(path)}
        )
        record["options"] = [str(x) for x in options]
        records[path.name] = record
        print(path.name, record["bytes"], flush=True)
        write_json(work / "encodes.json", records)

    encode(
        master,
        ["-c:v", "ffv1", "-level", 3, "-pix_fmt", "bgr0", "-g", 1, "-threads", 6],
    )
    for suffix, width in (("", 1920), ("-mobile", 960)):
        name = "showreel" + suffix
        encode(
            media / (name + ".webp"),
            [
                "-vf",
                f"scale={width}:-2:flags=lanczos",
                "-c:v",
                "libwebp",
                "-compression_level",
                6,
                "-quality",
                95,
            ],
            video=False,
        )
        shared = [
            "-vf",
            f"scale={width}:-2:flags=lanczos:out_color_matrix=bt709,format=yuv420p",
            "-color_primaries",
            "bt709",
            "-colorspace",
            "bt709",
            "-color_trc",
            "bt709",
            "-g",
            120,
            "-threads",
            8,
        ]
        encode(
            media / (name + ".mp4"),
            [
                *shared,
                "-c:v",
                "libx264",
                "-crf",
                16,
                "-preset",
                "slow",
                "-movflags",
                "+faststart",
            ],
        )
        encode(
            media / (name + ".webm"),
            [
                *shared,
                "-c:v",
                "libvpx-vp9",
                "-b:v",
                "0",
                "-crf",
                23,
                "-cpu-used",
                3,
                "-row-mt",
                1,
                "-tile-columns",
                2,
            ],
        )
    return records


def render(public, work, preview=False):
    index = read(public / "presentation.json")
    sets = validate_presentation(index, public)
    program = [
        WEB / "scripts" / name
        for name in ("render.mjs", "film.js", "thumbnail.js", "capture.mjs")
    ]
    program.extend(
        [
            WEB / "src/render/optics.ts",
            WEB / "src/render/occlusion.ts",
            WEB / "package-lock.json",
        ]
    )
    inputs = {
        "index_sha256": sha(public / "presentation.json"),
        "files": {
            f.relative_to(public).as_posix(): sha(f) for f in sorted(sets["v21"])
        },
        "renderer": {f.relative_to(WEB).as_posix(): sha(f) for f in program},
        "capture_tool": sha(Path(__file__)),
        "ffmpeg": subprocess.check_output(["ffmpeg", "-version"])
        .decode()
        .splitlines()[0],
        "film": index["film"],
    }
    lock = work / "capture-lock.json"
    if lock.exists():
        require(
            read(lock) == inputs, "capture inputs changed. Use a fresh work directory"
        )
    else:
        require(
            not work.exists() or not any(work.iterdir()), "work directory not empty"
        )
        write_json(lock, inputs)
    frames = work / ("preview" if preview else "frames")
    run(
        "node",
        "scripts/render.mjs",
        public,
        frames,
        *(["--preview"] if preview else []),
    )
    if preview:
        require(
            sha(frames / "0000.png") == sha(frames / "0840.png"),
            "loop endpoints disagree",
        )
        return
    hashes = {f.name: sha(f) for f in sorted(frames.glob("*.png"))}
    require(
        set(hashes) == {f"{i:04}.png" for i in range(840)}
        and len(set(hashes.values())) == 840,
        "missing or duplicate time samples",
    )
    write_json(work / "frames.json", hashes)
    encodes = compile_media(public, work, frames)
    approved = {
        "presentation_sha256": inputs["index_sha256"],
        "files": {
            "media/" + name: {"sha256": item["sha256"], "bytes": item["bytes"]}
            for name, item in encodes.items()
            if name.startswith("showreel")
        },
    }
    write_json(work / "approved-media.json", approved)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--public", type=Path, required=True, help="staged public assets"
    )
    parser.add_argument(
        "--work", type=Path, required=True, help="private captures and FFV1 master"
    )
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    require(
        not args.work.resolve().is_relative_to(args.public.resolve()),
        "private frames must stay outside public",
    )
    render(args.public.resolve(), args.work.resolve(), args.preview)
