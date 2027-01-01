"""Exercise the installed CLI and every bundled Studio asset without provider access.

Run with the target Python in isolated mode. The checkout supplies the reference
bytes. A wheel or sdist must load from site-packages outside that checkout.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
import http.client
import importlib.metadata
import json
from pathlib import Path
import socket
import subprocess
import sys
from threading import Thread
import time
from urllib.parse import quote

import uvicorn
import geoassert
from geoassert.contracts import resource, validator
from geoassert.server import create_app

ROOT = Path(__file__).resolve().parents[1]


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def cli(*args):
    return json.loads(
        subprocess.check_output([sys.executable, "-I", "-m", "geoassert.cli", *args])
    )


def check(kind):
    need(sys.flags.isolated, "run python -I tools/check_install.py")
    path = Path(geoassert.__file__).resolve()
    need(path.is_relative_to(ROOT) == (kind == "editable"), "unexpected project import")
    if kind != "editable":
        need(
            path.is_relative_to(Path(sys.prefix).resolve())
            and not Path.cwd().is_relative_to(ROOT),
            "use a fresh environment outside the repository",
        )
    need(
        importlib.metadata.version("geoassert") == geoassert.__version__ == "0.3.0",
        "version mismatch",
    )
    base = ROOT / "web/local-dist"
    site = resource("web/local-dist")
    need(
        (site / "benchmark.html").is_file() and (site / "index.html").is_file(),
        "missing Studio or benchmark",
    )
    need(
        site.resolve().is_relative_to(ROOT) == (kind == "editable"),
        "wrong resource location",
    )
    for schema in (
        "trace",
        "manifest",
        "event",
        "evaluation",
        "presentation",
        "benchmark",
        "benchmark-records",
    ):
        validator(schema)
    from geoassert.benchmark import load_index, load_records

    summary = load_index()
    need(cli("eval", "--batch", "paired-nine-1") == summary, "benchmark CLI mismatch")
    for m in summary["models"]:
        load_records(site / "benchmark/v2", summary, m)
    for key in ("sol", "flash"):
        need(cli("eval", "--model", key)["status"] == "EVAL_COMPLETE", "historical CLI")
    expected = {
        p.relative_to(base).as_posix(): sha256(p.read_bytes()).digest()
        for p in base.rglob("*")
        if p.is_file()
    }
    need(
        {f.relative_to(site).as_posix() for f in site.rglob("*") if f.is_file()}
        == set(expected),
        "extra files",
    )
    host = "127.0.0.1"
    with socket.socket() as sock:
        sock.bind((host, 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(
            uvicorn.Config(
                create_app(port),
                host=host,
                port=port,
                log_level="error",
                access_log=False,
            )
        )
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(300):
                if server.started or not thread.is_alive():
                    break
                time.sleep(0.05)
            need(server.started, "server failed to start")
            conn = http.client.HTTPConnection(host, port, timeout=10)
            for key, digest in expected.items():
                conn.request("GET", "/" + quote(key))
                response = conn.getresponse()
                need(
                    response.status == 200
                    and sha256(response.read()).digest() == digest,
                    "served file differs: " + key,
                )
            conn.request("GET", "/")
            need(
                sha256(conn.getresponse().read()).digest() == expected["index.html"],
                "root mismatch",
            )
            conn.request("GET", "/api/health")
            need(
                json.loads(conn.getresponse().read())["providers"] == [],
                "unexpected active provider",
            )
            conn.close()
        finally:
            server.should_exit = True
            thread.join(20)
        need(not thread.is_alive(), "server shutdown timeout")
    return dict(
        kind=kind,
        version=geoassert.__version__,
        assets=len(expected),
        models=len(summary["models"]),
        schemas=7,
        collections=3,
        root=True,
        benchmark=True,
        default_providers=0,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--kind", choices=["editable", "wheel", "sdist"], required=True)
    print(json.dumps(check(p.parse_args().kind)))
