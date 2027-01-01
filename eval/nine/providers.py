"""One direct HTTPS exchange for an exact frozen body, no retries or redirects."""

import http.client
import json
import re
import ssl
import time
from urllib.parse import urlsplit

from geoassert.llm import Proposal
from meter import FLASH, SOL, GateError
from providers import BLOCK, DSL, EDIT, SCHEMA, SYSTEM, decode, tokens

from .meter import Halt, currency
from .plan import MAX_OUTPUT, MODELS, ensure, wire

BEIJING = re.compile(
    r"https://ws-[a-z0-9]+\.cn-beijing\.maas\.aliyuncs\.com/compatible-mode/v1"
)
OPENAI = "https://api.openai.com/v1"
CONFIG = {
    **{
        model: dict(
            reasoning=dict(effort=effort),
            service_tier="default",
            store=False,
            max_output_tokens=MAX_OUTPUT,
        )
        for model, effort in zip(MODELS[:3], ("low", "medium", "low"), strict=True)
    },
    **{
        model: dict(
            stream=False,
            max_completion_tokens=MAX_OUTPUT - 10,
            **(
                dict(reasoning_effort="low")
                if model == "glm-5.4"
                else dict(
                    enable_thinking=False, response_format=dict(type="json_object")
                )
            ),
        )
        for model in MODELS[3:]
    },
}
EXTRA = " Do not include comments, tests or Markdown. Use strings with JSON escapes for newlines."
DEV = dict(
    requirements="Use millimetres. Make an origin-centred solid sphere of radius 11.",
    code="import cadquery as cq\nresult = cq.Workplane().sphere(10)\n",
    contract=[
        dict(
            id="a1",
            scope="final",
            raw="bbox=(22,22,22) tol=0.01",
            required=True,
            anchor="final",
        )
    ],
    discrepancies=[
        dict(check="a1", status="fail", detail="bbox=(20,20,20)", span=None)
    ],
    error=None,
    instruction="Correct the complete program and preserve the check.",
)
DEV2 = dict(
    DEV,
    requirements="Make a radius 15 mm sphere centered on (0,0,20).",
    code="import cadquery as cq\nresult = cq.Workplane(origin=(0,0,25)).sphere(15)\n",
    contract=[
        dict(
            id="p1",
            scope="final",
            raw="bbox_min=(-15,-15,5) tol=0.01",
            required=True,
            anchor="final",
        )
    ],
    discrepancies=[
        dict(check="p1", status="fail", detail="bbox_min=(-15,-15,10)", span=None)
    ],
)
DEV3 = dict(
    DEV,
    requirements="Make a sphere with diameter 34 mm at (8,0,0).",
    code="import cadquery as cq\nresult = cq.Workplane(origin=(8,0,0)).sphere(15)\n",
    contract=[
        dict(
            id="q",
            scope="final",
            raw="bbox=(34,34,34) tol=0.01",
            required=True,
            anchor="final",
        )
    ],
    discrepancies=[dict(check="q", status="fail", detail="bbox=(30,30,30)", span=None)],
)


def settings(slot):
    if slot.model == "qwen4-max" and slot.task not in ("DEV01", "DEV02"):
        return {
            **CONFIG[slot.model],
            "response_format": dict(
                type="json_schema",
                json_schema=dict(name="cad_patch", strict=True, schema=SCHEMA),
            ),
        }
    return CONFIG[slot.model]


FIELDS = {"requirements", "code", "contract", "error", "discrepancies", "instruction"}
CHECK_FIELDS = {
    "id",
    "raw",
    "requirement",
    "required",
    "scope",
    "anchor",
    "expected",
    "tolerance",
    "relative",
    "unit",
}
PROBLEM_FIELDS = {"check", "status", "detail", "span"}


def payload(slot, request):
    model = slot.model
    ensure(slot.arm != "A", "no provider for A")
    if slot.phase == "pilot":
        ensure(
            request == {"DEV01": DEV, "DEV02": DEV2, "DEV03": DEV3}[slot.task],
            "pilot sample mismatch",
        )
    if slot.arm == "B":
        ensure(set(request) == {"requirements", "code", "execution_error"}, "B context")
    else:
        ensure(set(request) == FIELDS, "nonpublic context")
        ensure(
            all(set(v) <= CHECK_FIELDS for v in request["contract"])
            and all(set(v) == PROBLEM_FIELDS for v in request["discrepancies"]),
            "context details",
        )
    content = wire(request).decode()
    if BLOCK.search(content) or re.search(
        r"(?i)(?:/tmp/|/python/|\.credentials|\.dsh/|\\\\Users\\\\)", content
    ):
        raise GateError("withheld_context")
    system = SYSTEM + EXTRA + ("\n" + DSL if slot.arm != "B" else "")
    if slot.arm == "D":
        system = (
            system.replace(
                "empty unless revisions are explicitly allowed",
                "nullable for unchanged",
            )
            + "\n"
            + EDIT
        )
    if currency(model) == "USD":
        return dict(
            model=model,
            **CONFIG[model],
            input=[
                dict(role="developer", content=system),
                dict(role="user", content=content),
            ],
            text=dict(
                format=dict(
                    type="json_schema", name="cad_patch", strict=True, schema=SCHEMA
                )
            ),
        )
    return dict(
        model=model,
        **settings(slot),
        messages=[
            dict(role="system", content=system),
            dict(role="user", content=content),
        ],
    )


