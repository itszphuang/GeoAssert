"""Capture the first eligible model trajectory for each of six authored briefs."""

import json
from pathlib import Path
import sys

from geoassert.agent import run
from geoassert.isolated import DockerRunner
from geoassert.contracts import validate, validator, require
from geoassert.exporter import atomic, write_json
from geoassert.repair import digest
from providers import CampaignProvider
from meter import ASTRA, GateError
from paired import pin

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "examples/showcase_specs"))
from parts import cases


def execute(ledger, resolve, image, work):
    dst = work / "astra"
    dst.mkdir(exist_ok=True)
    pin(
        dst / "plan.json",
        dict(
            model=ASTRA,
            phase=4,
            source_sha256=digest(
                (ROOT / "examples/showcase_specs/parts.py").read_text(encoding="utf8")
            ),
            image=image,
            plans={
                c.id: "medium" if c.id == "stepped_manifold" else "low" for c in cases()
            },
        ),
    )
    runner = DockerRunner(image, export=True)
    for case in cases():
        folder = dst / case.id
        if (folder / "trace.json").exists():
            trace = validate(
                json.loads((folder / "trace.json").read_text(encoding="utf8")), folder
            )
        else:
            provider = CampaignProvider(
                ledger,
                resolve,
                ASTRA,
                4,
                "showcase-v1/" + case.id,
                effort="medium" if case.id == "stepped_manifold" else "low",
            )
            params = case.kwargs()
            params.update(
                mode="recorded",
                provider=provider,
                run_id="recording_" + case.id,
                model_version=ASTRA,
                directory=folder,
                isolated_runner=runner,
                timeout=90,
            )
            trace = run(**params)
            write_json(
                folder / "request-index.json",
                dict(
                    requests=provider.request_ids,
                    prompts=provider.requests,
                    failure=provider.failure,
                ),
            )
            if provider.failure and provider.failure.startswith(
                ("channel", "campaign", "http_401", "http_403", "http_429", "pending")
            ):
                raise GateError("channel blocked")
        print(
            case.id,
            [
                (r["verdict"], r["coverage"]["passed"], r["decision"])
                for r in trace["rounds"]
            ],
            trace["summary"]["stop_reason"],
            flush=True,
        )


def export(work):
    from providers import BLOCK

    public = ROOT / "web/public"
    cards = []
    for case in cases():
        folder = work / "astra" / case.id
        data = json.loads((folder / "trace.json").read_text(encoding="utf8"))
        validate(data, folder)
        require(
            data["provenance"]["model_version"] == ASTRA
            and data["provenance"]["mode"] == "recorded",
            "source",
        )
        require(
            len(data["rounds"]) > 1
            and all(r["source"] == "model" for r in data["rounds"][1:]),
            "missing recorded response",
        )
        for r in data["rounds"]:
            for s in [*r["steps"], r["terminal"]]:
                s.pop("step_url", None)
                for k in ("mesh_url", "edges_url", "tool_url"):
                    if k in s:
                        name = s[k]
                        path = Path("models") / ("recorded_" + case.id) / name
                        # Reuse identical CAD files from the authored replay.
                        original = Path("models") / case.id / name
                        raw = (folder / name).read_bytes()
                        if (public / original).is_file() and (
                            public / original
                        ).read_bytes() == raw:
                            path = original
                        else:
                            atomic(public / path, raw)
                        s[k] = path.as_posix()
        validate(data, public)
        require(
            not BLOCK.search(json.dumps(data, ensure_ascii=False)),
            "public string review required",
        )
        url = f"traces/recorded_{case.id}.json"
        write_json(public / url, data)
        first = data["rounds"][0]
        index = data["summary"]["selected_round"]
        last = data["rounds"][index]
        cards.append(
            dict(
                id=case.id,
                title=case.title,
                category=case.category,
                trace_url=url,
                poster_url=f"posters/recorded_{case.id}_before.webp",
                after_url=f"posters/recorded_{case.id}_after.webp",
                finding=case.finding.split(". ")[0].rstrip(".") + ".",
                source="Recorded model repair · OCCT measured",
                verdict=last["verdict"],
                selected_round=index,
                before=first["coverage"],
                after=last["coverage"],
            )
        )
    manifest = dict(schema_version="2.0", cases=cards)
    validator("manifest").validate(manifest)
    write_json(public / "traces/recorded.json", manifest)
