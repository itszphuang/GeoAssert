"""Version 2 of the public view. The experiment and v1 manifest stay immutable.

Public verification checks the old summary byte-for-byte using its original
file commitments. The host can additionally reconstruct every public row from
the sealed v1 ZIP, including the time-band reduction.
"""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from zipfile import ZipFile

from .aggregate import summarize
from .meter import LIMIT, RATES, bound, currency, idle, price
from .plan import (
    BATCH,
    HERE,
    MAX_INPUT,
    MAX_OUTPUT,
    MODELS,
    ROOT,
    WORK,
    ensure,
    file_hash,
    historical,
    pin,
    read,
    wire,
)

VERSION = 2
SITE = ROOT / "web/public/benchmark/v2"
MANIFEST = HERE / "public-v2.json"
V1_MANIFEST = "38431ba6024c47e2199aab501a81063c48fb34cdb117858a9590bd3d0617e60c"
V1_PROTOCOL = "a23a7058de73e8bc0e83e4fe3718fcafc15ee8c0f447b440d6407783e74c5261"


def original():
    ensure(file_hash(HERE / "release.json") == V1_MANIFEST, "v1 commitments changed")
    ensure(
        file_hash(HERE / "protocol.json") == V1_PROTOCOL, "original protocol changed"
    )
    return read(HERE / "release.json")


def checksum(value):
    return sha256(wire(value) + b"\n").hexdigest()


def public_protocol(protocol):
    # Explicit allowlist; administrative ceilings, opening balances and planning
    # estimates are available only in the frozen source, never in the runtime.
    fields = (
        "batch",
        "models",
        "max_input_tokens",
        "max_output_including_reasoning",
        "max_repairs",
        "algorithm",
        "arm_labels",
        "common_input",
        "diagnostic_policy",
        "first",
        "additional",
        "groups",
        "repeat_tasks",
        "repeat_arm",
        "extra_runs",
        "scoring",
        "temperature",
        "fx",
        "families",
        "image",
        "input_origin",
        "prompts",
        "tasks",
        "placement_sha256",
    )
    return dict(
        **{k: protocol[k] for k in fields},
        version=VERSION,
        frozen_date=protocol["frozen_at"][:10],
        source_sha256=V1_PROTOCOL,
        tariffs=read(HERE / "rates.json"),
        time_policy="Flat, peak or off-peak as determined at collection. No request timestamps.",
    )


def tariff(model, start, end):
    ensure(end >= start, "provider clock reversal")
    if not RATES[model]["peak"]:
        return "flat"
    return "off_peak" if idle(start) and idle(end) and end - start < 3600 else "peak"


def price_band(model, usage, band):
    """Reprice directly from the published band, with no invented timestamps."""
    r = RATES[model]
    ensure(
        band in (("off_peak", "peak") if r["peak"] else ("flat",)), "invalid time band"
    )
    ensure(
        set(usage) == {"input", "output", "cached", "cache_write", "reasoning"}
        and all(type(x) is int and x >= 0 for x in usage.values()),
        "invalid token counts",
    )
    inp, out, hits, writes, reason = (
        usage[k] for k in ("input", "output", "cached", "cache_write", "reasoning")
    )
    ensure(
        0 < inp <= MAX_INPUT and reason <= out <= MAX_OUTPUT and hits + writes <= inp,
        "invalid token limits",
    )
    ensure(not writes or currency(model) == "USD", "unexpected cache write")
    debit = (inp - writes) * r["input"] + writes * r["write"] + out * r["output"]
    estimate = (
        (inp - hits - writes) * r["input"]
        + hits * r["hit"]
        + writes * r["write"]
        + out * r["output"]
    )
    if band == "off_peak":
        estimate //= 2
    ensure(0 <= estimate <= debit <= bound(model), "bill exceeds envelope")
    return debit, estimate