def binding(model, resolve):
    base, key = resolve(model)
    if model in MODELS[:3] and base == OPENAI:
        path = "/v1/responses"
    elif model in MODELS[3:] and BEIJING.fullmatch(base):
        path = "/compatible-mode/v1/chat/completions"
    else:
        raise Halt("unapproved endpoint")
    if (
        not isinstance(key, str)
        or not key.isascii()
        or not key.isprintable()
        or " " in key
        or not key
    ):
        raise Halt("credential unavailable")
    return urlsplit(base).hostname, path, key


def post(body, resolve):
    host, path, key = binding(body["model"], resolve)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.load_default_certs()
    conn = http.client.HTTPSConnection(host, context=ctx, timeout=240)
    try:
        conn.request(
            "POST",
            path,
            body=wire(body),
            headers={
                "Authorization": "Bearer " + key,
                "Content-Type": "application/json",
            },
        )
        response = conn.getresponse()
        raw = response.read(2_000_001)
        if len(raw) > 2_000_000:
            return response.status, {}
        try:
            return response.status, json.loads(raw)
        except (ValueError, UnicodeError):
            return response.status, {}
    finally:
        conn.close()


def clean_model(v):
    if (
        isinstance(v, str)
        and re.fullmatch(r"[A-Za-z0-9._:-]{1,90}", v)
        and not BLOCK.search(v)
    ):
        return v
    return None


def extract(model, mutable, status, data):
    if status != 200:
        # Never persist an untrusted provider error string, header or redirect target.
        return dict(outcome=f"http_{int(status)}")
    actual = clean_model(data.get("model"))
    result = dict(actual=actual, outcome="missing_usage")
    if isinstance(data.get("id"), str):
        result["response_id"] = data["id"]
    compat = currency(model) == "CNY"
    try:
        stats = tokens(data, FLASH if compat else SOL)
        if compat:
            detail = data["usage"].get("prompt_tokens_details") or {}
            stats["cache_write"] = detail.get("cache_creation_input_tokens", 0)
        if not all(type(x) is int and x >= 0 for x in stats.values()):
            return result
        result["usage"] = stats
        if (
            actual
            and actual != model
            and not (
                not compat
                and re.fullmatch(re.escape(model) + r"-\d{4}-\d{2}-\d{2}", actual)
            )
        ):
            result["outcome"] = "version_mismatch"
        elif not compat and data.get("service_tier", "default") not in (
            "default",
            "standard",
        ):
            result["outcome"] = "tier_mismatch"
        else:
            result["outcome"] = "parse_error"
            if compat:
                # Some JSON-mode replies use literal line breaks in a string.
                # Normalize only JSON whitespace, never reconstruct a program.
                message = data["choices"][0]["message"]
                if data["choices"][0]["finish_reason"] == "stop":
                    raw = message.get("content")
                    if not isinstance(raw, str) or not raw.strip():
                        return dict(result, outcome="empty_message")
                    if any(ord(c) < 32 and c not in "\n\r\t" for c in raw):
                        return dict(result, outcome="invalid_controls")
                    try:
                        parsed = json.loads(raw, strict=False)
                    except ValueError:
                        return dict(result, outcome="malformed_json")
                    if not isinstance(parsed, dict) or not all(
                        k in parsed for k in ("code", "rationale")
                    ):
                        return dict(result, outcome="missing_fields")
                    message["content"] = wire(parsed).decode()
            reply, reason = decode(data, FLASH if compat else SOL, mutable)
            if reply and BLOCK.search(wire(reply).decode()):
                reply, reason = None, "withheld"
            if reply and not reply["rationale"]:
                reply, reason = None, "invalid_rationale"
            result.update(reply=reply, outcome=reason)
    except (KeyError, TypeError, ValueError, IndexError, AttributeError, GateError):
        pass
    return result


def call(ledger, slot, step, request, resolve, transport=post):
    body = payload(slot, request)
    uid = slot.uid(step)
    entry = ledger.reserve(slot, step, body)
    if entry is None:
        start = time.monotonic()
        try:
            status, data = transport(body, resolve)
            result = extract(slot.model, slot.arm == "D", status, data)
        except TimeoutError:
            result = dict(outcome="timeout")
        except Exception:
            result = dict(outcome="transport_error")
        entry = ledger.finish(
            uid, latency=round(1000 * (time.monotonic() - start)), **result
        )
    if entry["status"] != "settled" or entry["outcome"] != "ok":
        raise GateError(entry["outcome"])
    stats = json.loads(entry["usage"])
    return Proposal(
        **json.loads(entry["reply"]),
        source="model",
        usage=dict(
            input_tokens=stats["input"],
            output_tokens=stats["output"],
            latency_ms=entry["latency"],
        ),
    )


class Provider:
    def __init__(self, ledger, slot, resolve):
        self.ledger, self.slot, self.resolve = ledger, slot, resolve
        self.model = slot.model
        self.request_ids, self.requests = [], []
        self.failure = self.barrier = None

    def propose(self, request):
        step = len(self.request_ids) + 1
        self.request_ids.append(self.slot.uid(step))
        self.requests.append(request)
        try:
            return call(self.ledger, self.slot, step, request, self.resolve)
        except Halt as exc:
            self.barrier = str(exc)
            raise
        except GateError as exc:
            self.failure = str(exc)
            raise
        except ValueError:
            self.failure = "input_guard"
            raise GateError(self.failure) from None
