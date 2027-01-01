"""Loopback Studio. The HTTP service contains no paid provider or credential resolver."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
import secrets
import tempfile
from threading import Event, Lock, Thread
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from . import __version__
from .agent import run
from .llm import MOCK_CHECKS, MOCK_CODE, Proposal, ReplayProvider
from .contracts import validator, resource
from .exporter import write_json

# FileResponse inherits the OS registry. Some Windows hosts have no WebP entry.
REPLAY_TYPES = {
    ".webp": "image/webp",
    ".webm": "video/webm",
    ".mp4": "video/mp4",
    ".glb": "model/gltf-binary",
    ".woff2": "font/woff2",
}


class RequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    request_id: str = Field(pattern=r"^[A-Za-z0-9_-]{8,72}$")
    prompt: str = Field(min_length=1, max_length=2000)
    provider_id: Literal["mock"]
    model: Literal["mock-v1"]
    max_repairs: int = Field(ge=0, le=3)


@dataclass
class SessionRun:
    id: str
    path: Path
    cancel: Event = field(default_factory=Event)
    done: Event = field(default_factory=Event)
    events: list = field(default_factory=list)
    files: set = field(default_factory=set)
    lock: Lock = field(default_factory=Lock)

    def append(self, event):
        validator("event").validate(event)

        def collect(obj):
            if isinstance(obj, dict):
                for key, value in obj.items():
                    if (
                        key.endswith("_url")
                        and Path(value).name == value
                        and (self.path / value).is_file()
                    ):
                        self.files.add(value)
                    else:
                        collect(value)
            elif isinstance(obj, list):
                for value in obj:
                    collect(value)

        with self.lock:
            if event["run_id"] != self.id or event["seq"] != len(self.events) + 1:
                raise ValueError("unexpected stream sequence")
            collect(event["data"])
            self.events.append(json.dumps(event, separators=(",", ":")))

    def start(self, n, diameter):
        try:
            # Only bounded integers are interpolated into this reviewed template.
            radius = diameter / 2
            code = MOCK_CODE.replace("circle(5)", f"circle({radius:g})")
            checks = MOCK_CHECKS.replace("4.95", f"{radius - 0.05:g}")
            patch = Proposal(
                code.replace("cutBlind(2)", "cutThruAll()"),
                "Cut through the plate from the top workplane.",
                source="mock",
            )
            run(
                f"Drill a {diameter} mm through bore in a 48 × 32 × 8 mm plate.",
                code,
                checks,
                ReplayProvider([patch]),
                run_id=self.id,
                directory=self.path,
                mode="live",
                trusted=True,
                initial_source="mock",
                defect_origin="seeded",
                max_repairs=n,
                cancel=self.cancel,
                on_event=self.append,
            )
        except Exception:
            event = dict(
                schema_version="2.0",
                run_id=self.id,
                seq=len(self.events) + 1,
                type="error",
                data={"reason": "Local verification failed."},
            )
            write_json(self.path / "events" / f"{event['seq']:04}.json", event)
            self.append(event)
        finally:
            self.done.set()

    async def stream(self, after):
        while True:
            with self.lock:
                ready = self.events[after:]
                ended = self.done.is_set()
            for data in ready:
                after += 1
                yield f"id: {after}\ndata: {data}\n\n"
            if ended:
                break
            await asyncio.sleep(0.08)


def create_app(port=8765, *, enable_mock=False, site=None, storage=None):
    host = f"127.0.0.1:{port}"
    token = secrets.token_urlsafe(32)
    storage = (
        Path(storage)
        if storage
        else Path(tempfile.mkdtemp(prefix="geoassert-session-"))
    )
    runs, requests = {}, {}

    @asynccontextmanager
    async def lifetime(app):
        yield
        for job in runs.values():
            if not job.done.is_set():
                job.cancel.set()
        for job in runs.values():
            job.done.wait(5)

    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None, lifespan=lifetime)
    app.state.runs = runs

    @app.middleware("http")
    async def guard(req: Request, call_next):
        origin = req.headers.get("origin")
        action = req.method not in ("GET", "HEAD")
        if (
            req.headers.get("host") != host
            or req.headers.get("sec-fetch-site") == "cross-site"
            or origin
            and origin != "http://" + host
            or action
            and (
                origin != "http://" + host
                or not secrets.compare_digest(
                    req.headers.get("x-studio-token", "").encode(), token.encode()
                )
            )
        ):
            return JSONResponse({"detail": "Access denied"}, 403)
        response = await call_next(req)
        media_type = REPLAY_TYPES.get(Path(req.url.path).suffix.lower())
        if media_type and response.status_code in (200, 206):
            # Preserve the boundary in multi-range responses.
            if not response.headers.get("Content-Type", "").startswith("multipart/"):
                response.headers["Content-Type"] = media_type
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data: blob:; "
            "style-src 'self' 'unsafe-inline'; connect-src 'self' blob: data:; frame-ancestors 'none'; base-uri 'none'"
        )
        if req.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/health")
    async def health():
        import cadquery, OCP

        return dict(
            engine=__version__,
            cadquery=cadquery.__version__,
            occt=OCP.__version__,
            providers=["mock"] if enable_mock else [],
            untrusted_execution=False,
            token=token if enable_mock else "",
            reason=(
                "Only the built-in, trusted plate can run. No paid API access."
                if enable_mock
                else "Replay only. Start Studio with --enable-mock to run the reviewed plate example."
            ),
        )

    def lookup(rid):
        if rid not in runs:
            raise HTTPException(404)
        return runs[rid]

    @app.post("/api/run")
    async def submit(req: Request):
        if not enable_mock:
            raise HTTPException(403, "Replay only.")
        buf = bytearray()
        async for chunk in req.stream():
            buf.extend(chunk)
            if len(buf) > 12000:
                raise HTTPException(413)
        try:
            body = RequestBody.model_validate_json(buf)
        except (ValueError, ValidationError):
            raise HTTPException(422, "Invalid local request.") from None
        if body.request_id in requests:
            raise HTTPException(
                409, "Request already started. Resume the existing event stream."
            )
        if len(runs) >= 32 or any(not r.done.is_set() for r in runs.values()):
            raise HTTPException(429, "Local run limit reached.")
        match = re.search(r"(?<![.\d-])([0-9]{1,4})\s*mm\b", body.prompt, re.IGNORECASE)
        diameter = int(match[1]) if match else 10
        if not 4 <= diameter <= 20:
            raise HTTPException(422, "Choose a diameter from 4 to 20 mm.")
        rid = uuid4().hex
        job = SessionRun(rid, storage / rid)
        requests[body.request_id] = rid
        runs[rid] = job
        Thread(target=job.start, args=(body.max_repairs, diameter), daemon=True).start()
        return StreamingResponse(
            job.stream(0), media_type="text/event-stream", headers={"X-Run-Id": rid}
        )

    @app.get("/api/runs/{rid}/events")
    async def resume(rid: str, after: int = 0):
        if after < 0:
            raise HTTPException(400)
        return StreamingResponse(
            lookup(rid).stream(after), media_type="text/event-stream"
        )

    @app.post("/api/runs/{rid}/cancel")
    async def cancel(rid: str):
        job = lookup(rid)
        if not job.done.is_set():
            job.cancel.set()
        return dict(run_id=rid, finished=job.done.is_set())

    @app.get("/api/artifacts/{rid}/{filename}")
    async def artifact(rid: str, filename: str):
        job = lookup(rid)
        file = job.path / filename
        if (
            filename not in job.files
            or not re.fullmatch(r"[\w-]+\.(glb|json|step)", filename)
            or (
                file.is_symlink()
                or file.resolve().parent != job.path.resolve()
                or not file.is_file()
            )
        ):
            raise HTTPException(404)
        return FileResponse(file)

    ui = Path(site) if site is not None else resource("web/local-dist")
    if ui.is_dir() and (ui / "index.html").is_file():
        app.mount("/", StaticFiles(directory=ui, html=True))
    else:

        @app.get("/")
        async def unavailable():
            raise HTTPException(
                503,
                "Studio assets missing. Install the built distribution or run npm run local in web/.",
            )

    return app
