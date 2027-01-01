"""No provider is contacted by this suite."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))
from nine import meter
from nine.meter import CN, Halt, Ledger, bound, historical, price
from nine.plan import MODELS, Slot, slots, TASKS, REPEATS, wire
from nine.providers import DEV, binding, call, payload, extract
from meter import GateError

MODEL = MODELS[2]
BASE = Slot(MODEL, "T01", "C")
BODY = payload(BASE, DEV)
STATS = dict(input=1000, cached=200, cache_write=300, output=600, reasoning=500)


def test_frame_and_keys():
    frame = list(slots())
    assert len(frame) == len(set(frame)) == 3456
    assert len(TASKS) == 72 and len(REPEATS) == 12
    assert sum(s.repeat == 0 for s in frame) == 3240
    assert all(sum(s.model == m for s in frame) == 384 for m in MODELS)
    keys = [s.uid(i) for s in frame if s.arm != "A" for i in (1, 2, 3)]
    assert len(keys) == len(set(keys)) == (9 * (72 * 4 + 24) * 3)
    with pytest.raises(ValueError):
        Slot(MODEL, "M02", "D", 1)
    with pytest.raises(ValueError):
        Slot(MODEL, "T01", "A").uid(1)
    with pytest.raises(ValueError):
        BASE.uid(4)


def test_exact_tariffs_and_usage():
    peak = datetime(2027, 1, 4, 9, tzinfo=CN).timestamp()
    holiday = datetime(2027, 1, 1, 10, tzinfo=CN).timestamp()
    assert price(MODEL, STATS, peak, peak) == (32600000, 31080000)
    for model, base, output, hit in zip(
        MODELS[3:],
        [2000, 9000, 800, 10000, 8000, 13000],
        [8000, 27000, 2700, 30000, 28000, 68000],
        [40, 900, 100, 500, 2000, 1300],
        strict=True,
    ):
        u = dict(STATS, cache_write=0)
        charge = 1000 * base + 600 * output
        estimate = charge - 200 * (base - hit)
        assert price(model, u, peak, peak) == (charge, estimate)
        assert price(model, u, holiday, holiday) == (
            charge,
            estimate // 2 if model in MODELS[3:5] else estimate,
        )
    for bad in [
        dict(input=16385),
        dict(output=8193),
        dict(reasoning=601),
        dict(input=True),
        dict(cached=701),
        dict(output=-1),
    ]:
        with pytest.raises(ValueError):
            price(MODEL, dict(STATS, **bad), peak, peak)


def test_concurrent_cap_including_unknown_and_cross_month(tmp_path, monkeypatch):
    path = tmp_path / "calls.sqlite"
    book = Ledger(path)
    prev = historical()["USD"]["budget_charge_nano"]
    monkeypatch.setitem(meter.LIMIT, "USD", prev + bound(MODEL) * 2)
    # New database pins its limit at creation.
    book = Ledger(tmp_path / "budget.sqlite")
    monkeypatch.setattr(meter.time, "time", lambda: 1798700000)

    def reserve(tid):
        try:
            s = Slot(MODEL, tid, "C")
            book.reserve(s, 1, BODY)
            return s
        except Halt:
            return None

    with ThreadPoolExecutor(max_workers=8) as pool:
        accepted = [s for s in pool.map(reserve, TASKS[:12]) if s]
    assert len(accepted) == 2
    monkeypatch.setattr(meter.time, "time", lambda: 1802500000)
    book.finish(accepted[0].uid(1), latency=30, outcome="timeout")
    resumed = Ledger(tmp_path / "budget.sqlite")
    balance = resumed.balances()["USD"]
    assert balance["available"] == 0
    assert balance["unknown"] == balance["pending"] == bound(MODEL)
    assert balance["historical"] == prev and balance["requests"] == 2
    with pytest.raises(Halt):
        resumed.reserve(accepted[1], 1, BODY)
    assert resumed.reserve(accepted[0], 1, BODY)["status"] == "unknown"
    with pytest.raises(Halt):
        resumed.reserve(Slot(MODEL, "G12", "C"), 1, BODY)
    assert resumed.balances()["CNY"]["available"] == 180 * 10**9 - 75923000


def test_no_request_288_cutoff_or_double_charge(tmp_path):
    book = Ledger(tmp_path / "book.sqlite")
    for idx, (s, n) in enumerate(
        (s, n)
        for s in slots()
        if s.model == MODEL and s.arm in "CDE"
        for n in (1, 2, 3)
    ):
        assert book.reserve(s, n, payload(s, DEV)) is None
        book.finish(s.uid(n), latency=100, outcome="parse_error", usage=STATS)
        if idx == 288:
            break
    a = book.balances()["USD"]
    assert a["requests"] == 289 and a["charge"] == 289 * 32600000
    assert a["available"] == 100 * 10**9 - 295355000 - a["charge"]


def test_digest_mismatch_and_no_replay(tmp_path):
    path = tmp_path / "book.sqlite"
    book = Ledger(path)
    exchange = []

    def stub(body, resolve):
        exchange.append(body)
        return (
            200,
            dict(
                model=MODEL,
                status="completed",
                service_tier="default",
                usage=dict(input_tokens=200, output_tokens=50, total_tokens=250),
                output=[
                    dict(
                        type="message",
                        content=[
                            dict(
                                type="output_text",
                                text=wire(
                                    dict(
                                        code="result = 0",
                                        rationale="A test.",
                                        revised=[],
                                    )
                                ).decode(),
                            )
                        ],
                    )
                ],
            ),
        )

    assert call(book, BASE, 1, DEV, None, stub).source == "model"
    assert call(Ledger(path), BASE, 1, DEV, None, stub).code == "result = 0"
    with pytest.raises(Halt, match="digest"):
        call(book, BASE, 1, dict(DEV, code="different"), None, stub)
    assert len(exchange) == 1
    with pytest.raises(ValueError):
        book.reserve(BASE, 2, dict(BODY, store=True))


def test_rejection_never_becomes_free_and_no_fallback(tmp_path):
    book = Ledger(tmp_path / "book.sqlite")
    hits = []

    def rejected(body, resolve):
        hits.append(1)
        return 302, {}

    for _ in range(2):
        with pytest.raises(GateError, match="http_302"):
            call(book, BASE, 1, DEV, None, rejected)
    assert len(hits) == 1 and book.balances()["USD"]["unknown"] == bound(MODEL)
    assert extract(MODEL, False, 200, {"model": MODEL})["outcome"] == "missing_usage"
    for m in MODELS:
        with pytest.raises(Halt):
            binding(m, lambda _: ("https://invalid.example", "test"))
        s = Slot(m, "DEV01", "C")
        b = payload(s, DEV)
        if m in MODELS[:3]:
            assert (
                b["store"] is False
                and b["service_tier"] == "default"
                and b["max_output_tokens"] == 8192
            )
        else:
            assert b["max_completion_tokens"] == 8182 and b["stream"] is False
    with pytest.raises(ValueError):
        payload(BASE, dict(DEV, expected_answer=True))
    with pytest.raises(ValueError):
        payload(Slot(MODEL, "T01", "B"), DEV)
    with pytest.raises(GateError):
        payload(BASE, dict(DEV, code="https://invalid.example"))
