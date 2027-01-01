"""No API key required. Both programs are authored, both measurements are real."""
from geoassert.agent import mock_run


if __name__ == "__main__":
    trace = mock_run()
    for attempt in trace["rounds"]:
        print(attempt["verdict"], attempt["decision_reason"])
        print(attempt["unified_diff_from_parent"])
    print(trace["summary"])
