"""Host-only adapters. A provider result grants no permission to run Python."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from urllib.parse import urlparse


@dataclass(frozen=True)
class Proposal:
    code: str
    rationale: str = ""
    revised: list[dict] | None = None
    source: str = "scripted"
    usage: dict = field(
        default_factory=lambda: dict(
            input_tokens=None, output_tokens=None, latency_ms=None
        )
    )


class ReplayProvider:
    """Pass only reviewed local fixtures. Never treat an uploaded trace as trusted."""

    def __init__(self, proposals):
        self.iterator = iter(proposals)
        self.requests = []

    def propose(self, request):
        self.requests.append(request)
        return next(self.iterator)


class MockProvider(ReplayProvider):
    def __init__(self):
        super().__init__(
            [
                Proposal(
                    MOCK_CODE.replace("cutBlind(2)", "cutThruAll()"),
                    "Cut through the plate from the top workplane.",
                    source="mock",
                )
            ]
        )


MOCK_CODE = """import cadquery as cq
result = cq.Workplane("XY").box(48, 32, 8)
result = result.faces(">Z").workplane().circle(5).cutBlind(2)
"""
MOCK_CHECKS = """@assert step=2 delta_volume=decrease
@assert final clear=(0,0,-4,0,0,8,4.95)
@assert final through_holes=1
@assert final bbox=(48,32,8) tol=0.01"""


@dataclass
class CompatibleProvider:
    """One explicit JSON completion, no retries, redirects or ambient credentials."""

    endpoint: str
    model: str
    token: str = field(default="", repr=False)
    limit: int = 2048
    temperature: float = 0.0
    ollama: bool = False

    def propose(self, request):
        import httpx

        url = urlparse(self.endpoint)
        if url.scheme != "https" and not (
            url.scheme == "http" and url.hostname in {"localhost", "127.0.0.1", "::1"}
        ):
            raise ValueError("provider must use HTTPS or loopback")
        if url.username or url.password or url.query or url.fragment:
            raise ValueError("supply credentials separately")
        headers = {"Authorization": "Bearer " + self.token} if self.token else {}
        messages = [
            dict(
                role="system",
                content='Return JSON with "code", "rationale" and optionally "revised" (array of id and assertion).',
            ),
            dict(role="user", content=json.dumps(request, ensure_ascii=False)),
        ]
        opts = (
            dict(
                format="json",
                options=dict(num_predict=self.limit, temperature=self.temperature),
            )
            if self.ollama
            else (
                dict(
                    max_tokens=self.limit,
                    temperature=self.temperature,
                    response_format={"type": "json_object"},
                )
            )
        )
        start = time.monotonic()
        with httpx.Client(
            trust_env=False, follow_redirects=False, timeout=90.0
        ) as client:
            res = client.post(
                self.endpoint,
                json=dict(model=self.model, stream=False, messages=messages, **opts),
                headers=headers,
            )
            res.raise_for_status()
            data = res.json()
        usage = data.get("usage", {})
        content = data["message" if self.ollama else "choices"]
        reply = json.loads(
            content["content"] if self.ollama else content[0]["message"]["content"]
        )
        if not isinstance(reply["code"], str) or len(reply["code"].encode()) > 64000:
            raise ValueError("invalid program length")
        return Proposal(
            reply["code"],
            reply.get("rationale", ""),
            reply.get("revised"),
            "model",
            dict(
                input_tokens=usage.get("prompt_tokens", data.get("prompt_eval_count")),
                output_tokens=usage.get("completion_tokens", data.get("eval_count")),
                latency_ms=round((time.monotonic() - start) * 1000, 2),
            ),
        )


class OllamaProvider(CompatibleProvider):
    def __init__(self, endpoint, model, **kwargs):
        super().__init__(endpoint, model, ollama=True, **kwargs)
