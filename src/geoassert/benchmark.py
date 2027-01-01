"""Load checked, read-only benchmark data from a source tree or installed wheel."""

from hashlib import sha256
import json
from pathlib import Path

from .contracts import resource, require, validator


def load_file(path, expected=None):
    raw = path.read_bytes()
    if expected:
        require(sha256(raw).hexdigest() == expected, "benchmark checksum mismatch")
    return json.loads(raw)


def validate_index(index):
    validator("benchmark").validate(index)
    models = index["models"]
    tasks = index["tasks"]
    require(
        len({x["id"] for x in models}) == 9 and len({x["file"] for x in models}) == 9,
        "duplicate model or records",
    )
    ids = {t["id"] for t in tasks}
    require(
        len(ids) == 72
        and len(set(index["repeat_tasks"])) == 12
        and set(index["repeat_tasks"]) <= ids,
        "benchmark task frame",
    )
    require(
        sum(m["missing"] for m in models) == index["missing"]
        and sum(m["unresolved"] for m in models) == index["unresolved"],
        "incomplete accounting",
    )
    require(
        (index["status"] == "complete")
        == (not index["missing"] and not index["unresolved"]),
        "incorrect completion status",
    )
    sizes = dict(
        standard=24,
        complex=36,
        pressure=12,
        dependencies=12,
        topology=12,
        multiple=12,
        all=72,
    )
    for model in models:
        for group, n in sizes.items():
            g = model["groups"][group]
            for arm, v in g["arms"].items():
                require(
                    n
                    == v["planned"]
                    == v["correct"] + v["incorrect"] + v["missing"] + v["unresolved"],
                    "invalid sample count",
                )
                require(
                    v["repaired"] <= v["initial_bad"]
                    and v["regressed"] <= v["initial_good"]
                    and v["triggered"] + v["no_call"] + v["missing"] == n,
                    "wrong denominator",
                )
                require(
                    v["cost_nano"]
                    == (
                        None
                        if v["missing"] or v["bill"]["unknown"]
                        else v["bill"]["known_nano"]
                    ),
                    "unconfirmed cost",
                )
                require(arm != "A" or v["bill"]["calls"] == 0, "billed initial program")
            require(
                all(sum(t.values()) == n for t in g["pairs"].values()), "pair count"
            )
    return index


def load_index(folder=None):
    if folder is None:
        folder = resource("web/public/benchmark/v2")
        if not folder.is_dir():
            folder = resource("web/local-dist/benchmark/v2")
    return validate_index(load_file(Path(folder) / "index.json"))


def load_records(folder, index, model):
    data = load_file(folder / model["file"], model["sha256"])
    validator("benchmark-records").validate(data)
    require(
        data["batch"] == index["batch"]
        and data["model"] == model["id"]
        and data["seal"] == index["seal"],
        "records from a different batch",
    )
    expected = {(t["id"], k, 0) for t in index["tasks"] for k in "ABCDE"}
    expected.update((tid, "C", r) for tid in index["repeat_tasks"] for r in (1, 2))
    seen = {(r["task"], r["arm"], r["repeat"]) for r in data["rows"]}
    require(expected == seen and len(data["rows"]) == len(seen), "delivery matrix")
    return data
