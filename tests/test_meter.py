import sys
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))
from meter import Meter, GateError, BudgetError, SOL, FLASH, ASTRA
from providers import payload, metered

REQUEST = dict(requirements="Make a 3 mm cube.")
BODY = payload(SOL, REQUEST, phase=1)


def fake(body, resolve):
    return 200, dict(
        model=SOL,
        status="completed",
        usage=dict(
            input_tokens=1000,
            output_tokens=400,
            input_tokens_details=dict(cached_tokens=50, cache_write_tokens=150),
            output_tokens_details=dict(reasoning_tokens=300),
        ),
        output=[
            dict(
                type="message",
                content=[
                    dict(
                        type="output_text",
                        text=json.dumps(
                            dict(
                                code="result=cq.Workplane().box(3,3,3)",
                                rationale="Cube.",
                                revised=[],
                            )
                        ),
                    )
                ],
            )
        ],
    )


def test_meter_atomic_and_restart(tmp_path):
    path = tmp_path / "test.db"
    m = Meter(path)
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda i: m.reserve("same", 1, BODY), range(24)))
    assert results.count(None) == 1
    assert Meter(path).report()["USD/total"]["inflight"] == pytest.approx(0.12288)
    with pytest.raises(GateError):
        metered(m, "same", 1, BODY, None, transport=fake)
    a = metered(m, "working", 1, BODY, None, transport=fake)
    assert metered(Meter(path), "working", 1, BODY, None, transport=None) == a
    assert m.report()["USD/1"]["confirmed_estimate"] == pytest.approx(0.00598)
    assert m.report()["USD/1"]["reasoning"] == 300
    assert m.report()["CNY/total"]["remaining"] == 100


@pytest.mark.parametrize("issue", ["timeout", "http", "parse", "missing", "truncated"])
def test_faults_persist(tmp_path, issue):
    m = Meter(tmp_path / "test.db")

    def transport(body, resolve):
        if issue == "timeout":
            raise TimeoutError()
        if issue == "http":
            return 429, {}
        _, d = fake(body, resolve)
        if issue == "parse":
            d["output"][0]["content"][0]["text"] = "{"
        if issue == "missing":
            d.pop("usage")
        if issue == "truncated":
            d["status"] = "incomplete"
        return 200, d

    for i in range(2):
        with pytest.raises(GateError):
            metered(m, "failed", 1, BODY, None, transport=transport)
    assert m.report()["USD/total"]["unknown"] == (
        0.12288 if issue in {"timeout", "http", "missing"} else 0
    )
    assert len(m.rows()) == 1


def test_ceiling_and_model_rules(tmp_path):
    m = Meter(tmp_path / "test.db")
    for n in range(40):
        m.reserve(str(n), 1, BODY)
    with pytest.raises(BudgetError):
        m.reserve("over", 1, BODY)
    assert m.report()["USD/1"]["remaining"] > 0
    f = payload(FLASH, REQUEST, phase=3)
    assert f["enable_thinking"] is False and "max_tokens" in f
    m.reserve("flash", 3, f)
    assert m.report()["CNY/3"]["inflight"] == pytest.approx(0.098304)
    assert payload(ASTRA, REQUEST, phase=4)["max_output_tokens"] == 16384
    for bad in [
        dict(BODY, service_tier="fast"),
        dict(BODY, max_output_tokens=9999),
        dict(BODY, input="x" * 16400),
    ]:
        with pytest.raises(GateError):
            m.reserve("bad", 2, bad)
    with pytest.raises(GateError):
        payload(SOL, dict(REQUEST, reference="hidden"), phase=2)
    with pytest.raises(GateError):
        payload(SOL, dict(code="C:" + "/Users/unknown"), phase=2)


def test_deepseek_mock(tmp_path):
    m = Meter(tmp_path / "test.db")

    def transport(body, resolve):
        return 200, dict(
            model=FLASH,
            usage=dict(prompt_tokens=100, completion_tokens=80),
            choices=[
                dict(
                    finish_reason="stop", message=dict(content='{"code":"result=None"}')
                )
            ],
        )

    assert (
        metered(
            m, "ds", 1, payload(FLASH, REQUEST, phase=1), None, transport=transport
        ).source
        == "model"
    )
    assert m.report()["CNY/1"]["confirmed_estimate"] in {0.00084, 0.00042}
