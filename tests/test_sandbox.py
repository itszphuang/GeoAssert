import threading
import time
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from geoassert import check

BOX = "result=cq.Workplane().box(3,4,5)\n"
CHECK = "@assert final is_valid=true"


@pytest.mark.parametrize("assignment_fails", [False, True])
def test_windows_job_releases_process_handle(assignment_fails):
    from geoassert.sandbox import _windows_job

    api, jobs = Mock(), Mock()
    jobs.QueryInformationJobObject.return_value = {"BasicLimitInformation": {}}
    jobs.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 1
    jobs.JOB_OBJECT_LIMIT_ACTIVE_PROCESS = 2
    jobs.JOB_OBJECT_LIMIT_JOB_MEMORY = 4
    constants = SimpleNamespace(PROCESS_SET_QUOTA=1, PROCESS_TERMINATE=2)
    proc = SimpleNamespace(pid=123)
    with patch.dict("sys.modules", win32api=api, win32job=jobs, win32con=constants):
        if assignment_fails:
            jobs.AssignProcessToJobObject.side_effect = OSError("not assigned")
            with pytest.raises(OSError, match="not assigned"):
                _windows_job(proc)
        else:
            assert _windows_job(proc) is jobs.CreateJobObject.return_value
    api.CloseHandle.assert_called_once_with(api.OpenProcess.return_value)


def test_timeout():
    start = time.monotonic()
    r = check("while True: pass", CHECK, timeout=5)
    assert r.verdict == "EXEC_ERROR" and r.terminal.failure_kind == "timeout"
    assert time.monotonic() - start < 12


def test_bounded_native_output_and_no_secrets(monkeypatch):
    monkeypatch.setenv("GEOASSERT_FAKE_SECRET", "test")
    code = (
        """import os
assert "GEOASSERT_FAKE_SECRET" not in os.environ
for i in range(100):
    os.write(1,b"A"*100000)
    os.write(2,b"B"*100000)
print('{"ready":true}')
"""
        + BOX
    )
    r = check(code, CHECK)
    assert r.ok, r.render()


def test_abnormal_exit_retains_evidence():
    r = check(BOX + "import os\nos._exit(9)\nresult=result.edges().fillet(1)", CHECK)
    assert r.snapshots[0].props.volume > 0
    assert r.terminal.failure_kind == "native_crash" and r.verdict == "EXEC_ERROR"


def test_exception_vs_crash():
    r = check(BOX + "result=result.edges().fillet(100)", CHECK)
    assert r.terminal.failure_kind == "exception"
    assert r.execution_error.step.label == "fillet"
    assert len(r.snapshots) == 2 and r.snapshots[0].shape


def test_cancel():
    cancel = threading.Event()
    timer = threading.Timer(0.5, cancel.set)
    timer.start()
    r = check("while True: pass", CHECK, cancel=cancel)
    assert r.terminal.failure_kind == "cancelled"


def test_child_process_denied():
    code = (
        """import subprocess,sys
try:
    subprocess.run([sys.executable,"-c","pass"],check=True)
except OSError:
    pass
else:
    raise RuntimeError('child unexpectedly ran')
"""
        + BOX
    )
    r = check(code, CHECK)
    assert r.ok, r.render()
