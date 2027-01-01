from pathlib import Path
import pytest

from geoassert.isolated import DockerRunner
from geoassert.agent import run
from geoassert.llm import MOCK_CODE, MOCK_CHECKS, Proposal, ReplayProvider

IMAGE = Path(".cache/runner.id")
pytestmark = pytest.mark.skipif(
    not IMAGE.exists(), reason="requires dedicated local Docker runner"
)


def test_containment_and_exit(monkeypatch):
    monkeypatch.setenv("SECRET_CANARY", "must not be inherited")
    runner = DockerRunner(IMAGE.read_text().strip())
    result = runner.terminal("""import os,socket,subprocess,sys
from pathlib import Path
assert os.getuid()==65534 and "SECRET_CANARY" not in os.environ
assert all("KEY" not in k and "TOKEN" not in k for k in os.environ)
assert not any(Path(p).exists() for p in ["/root/.cache", "/mnt/c", "/mnt/d", "/var/run/docker.sock",
    "/site/geoassert/llm.py", "/eval", "/workspace", "/site/geoassert/agent.py", "/run/secrets"])
assert set(os.listdir("/sys/class/net"))=={"lo"}
assert "CapEff:\\t0000000000000000" in Path("/proc/self/status").read_text()
assert "NoNewPrivs:\\t1" in Path("/proc/self/status").read_text()
assert Path("/sys/fs/cgroup/pids.max").read_text().strip()=="256"
assert int(Path("/sys/fs/cgroup/memory.max").read_text())<=2*1024**3
for op in (lambda: Path("/site/write-test").write_text("x"),lambda:socket.create_connection(("192.0.2.1",80),timeout=.2),
           lambda:subprocess.run([sys.executable,"-V"])):
    try:op()
    except OSError: pass
    else:raise AssertionError("boundary unavailable")
result=cq.Workplane().box(1,2,3)
""")
    assert result == {"kind": None, "error": None}, result
    assert runner.terminal("while True: pass", timeout=4)["kind"] == "timeout"


def test_untrusted_trajectory_and_separate_measurement(tmp_path):
    runner = DockerRunner(IMAGE.read_text().strip(), export=True)
    t = run(
        "Plate",
        MOCK_CODE,
        MOCK_CHECKS,
        ReplayProvider(
            [Proposal(MOCK_CODE.replace("cutBlind(2)", "cutThruAll()"), source="model")]
        ),
        isolated_runner=runner,
        directory=tmp_path,
    )
    assert t["summary"]["verdict"] == "PASS" and (tmp_path / "selected.step").exists()
    assert t["rounds"][1]["source"] == "model"
    frozen = runner.terminal(t["rounds"][1]["code"], capture=True)
    measured = runner.inspect(frozen["brep"], [[0, 0, 0], [10, 10, 0]])
    assert measured["inside"] == [False, True]
