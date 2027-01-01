"""The optional recording CLI is tested without a token, transport or live runner."""

import json
import socket
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import record_showcase as campaign
from meter import BudgetError, GateError
from providers import metered, payload


def config(limit="1"):
    return campaign.plan(
        "test_v21", campaign.ASTRA, campaign.HOST, "sha256:" + "a" * 64, 2, limit
    )


@pytest.fixture
def plan(tmp_path, monkeypatch):
    monkeypatch.setattr(campaign, "CAMPAIGNS", tmp_path)
    monkeypatch.setattr(
        socket, "create_connection", lambda *a, **k: pytest.fail("network attempted")
    )
    data = config()
    info = campaign.preflight(data)
    assert info["provider_requests"] == 0 and len(data["cases"]) == 6
    _, ledger = campaign.approved(data["campaign"], info["approval_digest"])
    return data, ledger


def request(data, n=1, i=0):
    uid = data["request_namespace"] + "/" + data["cases"][i]["id"] + f"/R{n}"
    fields = {
        "requirements": "A through bore",
        "code": "fixture",
        "contract": [],
        "error": None,
        "discrepancies": [],
        "instruction": "Keep all checks",
    }
    return uid, payload(campaign.ASTRA, fields, phase=4, effort=data["effort"])


def test_preflight_and_authorization(plan, monkeypatch):
    data, ledger = plan
    assert campaign.preflight()["provider_requests"] == 0
    assert "outgoing" in data
    with pytest.raises(FileExistsError):
        campaign.preflight(data)
    with pytest.raises(GateError):
        campaign.approved(data["campaign"], "incorrect-plan")
    monkeypatch.delenv("GEOASSERT_RECORDING_TOKEN", raising=False)
    with pytest.raises(GateError, match="credential"):
        campaign.record(data["campaign"], campaign.digest(data))
    assert not ledger.rows()


@pytest.mark.parametrize(
    "cap", ["-1", "0", "3.333333333333", "nan", "inf", "1000000000"]
)
def test_invalid_spending_plan(cap):
    with pytest.raises(ValueError):
        config(cap)


def test_atomic_inflight_and_unknown_stop(plan):
    data, ledger = plan
    uid, body = request(data)

    def attempt(i):
        try:
            return ledger.reserve(request(data, i=i % 6)[0], 4, body)
        except GateError:
            return "stopped"

    with ThreadPoolExecutor(4) as pool:
        outcomes = list(pool.map(attempt, range(8)))
    assert outcomes.count(None) == 1
    old = ledger.rows()[0]
    assert ledger.totals()["pending"] == 1
    with pytest.raises(GateError):
        ledger.reserve(old["id"], 4, body)
    ledger.finish(old["id"], 10, reason="missing_usage")
    assert ledger.totals()["unknown"] == 1
    assert ledger.totals()["committed_nano"] == data["reservation_nano"]
    with pytest.raises(GateError):
        ledger.reserve(uid, 4, body)
    with pytest.raises(GateError):
        campaign.approved(data["campaign"], campaign.digest(data))


def test_replay_exact_response_and_enforce_new_hard_cap(plan):
    data, ledger = plan
    uid, body = request(data)
    calls = []

    def fake(body, resolve):
        calls.append(uid)
        return 200, {
            "model": campaign.ASTRA,
            "status": "completed",
            "usage": {"input_tokens": 100, "output_tokens": 6000},
            "output": [
                {
                    "type": "message",
                    "content": [
                        {
                            "type": "output_text",
                            "text": json.dumps(
                                {"code": "fixture", "rationale": "", "revised": []}
                            ),
                        }
                    ],
                }
            ],
        }

    result = metered(ledger, uid, 4, body, None, transport=fake)
    assert result == metered(ledger, uid, 4, body, None, transport=fake)
    assert calls == [uid]
    other, _ = request(data, 2)
    with pytest.raises(BudgetError):
        metered(ledger, other, 4, body, None, transport=fake)
    assert len(ledger.rows()) == 1 and calls == [uid]
    with pytest.raises(GateError):
        ledger.reserve("another/R1", 4, body)
    with pytest.raises(GateError):
        ledger.reserve(uid, 4, {**body, "max_output_tokens": 100})


def test_pinned_settings_and_ledger_identity(plan):
    data, ledger = plan
    with pytest.raises(GateError):
        campaign.RecordingLedger(
            ledger.folder, dict(data, cap_nano=data["cap_nano"] + 1)
        )
    with pytest.raises(ValueError):
        campaign.directory("../legacy")
    uid, body = request(data)
    with pytest.raises(GateError):
        ledger.reserve(uid, 4, dict(body, store=True))
    body["input"][1]["content"] = json.dumps(
        {"reference": "outside the approved fields"}
    )
    with pytest.raises(GateError):
        ledger.reserve(uid, 4, body)
    assert not ledger.rows()
