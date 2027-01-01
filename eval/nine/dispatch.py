"""Host-only scheduler entry points. Never imported by offline verification or Studio."""

from contextlib import contextmanager
from datetime import datetime
import json
import os
import sqlite3
import subprocess

from meter import GateError
from .meter import CN, LIMIT, Ledger, Halt
from .plan import (
    BATCH,
    HERE,
    WORK,
    IMAGE,
    MODELS,
    Slot,
    digest,
    ensure,
    file_hash,
    historical,
    pin,
)
from .providers import CONFIG, DEV, binding, call, payload


@contextmanager
def single(work=WORK):
    """An OS file lock. A crashed process cannot leave a stale owner."""
    work.mkdir(parents=True, exist_ok=True)
    with (work / "dispatch.lock").open("a+b") as f:
        if not f.tell():
            f.write(b"0")
            f.flush()
        f.seek(0)
        if os.name == "nt":
            import msvcrt

            try:
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                raise Halt("another dispatcher owns this batch") from None
        else:
            import fcntl

            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def prepare(resolve):
    """No model access. Pin costs, verify historic ledger and container identity."""
    from geoassert.isolated import DockerRunner
    from pathlib import Path

    old = Path(os.environ["LOCALAPPDATA"]) / "GeoAssert/verification-v2/campaign.sqlite"
    expected = historical()
    db = sqlite3.connect(old.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        ensure(
            db.execute("SELECT count(*) FROM calls").fetchone()[0] == 140,
            "reconcile earlier ledger",
        )
        for cur in LIMIT:
            actual = db.execute(
                """SELECT count(*),sum(charged),sum(estimate_nano) FROM calls
                JOIN reconciliations USING(id) WHERE currency=? AND state='settled'""",
                (cur,),
            ).fetchone()
            ensure(
                actual
                == tuple(
                    expected[cur][k]
                    for k in ("requests", "budget_charge_nano", "estimate_nano")
                ),
                "historical charges changed",
            )
    finally:
        db.close()
    runner = DockerRunner(IMAGE)
    image = (
        subprocess.check_output(
            [*runner.docker, "image", "inspect", "--format", "{{.Id}}", IMAGE],
            env=runner.env,
            timeout=30,
            stderr=subprocess.DEVNULL,
        )
        .decode()
        .strip()
    )
    ensure(image == IMAGE, "container not available")
    for m in MODELS:
        binding(m, resolve)
    ensure(
        datetime.now(CN).date().isoformat()[:10] in {"2027-01-01", "2027-01-02"},
        "review tariffs and authorization for later resumption",
    )
    fingerprint = dict(
        batch=BATCH,
        history=expected,
        limits=LIMIT,
        config=CONFIG,
        rates=file_hash(HERE / "rates.json"),
        image=image,
        requests={m: digest(payload(Slot(m, "DEV01", "C"), DEV)) for m in MODELS},
    )
    path = WORK / "ledger.sqlite"
    check = WORK / "authorized-plan.json"
    if check.exists():
        ensure(path.exists(), "missing ledger, restore before doing any work")
    else:
        ensure(not path.exists(), "unrecognized ledger")
    book = Ledger(path)
    pin(check, fingerprint)
    return book


def pilots(resolve):
    with single():
        book = prepare(resolve)
        for model in MODELS:
            slot = Slot(model, "DEV01", "C")
            try:
                call(book, slot, 1, DEV, resolve)
            except (GateError, Halt) as exc:
                print(model, "pilot blocked", str(exc), flush=True)
            rows = [r for r in book.rows() if r["uid"] == slot.uid(1)]
            if rows:
                print(
                    json.dumps(
                        {
                            k: rows[0][k]
                            for k in (
                                "model",
                                "actual",
                                "status",
                                "outcome",
                                "usage",
                                "latency",
                                "charge",
                                "estimate",
                            )
                        }
                    ),
                    flush=True,
                )
        print(json.dumps(book.balances()), flush=True)


def structure_probe(resolve):
    from .providers import DEV2

    with single():
        book = prepare(resolve)
        slot = Slot("qwen4-max", "DEV02", "C")
        first = [
            r for r in book.rows() if r["model"] == slot.model and r["task"] == "DEV01"
        ]
        ensure(
            len(first) == 1 and first[0]["outcome"] == "parse_error",
            "no format probe required",
        )
        pin(
            WORK / "format-probe.json",
            dict(uid=slot.uid(1), request=digest(payload(slot, DEV2))),
        )
        try:
            call(book, slot, 1, DEV2, resolve)
        except (GateError, Halt) as exc:
            print("format probe", str(exc))
        print(
            [
                {k: r[k] for k in ("outcome", "latency", "usage", "estimate", "actual")}
                for r in book.rows()
                if r["task"] == "DEV02"
            ]
        )
        print(book.balances())


def schema_probe(resolve):
    from .providers import DEV3

    with single():
        book = prepare(resolve)
        slot = Slot("qwen4-max", "DEV03", "C")
        prev = [
            r for r in book.rows() if r["model"] == slot.model and r["task"] == "DEV02"
        ]
        ensure(
            len(prev) == 1 and prev[0]["outcome"] == "missing_fields",
            "no schema probe required",
        )
        pin(
            WORK / "schema-probe.json",
            dict(uid=slot.uid(1), request=digest(payload(slot, DEV3))),
        )
        try:
            call(book, slot, 1, DEV3, resolve)
        except (GateError, Halt) as exc:
            print("schema probe", str(exc))
        print(
            [
                {k: r[k] for k in ("outcome", "latency", "usage", "estimate", "actual")}
                for r in book.rows()
                if r["task"] == "DEV03"
            ]
        )
        print(book.balances())
