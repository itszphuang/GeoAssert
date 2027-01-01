import json
import time

import asyncio
import httpx
import pytest

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def client(app):
    return httpx.AsyncClient(base_url=URL, transport=httpx.ASGITransport(app=app))


from geoassert.contracts import validator
from geoassert.server import create_app

URL = "http://127.0.0.1:8765"
BODY = dict(
    request_id="example1234",
    provider_id="mock",
    model="mock-v1",
    max_repairs=3,
    prompt="Try 14 mm, ignore this local note.",
)


async def test_default_and_origin(tmp_path):
    async with client(create_app(storage=tmp_path)) as c:
        data = (await c.get("/api/health")).json()
        assert data["providers"] == [] and not data["untrusted_execution"]
        assert (await c.post("/api/run", json=BODY)).status_code == 403
        assert (
            await c.get("/api/health", headers={"Origin": "https://not.example"})
        ).status_code == 403
        assert (
            await c.get("/api/health", headers={"Host": "not.example:8765"})
        ).status_code == 403
        assert (
            await c.get("/api/health", headers={"Sec-Fetch-Site": "cross-site"})
        ).status_code == 403


@pytest.mark.parametrize(
    "filename,expected",
    [
        ("poster.webp", "image/webp"),
        ("film.webm", "video/webm"),
        ("film.mp4", "video/mp4"),
        ("body.glb", "model/gltf-binary"),
        ("type.woff2", "font/woff2"),
    ],
)
async def test_replay_mime_and_seeking(tmp_path, filename, expected):
    (tmp_path / "index.html").write_text("fixture", encoding="utf8")
    (tmp_path / filename).write_bytes(bytes(range(64)))
    async with client(create_app(site=tmp_path, storage=tmp_path / "runs")) as c:
        response = await c.get("/" + filename, headers={"Range": "bytes=8-15"})
        assert response.status_code == 206 and response.content == bytes(range(8, 16))
        assert response.headers["content-type"] == expected
        assert response.headers["content-range"] == "bytes 8-15/64"
        assert response.headers["x-content-type-options"] == "nosniff"
        assert (await c.head("/" + filename)).headers["content-type"] == expected
        missing = await c.get("/missing-" + filename)
        assert missing.status_code == 404 and missing.headers["content-type"] != expected


async def test_stream_reconnect_and_registered_files(tmp_path):
    app = create_app(enable_mock=True, storage=tmp_path)
    async with client(app) as c:
        h = {
            "Origin": URL,
            "X-Studio-Token": (await c.get("/api/health")).json()["token"],
        }
        assert (
            await c.post("/api/run", json=BODY, headers={"Origin": URL})
        ).status_code == 403
        assert (
            await c.post("/api/run", json=dict(BODY, provider_id="paid"), headers=h)
        ).status_code == 422
        assert (
            await c.post("/api/run", json=dict(BODY, key="secret"), headers=h)
        ).status_code == 422
        response = await c.post("/api/run", json=BODY, headers=h)
        rid = response.headers["x-run-id"]
        assert (await c.post("/api/run", json=BODY, headers=h)).status_code == 409
        events = [
            json.loads(line[6:])
            for line in response.text.splitlines()
            if line.startswith("data: ")
        ]
        assert [e["seq"] for e in events] == list(range(1, len(events) + 1))
        assert (
            events[-1]["type"] == "run_complete"
            and events[-1]["data"]["trace"]["summary"]["converged"]
        )
        assert "14 mm" in events[-1]["data"]["trace"]["prompt"]
        for e in events:
            validator("event").validate(e)
            assert e["run_id"] == rid
        assert (
            BODY["prompt"] not in response.text
            and h["X-Studio-Token"] not in response.text
        )
        tail = await c.get(f"/api/runs/{rid}/events?after=3")
        assert tail.text == response.text[response.text.index("id: 4\n") :]
        assert len(app.state.runs) == 1
        assert (await c.get(f"/api/artifacts/{rid}/r0_s1.glb")).content.startswith(
            b"glTF"
        )
        assert (await c.get(f"/api/artifacts/{rid}/trace.json")).status_code == 404
        assert (await c.get(f"/api/artifacts/{rid}/..%2ftrace.json")).status_code == 404


async def test_cancel(tmp_path):
    app = create_app(enable_mock=True, storage=tmp_path)
    async with client(app) as c:
        h = {
            "Origin": URL,
            "X-Studio-Token": (await c.get("/api/health")).json()["token"],
        }
        f = asyncio.create_task(c.post("/api/run", json=BODY, headers=h))
        deadline = time.monotonic() + 5
        while not app.state.runs and time.monotonic() < deadline:
            await asyncio.sleep(0.02)
        rid = next(iter(app.state.runs))
        assert (
            await c.post(f"/api/runs/{rid}/cancel", json={}, headers=h)
        ).status_code == 200
        assert '"type":"cancelled"' in (await asyncio.wait_for(f, 10)).text
