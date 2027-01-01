"""Resolve signed-off viewing positions against the unchanged 2.0 evidence."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

from .assertions import numbers, parse_assertions
from .contracts import assets, require, validate, validator
from .exporter import FRAME
from .repair import results_of

SOURCE = "Seeded defect · Scripted repair · OCCT measured"
COLLECTIONS = {
    "v21": ("traces/v21.json", "scripted", "v2.1 · Scripted repairs"),
    "recorded": ("traces/recorded.json", "recorded", "Original model recordings"),
    "scripted": ("traces/manifest.json", "scripted", "v2 · Earlier scripted repairs"),
}
CATEGORIES = {
    "compound_multi_round": "port",
    "direction_error": "cutters",
    "fillet_crash": "blend",
    "topology_hole": "pin",
    "dimension_drift": "pitch",
    "symmetry_violation": "mirror",
}
MEDIA = {
    "media/showreel.webm",
    "media/showreel.mp4",
    "media/showreel-mobile.webm",
    "media/showreel-mobile.mp4",
    "media/showreel.webp",
    "media/showreel-mobile.webp",
}


def read(path):
    return json.loads(Path(path).read_text(encoding="utf8"))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def one(items, message):
    matches = list(items)
    require(len(matches) == 1, message)
    return matches[0]


def probe_for(t, cid):
    declaration = one(
        (c for c in t["contract_assertions"] if c["id"] == cid), "missing probe"
    )
    require(
        declaration["required"]
        and declaration["scope"] == "final"
        and declaration["unit"] == "mm³"
        and not declaration["relative"],
        "wrong probe scope or unit",
    )
    (a,) = parse_assertions("@assert final " + declaration["raw"])
    require(
        a.key == "clear" and a.tol == declaration["tolerance"],
        "not a clearance cylinder",
    )
    return numbers(a.value, 7), a.tol


def terminal_result(r, cid):
    return one(
        (c for c in r["final_assertions"] if c["check_id"] == cid),
        "terminal check unavailable",
    )


def film_for(t, entry):
    """No timelines calculated from a step, a legacy trace or a neighboring round."""
    cid = entry["station"]["check_id"]
    probe, tolerance = probe_for(t, cid)
    start = t["rounds"][entry["station"]["round"]]
    end = t["rounds"][t["summary"]["selected_round"]]
    rejected = one(
        (r for r in t["rounds"] if r["decision"] == "rejected_rollback"),
        "missing rejected attempt",
    )
    require(
        start["round_index"] == 0
        and end["parent_round"] == rejected["retained_round"] == 0
        and rejected["round_index"] == 1
        and end["round_index"] == 2,
        "unexpected retry lineage",
    )
    require(
        start["verdict"] == "FAIL"
        and start["terminal"]["valid_output"]
        and end["verdict"] == "PASS"
        and end["terminal"]["valid_output"]
        and start["contract_revision"] == end["contract_revision"],
        "non-comparable terminal bodies",
    )
    before, after = (terminal_result(r, cid) for r in (start, end))
    require(
        before["status"] == "fail"
        and before["measured"] > tolerance
        and after["status"] == "pass"
        and after["measured"] == 0,
        "misleading clearance comparison",
    )
    require(
        entry["role"] == "port"
        and probe[0] > 0
        and probe[2:5] == [0, 0, 0]
        and all(
            abs(r["terminal"]["props"]["bbox_min"][2] - probe[2]) < 1e-6
            and abs(r["terminal"]["props"]["bbox_max"][2] - probe[2] - probe[5]) < 1e-6
            for r in (start, end)
        ),
        "not a full-length right-port probe",
    )
    lines = [
        line
        for line in end["unified_diff_from_parent"].splitlines()
        if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))
    ]
    require(
        len(lines) == 2
        and "depth=" in lines[0]
        and "depth=" not in lines[1]
        and "cboreHole" in lines[0]
        and "cboreHole" in lines[1],
        "edit no longer matches film",
    )
    cov = end["coverage"]
    require(0 < cov["required"] == cov["passed"], "unverified terminal coverage")
    captions = [
        (0, 180, "Six precision parts"),
        (180, 360, "The right port stops inside the block."),
        (
            360,
            540,
            f"R{rejected['round_index']} rejected. Retry from R{end['parent_round']} without the depth limit.",
        ),
        (540, 720, "The port is clear. Required checks pass."),
        (720, 840, "Inspect the blocked port"),
    ]
    return {
        "collection_id": "v21",
        "case_id": t["id"],
        "check_id": cid,
        "scope": "final",
        "unit": "mm³",
        "probe": probe,
        "initial": start["round_index"],
        "rejected": rejected["round_index"],
        "parent": end["parent_round"],
        "selected": end["round_index"],
        "before": before["measured"],
        "after": after["measured"],
        "required": cov["required"],
        "passed": cov["passed"],
        "verdict": end["verdict"],
        "patch": lines,
        "trace_sha256": entry["trace_sha256"],
        "fps": 60,
        "frames": 840,
        "cues": [{"start": a, "end": b, "caption": c} for a, b, c in captions],
    }


def check_station(entry, t, new):
    target = entry["station"]
    rounds = t["rounds"]
    require(target["round"] == 0 and rounds, "unknown diagnostic round")
    r = rounds[0]
    check = one(
        (a for a in results_of(r) if a["check_id"] == target["check_id"]),
        "no diagnostic check",
    )
    scope = (
        "unmapped"
        if check in r["unmapped_assertions"]
        else "final"
        if check in r["final_assertions"]
        else "step"
    )
    require(
        target["scope"] == scope
        and target["step_index"] == check.get("implicated_step")
        and check["status"] != "pass",
        "wrong diagnostic scope",
    )
    role = entry["role"]
    require(CATEGORIES.get(t["category"]) == role, "role mismatch")
    if target["layer"] == "tool":
        require(
            role == "cutters"
            and any(
                s.get("tool_url") and s["index"] == target["step_index"]
                for s in r["steps"]
            ),
            "unregistered cutting tool",
        )
    if role == "blend":
        require(
            scope == "unmapped"
            and r["verdict"] == "EXEC_ERROR"
            and not r["terminal"].get("mesh_url"),
            "invalid execution diagnostic",
        )
    if new:
        expected = {
            "port": "section",
            "cutters": "tool",
            "pin": "section",
            "pitch": "solid",
            "mirror": "plane",
            "blend": "solid",
        }
        require(target["layer"] == expected[role], "wrong inspection layer")
        require(("gap" in entry) == (role in ("cutters", "pin")), "wrong comparison")
        if "gap" in entry:
            gap = entry["gap"]
            require(
                gap["round"] == 0
                and gap["step_index"] == target["step_index"]
                and gap["before_url"] != gap["after_url"],
                "unregistered comparison",
            )
        require(
            ("operation_check" in target) == (role == "port"), "missing machining step"
        )
    if "operation_check" in target:
        c = one(
            (
                a
                for s in r["steps"]
                for a in s["assertions"]
                if a["check_id"] == target["operation_check"]
            ),
            "unresolved operation",
        )
        require(
            c["status"] == "fail"
            and c.get("implicated_step")
            and any(
                s["index"] == c["implicated_step"] and s["label"] == "cboreHole"
                for s in r["steps"]
            ),
            "unrelated operation",
        )
    require(
        [s["round"] for s in entry["stills"]] == list(range(len(rounds))),
        "invalid stills",
    )
    for still, record in zip(entry["stills"], rounds):
        expected_step = (
            None
            if record["terminal"].get("mesh_url")
            else next(
                (s["index"] for s in reversed(record["steps"]) if s.get("mesh_url")),
                None,
            )
        )
        require(
            still["diagnostic_step"] == expected_step
            and (record["terminal"].get("mesh_url") or expected_step is not None),
            "diagnostic preview mislabeled",
        )
    require(
        math.isfinite(math.hypot(*entry["camera"]))
        and math.hypot(*entry["camera"]) > 0,
        "invalid camera",
    )
    sections = entry["sections"]
    require(
        [s["round"] for s in sections]
        == (list(range(len(rounds))) if target["layer"] == "section" else []),
        "section registration incomplete",
    )
    for s in sections:
        cid = s["check_id"]
        probe, tolerance = probe_for(t, cid)
        result = terminal_result(rounds[s["round"]], cid)
        require(
            cid == target["check_id"]
            and s["probe"] == probe
            and s["normal"] == [0, 1, 0]
            and s["point"] == [0, probe[1], 0]
            and probe[4] == 0
            and s["camera"][1] < 0,
            "wrong section plane or probe",
        )
        require(
            result["measured"] is not None
            and abs(result["measured"] - s["residual_mm3"]) <= tolerance
            and ("visible_url" in s)
            == ("residual_url" in s)
            == (result["status"] == "fail"),
            "residual mismatch",
        )


def validate_presentation(index, base, *, images=True):
    """Require the union of registered assets. Return per-collection path sets."""
    validator("presentation").validate(index)
    json.dumps(index, allow_nan=False)
    base = Path(base).resolve()
    groups = {}
    pairs = set()
    for group in index["collections"]:
        collection = group["collection_id"]
        require(collection not in groups, "duplicate collection")
        path, mode, label = COLLECTIONS[collection]
        require(
            (group["manifest_url"], group["mode"], group["label"])
            == (path, mode, label),
            "unregistered collection origin",
        )
        require(
            group["manifest_sha256"] == sha(base / path), "manifest digest mismatch"
        )
        manifest = read(base / path)
        validator("manifest").validate(manifest)
        used = groups[collection] = {base / path}
        if images:
            used.update(assets(group, base))
            used.update(assets(manifest, base))
        require(len({e["role"] for e in group["cases"]}) == 6, "missing role")
        for item in manifest["cases"]:
            cid = item["id"]
            require((collection, cid) not in pairs, "duplicate replay pair")
            pairs.add((collection, cid))
            entry = one(
                (e for e in group["cases"] if e["case_id"] == cid),
                "case registration mismatch",
            )
            new = collection == "v21"
            prefix = {"v21": "v21_", "recorded": "recorded_", "scripted": ""}[
                collection
            ]
            url = item["trace_url"]
            require(
                url == f"traces/{prefix}{cid}.json"
                and sha(base / url) == entry["trace_sha256"],
                "trace digest or origin mismatch",
            )
            t = validate(read(base / url), base)
            require(
                t["geometry"] == FRAME
                and t["id"] == cid
                and t["title"] == item["title"]
                and t["category"] == item["category"],
                "inconsistent case",
            )
            prov = t["provenance"]
            require(
                prov["mode"] == mode
                and prov["initial_source"] == "scripted"
                and prov["defect_origin"] == "seeded"
                and t["rounds"][0]["source"] == "scripted",
                "unexpected origin",
            )
            if mode == "scripted":
                require(
                    not prov["model_name"]
                    and not prov["model_version"]
                    and all(
                        r["source"] == "scripted" and r["prompt_status"] == "not_sent"
                        for r in t["rounds"]
                    ),
                    "model credit on script",
                )
            else:
                require(
                    prov["model_version"] == "gpt-6.3-astra"
                    and all(
                        r["source"] == "model"
                        and r["prompt_status"] == "withheld"
                        and r["usage"]["input_tokens"] > 0
                        for r in t["rounds"][1:]
                    ),
                    "unverified recording",
                )
            selected = t["summary"]["selected_round"]
            require(
                selected == item["selected_round"]
                and item["verdict"] == t["summary"]["verdict"]
                and item["before"] == t["rounds"][0]["coverage"]
                and item["after"] == t["rounds"][selected]["coverage"],
                "selection or coverage mismatch",
            )
            check_station(entry, t, new)
            if new:
                require(
                    item["source"] == SOURCE
                    and item["poster_url"] == entry["stills"][0]["image_url"]
                    and item["after_url"] == entry["stills"][selected]["image_url"],
                    "preview drift",
                )
                if entry["role"] == "port":
                    require(
                        film_for(t, entry) == index["film"],
                        "film conflicts with evidence",
                    )
            used.add(base / url)
            used.update(assets(t, base))
            if images:
                for file in assets(entry, base):
                    prefix = (
                        f"inspection/{collection}/{cid}_"
                        if file.suffix == ".webp"
                        else f"models/v21/{cid}/"
                    )
                    require(
                        file.relative_to(base).as_posix().startswith(prefix),
                        "asset outside case",
                    )
    require(set(groups) == set(COLLECTIONS), "missing collection")
    if images:
        all_assets = set().union(*groups.values())
        for folder in ("models", "posters", "inspection"):
            extra = {p for p in (base / folder).rglob("*") if p.is_file()} - all_assets
            require(not extra, "orphan asset: " + str(next(iter(extra), "")))
        for path in groups["v21"]:
            if path.parent.parent == (base / "models/v21"):
                require(sha(path).startswith(path.stem), "geometry digest mismatch")
    return groups


def check_budget(sizes, *, legacy=False):
    """Strict per-file and aggregate byte ceilings, shared by tests and release audit."""
    largest = max(
        (size for path, size in sizes.items() if Path(path).suffix == ".glb"), default=0
    )
    total = sum(sizes.values())
    require(largest < (300_000 if legacy else 350_000), "GLB budget exceeded")
    require(
        total < (10_000_000 if legacy else 14_000_000), "collection budget exceeded"
    )
    return {"files": len(sizes), "max_glb": largest, "bytes": total}


def distribution_inventory(base, groups):
    """Measure distinct shipped paths, retaining both historical budget scopes."""
    base = Path(base).resolve()
    sizes = lambda paths: {
        p.relative_to(base).as_posix(): p.stat().st_size for p in paths
    }
    legacy = groups["scripted"] | groups["recorded"]
    history = {p for p in legacy if (base / "inspection") not in p.parents}
    old_script = {
        p
        for p in groups["scripted"]
        if (base / "inspection") not in p.parents
        and p != base / COLLECTIONS["scripted"][0]
    }
    # The original release audit counted manifest references, not the manifests themselves.
    old_data = {
        p
        for p in history
        if p.suffix in {".glb", ".json"}
        and p not in {base / COLLECTIONS[k][0] for k in ("scripted", "recorded")}
    }
    shared = groups["scripted"] & groups["recorded"]
    new = groups["v21"] | {base / "presentation.json"}
    require(not (new & legacy), "new collection reused an archived path")
    result = {
        "legacy_scripted": check_budget(sizes(old_script), legacy=True),
        "legacy_data": check_budget(sizes(old_data), legacy=True),
        "v21": check_budget(sizes(new)),
    }
    for label, paths in (
        ("legacy_with_previews", legacy),
        ("legacy_shared", shared),
        ("combined", new | legacy),
        ("archived_only", history),
    ):
        result[label] = {"files": len(paths), "bytes": sum(sizes(paths).values())}
    return result


def validate_media(base):
    base = Path(base)
    pin = read(base.parent / "approved-media.json")
    require(
        sha(base / "presentation.json") == pin["presentation_sha256"],
        "stale film index",
    )
    actual = {
        p.relative_to(base).as_posix()
        for p in base.rglob("*")
        if p.is_file()
        and (p.suffix in (".webm", ".mp4") or base / "media" in p.parents)
    }
    require(actual == set(pin["files"]) == MEDIA, "unregistered media")
    for name, record in pin["files"].items():
        path = base / name
        require(
            sha(path) == record["sha256"] and path.stat().st_size == record["bytes"],
            "film digest mismatch",
        )
        cap = (
            250000
            if name.endswith(".webp")
            else 4000000
            if "-mobile" in name
            else 10000000
        )
        require(record["bytes"] <= cap, "media budget exceeded")
    return pin["files"]
