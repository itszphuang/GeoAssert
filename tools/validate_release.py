"""Audit candidate sources, generated traces, local/Pages builds and distribution archives."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path, PurePosixPath
from email.parser import BytesParser

import numpy as np
import trimesh

from geoassert.contracts import assets, require, validate, validator
from geoassert.presentation import (
    distribution_inventory,
    read,
    validate_media,
    validate_presentation,
)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval"))
from aggregate import validate_summary
from run_mini_eval import reproduce

PUBLIC = ROOT / "web/public"
LICENSE = (ROOT / "LICENSE").read_bytes()
BAD = re.compile(
    rb"(?i)(?:\bsk-[A-Za-z0-9_-]{24,}|\b[A-Z]:[\\/]+[A-Z0-9_.-][^/:\\\n]{0,78}[\\/]|/mnt/[c-d]/|/home/[a-z0-9_.-]+/|ws-[a-z0-9]{10,}\.cn-beijing|openai\.dpapi|(?:^|/)\d\d_[A-Za-z]+/|[A-Z_]+API_KEY=[A-Za-z0-9]{8,})"
)
ALLOWED = {
    "benchmark",
    "docs",
    "examples",
    "experiments",
    "src",
    "tests",
    "web",
    "tools",
    "schemas",
    "eval",
    ".github",
    ".gitattributes",
    ".gitignore",
    "LICENSE",
    "README.md",
    "pyproject.toml",
    "uv.lock",
    "environment.yml",
    "MANIFEST.in",
}
BANNED = {
    ".venv",
    ".cache",
    ".git",
    ".env",
    "node_modules",
    "results",
    "__pycache__",
    "events",
    "credentials",
    "selections",
}


def inspect(name, data):
    path = PurePosixPath(name)
    require(
        not path.is_absolute()
        and ".." not in path.parts
        and not BANNED.intersection(path.parts),
        "bad path: " + name,
    )
    require(
        path.suffix
        not in {".map", ".sqlite", ".db", ".log", ".pem", ".key", ".pyc", ".dpapi"},
        "private file: " + name,
    )
    if path.suffix not in {".webp", ".woff2", ".png", ".webm", ".mp4"}:
        require(not BAD.search(data), "sensitive contents: " + name)
    if path.name == "LICENSE":
        require(data == LICENSE, "wrong license file: " + name)


def source():
    files = (
        subprocess.check_output(
            [
                "git",
                "--no-optional-locks",
                "ls-files",
                "-z",
                "--cached",
                "--others",
                "--exclude-standard",
            ],
            cwd=ROOT,
        )
        .decode()
        .split("\0")
    )
    require(
        sorted(filter(None, files)) == read(ROOT / "tools/public-files.json")["paths"],
        "source inventory differs from review",
    )
    for name in filter(None, files):
        path = ROOT / name
        require(
            not path.is_symlink()
            and path.resolve().is_relative_to(ROOT)
            and name.split("/")[0] in ALLOWED,
            "unapproved project path: " + name,
        )
        inspect(name, path.read_bytes())
    require(
        b"NO CLAUDE EXCLUSION AND RESERVATION OF RIGHTS" in LICENSE
        and b"Huang Zhanpeng" in LICENSE,
        "notice",
    )
    require((ROOT / "web/LICENSE").read_bytes() == LICENSE, "web license")
    print("Candidate sources including untracked files", len(files) - 1)


def inspect_assets():
    index = read(PUBLIC / "presentation.json")
    groups = validate_presentation(index, PUBLIC)
    print("Replay inventory", distribution_inventory(PUBLIC, groups))
    print("Media bytes", sum(v["bytes"] for v in validate_media(PUBLIC).values()))
    used = set().union(*groups.values())
    meshes = {}
    for manifest in ["manifest", "recorded", "v21"]:
        listing = json.loads(
            (PUBLIC / "traces" / (manifest + ".json")).read_text(encoding="utf8")
        )
        validator("manifest").validate(listing)
        used.update(assets(listing, PUBLIC))
        require(len({c["id"] for c in listing["cases"]}) == 6, "case collision")
        for c in listing["cases"]:
            t = validate(
                json.loads((PUBLIC / c["trace_url"]).read_text(encoding="utf8")), PUBLIC
            )
            used.update(assets(t, PUBLIC))
            require(
                t["id"] == c["id"]
                and t["summary"]["selected_round"] == c["selected_round"],
                "selection mismatch",
            )
            require(
                t["provenance"]["mode"]
                == ("recorded" if manifest == "recorded" else "scripted"),
                "provenance",
            )
            require(
                c["before"] == t["rounds"][0]["coverage"]
                and c["after"] == t["rounds"][c["selected_round"]]["coverage"],
                "coverage",
            )
            for r in t["rounds"]:
                lines = r["code"].encode().splitlines(keepends=True)
                for s in [*r["steps"], r["terminal"]]:
                    if "start_line" in s:
                        a, b = s["start_line"] - 1, s["end_line"] - 1
                        raw = b"".join(lines[a:b]) + lines[b][: s["end_col_offset"]]
                        require(
                            raw[s["col_offset"] :].decode() == s["step_source"],
                            "invalid source span",
                        )
                    if "mesh_url" not in s:
                        continue
                    file = PUBLIC / s["mesh_url"]
                    if file not in meshes:
                        meshes[file] = trimesh.load(file, force="mesh", process=False)
                    expected = np.array(
                        [s["props"]["bbox_min"], s["props"]["bbox_max"]]
                    )
                    require(
                        np.allclose(meshes[file].bounds, expected, atol=0.15),
                        "mesh frame mismatch " + file.name,
                    )
                    lines3 = json.loads((PUBLIC / s["edges_url"]).read_text())
                    require(all(len(line) > 1 for line in lines3), "empty edge")
                    points = np.vstack(lines3)
                    require(
                        points.shape[1] == 3
                        and np.isfinite(points).all()
                        and (points >= expected[0] - 0.1).all()
                        and (points <= expected[1] + 0.1).all(),
                        "edge outside part",
                    )
    all_models = {p for p in (PUBLIC / "models").rglob("*") if p.is_file()}
    require(all_models <= used, "unreferenced geometry")
    inspect_overlays(index, meshes)
    legacy = {
        p
        for p in (groups["recorded"] | groups["scripted"])
        if p.name not in {"recorded.json", "manifest.json"}
    }
    sizes = [p.stat().st_size for p in legacy if p.suffix == ".glb"]
    payload = sum(p.stat().st_size for p in legacy if p.suffix in {".glb", ".json"})
    print(
        "Legacy GLBs / max bytes / both historical sets plus edges",
        len(sizes),
        max(sizes),
        payload,
    )
    require(max(sizes) < 300000 and payload < 10000000, "geometry budget exceeded")
    expected = used | {
        PUBLIC / n
        for n in (
            "presentation.json",
            "cube.svg",
            "stage.js",
            "protocol.html",
            "traces/mini_eval.json",
            "traces/mini_eval_flash.json",
            "traces/records_sol.json",
            "traces/records_flash.json",
        )
    }
    expected.update(PUBLIC / k for k in validate_media(PUBLIC))
    from nine.verify import verify as verify_nine
    from nine.export import SLUGS

    print("Recomputed benchmark", verify_nine(PUBLIC / "benchmark/v2"))
    expected.update(
        PUBLIC / "benchmark/v2" / (n + ".json")
        for n in ("protocol", "index", *SLUGS.values())
    )
    actual = {p for p in PUBLIC.rglob("*") if p.is_file()}
    require(actual == expected, "unregistered public files " + str(actual - expected))
    for path in (PUBLIC / "traces").glob("mini_eval*.json"):
        validate_summary(json.loads(path.read_text(encoding="utf8")))
    reproduce(verify=True)


def inspect_overlays(index, meshes):
    group = next(g for g in index["collections"] if g["collection_id"] == "v21")
    listing = read(PUBLIC / group["manifest_url"])

    def mesh(path):
        file = PUBLIC / path
        if file not in meshes:
            meshes[file] = trimesh.load(file, force="mesh", process=False)
        value = meshes[file]
        require(
            np.isfinite(value.vertices).all() and len(value.faces) > 0,
            "invalid overlay",
        )
        return value

    for entry in group["cases"]:
        item = next(c for c in listing["cases"] if c["id"] == entry["case_id"])
        t = read(PUBLIC / item["trace_url"])
        for s in entry["sections"]:
            body = t["rounds"][s["round"]]["terminal"]
            bounds = mesh(body["mesh_url"]).bounds.copy()
            bounds[0, 1] = s["point"][1]
            section = mesh(s["mesh_url"])
            require(
                np.allclose(section.bounds, bounds, atol=0.15),
                "incorrect section bounds",
            )
            outline = np.vstack(read(PUBLIC / s["outline_url"]))
            require(
                np.allclose(outline[:, 1], s["point"][1], atol=1e-4),
                "misplaced cap outline",
            )
            for path in ("edges_url", "outline_url"):
                xyz = np.vstack(read(PUBLIC / s[path]))
                require(
                    np.isfinite(xyz).all()
                    and (xyz >= bounds[0] - 0.1).all()
                    and (xyz <= bounds[1] + 0.1).all(),
                    "section edges out of register",
                )
            if s.get("residual_url"):
                origin = np.array(s["probe"][:3])
                axis = np.array(s["probe"][3:6])
                length = np.linalg.norm(axis)
                axis /= length
                for key in ("residual_url", "visible_url"):
                    part = mesh(s[key])
                    delta = part.vertices - origin
                    along = delta @ axis
                    radius = np.linalg.norm(delta - np.outer(along, axis), axis=1)
                    require(
                        along.min() >= -0.01
                        and along.max() <= length + 0.01
                        and radius.max() <= s["probe"][6] + 0.01,
                        "residual outside probe",
                    )
                    # B-Rep volume equality is enforced before tessellation in produce.py.
                    fraction = 1 if key == "residual_url" else 0.5
                    require(
                        np.isclose(
                            part.volume, fraction * s["residual_mm3"], rtol=0.005
                        ),
                        "mesh does not represent the measured stock",
                    )
                    if key == "visible_url":
                        require(
                            abs(part.bounds[0, 1] - s["point"][1]) < 0.01,
                            "residual behind cut line",
                        )
        if entry["role"] == "cutters":
            step = next(s for s in t["rounds"][0]["steps"] if s.get("tool_url"))
            cutter = mesh(step["tool_url"])
            require(
                np.allclose(cutter.bounds[:, 2], [8, 20], atol=0.001),
                "wrong cutter direction",
            )
            axes = []
            for c in t["contract_assertions"]:
                if c["raw"].startswith("clear="):
                    x, y = map(float, c["raw"].split("(")[1].split(",")[:2])
                    if np.isclose(np.hypot(x, y), 52):
                        axes.append((x, y))
            require(len(axes) == 6, "missing bolt locations")
            for axis in axes:
                require(
                    np.min(np.linalg.norm(cutter.vertices[:, :2] - axis, axis=1))
                    < 3.01,
                    "tool not registered to bolt circle",
                )


def site(root, prefix):
    index = (root / "index.html").read_text(encoding="utf8")
    require(prefix + "assets/" in index, "incorrect base URL")
    report = (root / "benchmark.html").read_text(encoding="utf8")
    require(
        prefix + "assets/" in report and "stage.js" not in report,
        "invalid benchmark entry",
    )
    require(
        all(
            ref.startswith(prefix) and (root / ref.removeprefix(prefix)).is_file()
            for ref in re.findall(r'(?:src|href)="([^"]+)"', report)
        ),
        "broken benchmark URL",
    )
    for path in PUBLIC.rglob("*"):
        if path.is_file():
            require(
                (root / path.relative_to(PUBLIC)).read_bytes() == path.read_bytes(),
                "stale asset: " + path.name,
            )
    require(
        (root / "LICENSE").read_bytes() == LICENSE
        and (root / "THIRD_PARTY_NOTICES.txt").stat().st_size > 5000,
        "notices",
    )
    files = [p for p in root.rglob("*") if p.is_file()]
    for p in files:
        require(p.resolve().is_relative_to(root.resolve()), "symlink")
        inspect(p.relative_to(root).as_posix(), p.read_bytes())
    expected = {
        p.relative_to(PUBLIC).as_posix() for p in PUBLIC.rglob("*") if p.is_file()
    }
    expected.update(
        {"index.html", "benchmark.html", "LICENSE", "THIRD_PARTY_NOTICES.txt"}
    )
    shipped = {p.relative_to(root).as_posix() for p in files}
    require(
        {n for n in shipped if not n.startswith("assets/")} == expected,
        "stale site assets",
    )
    require(
        (root / "THIRD_PARTY_NOTICES.txt").read_bytes()
        == (ROOT / "web/THIRD_PARTY_NOTICES.txt").read_bytes(),
        "stale legal notice",
    )
    require(prefix + "stage.js" in index, "wrong poster loader base")
    # Traverse generated URLs so an obsolete chunk cannot ride along in a new build.
    pool = {p.name: p for p in (root / "assets").rglob("*") if p.is_file()}
    frontier = [root / "index.html", root / "benchmark.html"]
    while frontier:
        raw = frontier.pop().read_bytes()
        for name in list(pool):
            if name.encode() in raw:
                chunk = pool.pop(name)
                if chunk.suffix in (".css", ".js"):
                    frontier.append(chunk)
    require(not pool, "stale Vite assets " + str(list(pool)))
    if prefix != "/":
        require(
            not any("LiveRunDrawer" in p.name for p in files),
            "live controls in static build",
        )
    print(root.name, len(files), "files", sum(p.stat().st_size for p in files), "bytes")


def packages(folder):
    from versioning import version, check_sums

    tag = version()
    check_sums(folder, tag)
    (wheel,) = folder.glob("*.whl")
    (archive,) = folder.glob("*.tar.gz")
    with zipfile.ZipFile(wheel) as z:
        wheel_files = {n: z.read(n) for n in z.namelist() if not n.endswith("/")}
    with tarfile.open(archive) as z:
        require(all(x.isfile() or x.isdir() for x in z), "source symlink")
        sdist = {
            x.name.partition("/")[2]: z.extractfile(x).read() for x in z if x.isfile()
        }
    for files, name in [(wheel_files, "wheel"), (sdist, "source")]:
        for n, data in files.items():
            inspect(n, data)
            top = n.split("/")[0]
            if name == "wheel":
                require(
                    top == "geoassert" or top.endswith(".dist-info"), "wheel allowlist"
                )
            else:
                require(
                    top in ALLOWED | {"PKG-INFO", "setup.cfg"}, "source allowlist: " + n
                )
        prefix = "" if name == "wheel" else "src/"
        base = prefix + "geoassert/resources/"
        for dest in (
            "schemas/presentation.schema.json",
            "schemas/trace.schema.json",
            "web/local-dist/index.html",
            "schemas/benchmark.schema.json",
            "schemas/benchmark-records.schema.json",
            "web/local-dist/benchmark.html",
            "web/local-dist/benchmark/v2/index.json",
            "web/local-dist/benchmark/v2/protocol.json",
            "web/local-dist/LICENSE",
            "web/local-dist/THIRD_PARTY_NOTICES.txt",
            "eval/summary.json",
            "eval/summary_flash.json",
        ):
            require(base + dest in files, "missing " + dest)
        for path in (ROOT / "web/local-dist").rglob("*"):
            if path.is_file():
                require(
                    files[base + path.relative_to(ROOT).as_posix()]
                    == path.read_bytes(),
                    "bundle drift",
                )
        expected = {
            base + path.relative_to(ROOT).as_posix()
            for path in (ROOT / "web/local-dist").rglob("*")
            if path.is_file()
        }
        require(
            {n for n in files if n.startswith(base + "web/local-dist/")} == expected,
            "stale bundled UI",
        )
        if name == "source":
            for path in (
                PUBLIC,
                ROOT / "eval/nine",
                ROOT / "web/scripts",
                ROOT / "web/src",
                ROOT / "schemas",
            ):
                for file in path.rglob("*"):
                    if file.is_file() and "__pycache__" not in file.parts:
                        require(
                            files.get(file.relative_to(ROOT).as_posix())
                            == file.read_bytes(),
                            "source distribution drift: " + file.name,
                        )
            for path in (
                "tools/render_showreel.py",
                "examples/showcase_specs/parts_v21.py",
                "web/approved-media.json",
                "web/benchmark.html",
                "eval/run_nine.py",
                "eval/nine/history/sandbox.py.txt",
                "eval/nine/public-v2.json",
                "tools/rc-env/uv.lock",
                "tools/rc-env/pyproject.toml",
                "tools/public-files.json",
                "docs/releases/0.3.0.md",
            ):
                require(path in files, "missing build source " + path)
        metadata = next(
            v for k, v in files.items() if k.endswith("/METADATA") or k == "PKG-INFO"
        )
        fields = BytesParser().parsebytes(metadata, headersonly=True)
        require(
            fields["Name"] == "geoassert" and fields["Version"] == tag,
            "distribution identity",
        )
        require(
            b"License-Expression: LicenseRef-MITNC-1.0" in metadata
            and b"License-File: LICENSE" in metadata,
            "metadata",
        )
        require(
            any(
                n.endswith("licenses/LICENSE") if name == "wheel" else n == "LICENSE"
                for n in files
            ),
            "license",
        )
        if name == "wheel":
            py_files = {
                n
                for n in files
                if n.startswith("geoassert/") and not n.startswith(base)
            }
            expected_py = {
                "geoassert/" + p.relative_to(ROOT / "src/geoassert").as_posix()
                for p in (ROOT / "src/geoassert").glob("*.py")
            }
            require(py_files == expected_py, "unexpected wheel sources")
            for path in py_files:
                require(
                    files[path] == (ROOT / "src" / path).read_bytes(),
                    "installed Python drift",
                )
        print(name, len(files), "entries")
    for pages in folder.glob("*.zip"):
        from package_pages import pages_archive

        info = pages_archive(ROOT / "web/dist", pages, False)
        print("Pages ZIP", info["entries"], "files", info["sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dist", type=Path)
    parser.add_argument(
        "--source-only",
        action="store_true",
        help="audit source assets when historical build outputs are preserved",
    )
    args = parser.parse_args()
    if args.dist and args.source_only:
        parser.error("--source-only may not skip distribution checks with --dist")
    from check_frozen import inspect as verify_inputs
    from versioning import version

    print("Release", version(), "verified frozen paths", verify_inputs()["verified"])
    if (ROOT / ".git").exists():
        source()
    inspect_assets()
    if args.source_only:
        sys.exit(0)
    for path, base in (("web/dist", "/GeoAssert/"), ("web/local-dist", "/")):
        if (ROOT / path).exists():
            site(ROOT / path, base)
    if args.dist:
        require(
            all(
                (ROOT / path / "benchmark.html").is_file()
                for path in ("web/dist", "web/local-dist")
            ),
            "both built sites required",
        )
        packages(args.dist)