def sanitize(call, model):
    data = deepcopy(call)
    start, end = data.pop("started"), data.pop("ended")
    band = data["tariff_band"] = tariff(model, start, end)
    ensure(data["hold"] == bound(model), "original reservation differs")
    if data["status"] == "settled":
        fee = (data["charge"], data["estimate"])
        ensure(
            price(model, data["usage"], start, end)
            == fee
            == price_band(model, data["usage"], band),
            "public pricing is not equivalent",
        )
        data["hold"] = None
    else:
        ensure(
            data["status"] == "unknown"
            and data["charge"] is data["estimate"] is data["usage"] is None,
            "unconfirmed price was imputed",
        )
    return data


def original_index(index, release, protocol):
    """Derive v1 summary bytes from public counts and original file commitments."""
    raw = deepcopy(index)
    ensure(
        raw.pop("version") == VERSION and raw["frozen"] == protocol["frozen_at"][:10],
        "view metadata",
    )
    raw["version"] = 1
    raw["frozen"] = protocol["frozen_at"]
    raw["protocol_sha256"] = release["public"]["protocol.json"]
    for group in raw["models"]:
        group["sha256"] = release["public"][group["file"]]
    for cur, item in raw["usage"].items():
        item.update(history=historical()[cur], cap=LIMIT[cur])
    ensure(
        checksum(raw) == release["site_index"] == release["public"]["index.json"],
        "derived summary diverges from immutable v1",
    )
    return raw


def project(source):
    """source(name) returns ORIGINAL bytes. No models, credentials or dataset writes."""
    release = original()

    def load(name):
        body = source(name)
        ensure(
            sha256(body).hexdigest() == release["public"][name],
            "v1 asset mismatch: " + name,
        )
        return json.loads(body)

    proto = load("protocol.json")
    ensure(proto == read(HERE / "protocol.json"), "source protocol drift")
    files = {"protocol.json": public_protocol(proto)}
    index = load("index.json")
    ensure(
        index["version"] == 1 and index["seal"] == release["seal"], "unverified source"
    )
    index.update(
        version=VERSION,
        protocol_sha256=checksum(files["protocol.json"]),
        frozen=proto["frozen_at"][:10],
    )
    for cur, ledger in index["usage"].items():
        ensure(
            ledger.pop("history") == historical()[cur]
            and ledger.pop("cap") == LIMIT[cur],
            "opening ledger mismatch",
        )
    stats = Counter()
    for group in index["models"]:
        name = group["file"]
        model = group["id"]
        obj = load(name)
        ensure(
            model in MODELS
            and model == obj["model"]
            and group["sha256"] == release["public"][name],
            "model file differs",
        )
        obj["version"] = VERSION
        for section, field in [(obj, "pilots"), *((r, "calls") for r in obj["rows"])]:
            section[field] = [sanitize(c, model) for c in section[field]]
            stats.update(c["tariff_band"] for c in section[field])
        recomputed = summarize(model, obj["rows"], obj["pilots"])
        ensure(
            all(group[k] == v for k, v in recomputed.items()), "metrics or fees changed"
        )
        group["sha256"] = checksum(obj)
        files[name] = obj
    files["index.json"] = index
    original_index(index, release, proto)
    ensure(
        set(files) == set(release["public"]) and sum(stats.values()) == 2671,
        "incomplete view",
    )
    meta = dict(
        version=VERSION,
        batch=BATCH,
        original_manifest_sha256=V1_MANIFEST,
        original_protocol_sha256=V1_PROTOCOL,
        seal=release["seal"],
        tariff_bands=dict(stats),
        public={k: checksum(v) for k, v in files.items()},
    )
    return files, meta


def derive(dest, source):
    ensure(not dest.exists(), "use a new staging path")
    files, meta = project(lambda name: (source / name).read_bytes())
    for name, data in files.items():
        pin(dest / name, data)
        ensure(file_hash(dest / name) == meta["public"][name], "written bytes differ")
    return meta


def check_host_projection(folder=SITE):
    # The immutable archive is optional for a public checkout, mandatory for --host.
    with ZipFile(WORK / "dist/geoassert-pages-v2.1.zip") as z:
        files, meta = project(lambda name: z.read("benchmark/" + name))
    ensure(
        meta == read(MANIFEST)
        and all(
            file_hash(folder / name) == checksum(data) for name, data in files.items()
        ),
        "view differs from local source",
    )
    return sum(meta["tariff_bands"].values())
