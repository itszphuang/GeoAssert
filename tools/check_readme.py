"""Verify local documentation links and reconstruct recruiting-page claims offline."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit
from urllib.request import build_opener, ProxyHandler, Request

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))
from nine.plan import read, ensure, HERE
from nine.disclosure import SITE

ROOT = Path(__file__).resolve().parents[1]


def anchors(text):
    return {
        re.sub(r"[^\w\s-]", "", heading.lower()).replace(" ", "-")
        for heading in re.findall(r"^#+\s+(.+?)\s*$", text, re.M)
    }


def links(path, external=False):
    doc = path.read_text(encoding="utf8")
    local = 0
    urls = set()
    for raw in re.findall(r"\]\(([^)\s]+)\)", doc):
        target = urlsplit(raw)
        if target.scheme:
            ensure(
                target.scheme == "https"
                or (target.hostname == "127.0.0.1" and target.scheme == "http"),
                "unexpected protocol",
            )
            if target.hostname != "127.0.0.1":
                urls.add(raw)
            continue
        dest = (path.parent / unquote(target.path)).resolve() if target.path else path
        ensure(
            dest.is_relative_to(ROOT) and dest.exists(),
            "broken local link in " + path.name + ": " + raw,
        )
        if target.fragment and dest.suffix == ".md":
            ensure(
                unquote(target.fragment) in anchors(dest.read_text(encoding="utf8")),
                "missing anchor " + raw,
            )
        local += 1
    checked = {}
    if external:
        client = build_opener(ProxyHandler({}))
        for url in sorted(urls):
            try:
                with client.open(
                    Request(
                        url, headers={"User-Agent": "GeoAssert-Release-Link-Check"}
                    ),
                    timeout=25,
                ) as resp:
                    ensure(
                        resp.geturl().startswith("https://")
                        and resp.status == 200
                        and resp.read(1),
                        "empty link",
                    )
                    checked[url] = resp.status
            except Exception as error:
                checked[url] = type(error).__name__
    return dict(
        document=path.relative_to(ROOT).as_posix(),
        local=local,
        remote=len(urls),
        checked=checked,
    )


def claims():
    index = read(SITE / "index.json")
    text = (ROOT / "README.md").read_text(encoding="utf8")
    proof = read(HERE / "evidence.json")
    groups = {
        "standard": "Standard",
        "complex": "Complex",
        "pressure": "False-alarm pressure",
    }
    models = index["models"]
    totals = {}
    for key, title in groups.items():
        values = []
        for arm in "ABCDE":
            rows = [m["groups"][key]["arms"][arm] for m in models]
            n = sum(v["planned"] for v in rows)
            correct = sum(v["correct"] for v in rows)
            values.append(f"{correct}/{n}")
        ensure(
            "| " + title + " | " + " | ".join(values) + " |" in text,
            "incorrect summary row " + title,
        )
        totals[key] = values
    tids = {
        t["id"]
        for t in index["tasks"]
        if t["group"] in ("dependencies", "topology", "multiple")
    }
    silent = {
        tid
        for tid in tids
        if (initial := proof["independent/r0/" + tid + ".json"])["executable"]
        and initial["outcome"] == "incorrect"
    }
    rows = [
        r
        for model in models
        for r in read(SITE / model["file"])["rows"]
        if not r["repeat"] and r["task"] in silent
    ]
    repairs = sum(r["outcome"] == "correct" for r in rows if r["arm"] == "C")
    no_calls = sum(len(r["calls"]) for r in rows if r["arm"] == "B") == 0
    n = len(silent) * len(models)
    ensure(
        len(rows) == 5 * n
        and no_calls
        and f"{len(silent)} faulty programs" in text
        and f"{repairs}/{n}" in text
        and "zero calls" in text,
        "silent repairs",
    )
    pair = [
        sum(m["groups"]["complex"]["pairs"]["B"][k] for m in models)
        for k in ("wins", "losses", "ties", "unresolved")
    ]
    ensure(
        f"{pair[0]} wins, {pair[1]} loss, {pair[2]} ties" in text and not pair[3],
        "complex pairs",
    )
    calls = [
        sum(m["groups"]["complex"]["arms"][k]["bill"]["calls"] for m in models)
        for k in "CB"
    ]
    ensure(
        f"{calls[0]} and {calls[1]} repair requests" in text, "unequal request counts"
    )
    stable = [
        sum(m["stability"][k] for m in models)
        for k in ("consistent", "complete", "always_correct", "always_wrong")
    ]
    ensure(
        f"{stable[0]}/{stable[1]}" in text
        and f"**{stable[2]}** were always correct" in text
        and f"**{stable[3]}** always incorrect" in text,
        "triplets",
    )
    stress = sum(m["groups"]["pressure"]["arms"]["C"]["regressed"] for m in models)
    ensure(f"{stress}/{12 * len(models)}" in text, "pressure denominator")
    ensure(
        all(f"{index[k]:,}" in text for k in ("first", "planned", "repeats"))
        and f"{len(models)} × {len(index['tasks'])} × {len(index['arms'])}" in text,
        "planned totals",
    )
    ensure(
        index["unresolved"] == 4
        and sum(m["main"]["unknown"] + m["extra"]["unknown"] for m in models) == 5
        and index["status"] == "partial"
        and "four unresolved" in text
        and "five unconfirmed" in text,
        "exceptions need review",
    )
    return dict(
        totals=totals,
        executable_complex=len(silent),
        repaired=repairs,
        silent_B_calls=0,
        comparison=pair,
        stability=stable,
        regressions=stress,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--external", action="store_true", help="Check HTTPS links in the root README"
    )
    a = p.parse_args()
    result = links(ROOT / "README.md", a.external)
    report = {
        "readme": result,
        "claims": claims(),
        "docs": [
            links(f)
            for f in (
                ROOT / "docs/releases/0.3.0.md",
                ROOT / "docs/nine-model-benchmark.md",
                ROOT / "docs/reproduction.md",
                ROOT / "experiments/README.md",
                ROOT / "docs/migration.md",
            )
        ],
    }
    print(json.dumps(report, indent=2))
    ensure(
        all(v == 200 for v in result["checked"].values()),
        "one or more public links unavailable",
    )


if __name__ == "__main__":
    main()
