"""Regression tests for publication boundaries. No network, collection or deployment."""

import copy
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from audit_release import Audit, allowed_path, check_lock, video_tags, walk_json
from check_frozen import CRLF, pinned
from check_readme import claims
from nine.disclosure import (
    MANIFEST,
    SITE,
    original,
    original_index,
    price_band,
    public_protocol,
    sanitize,
)
from nine.meter import bound
from nine.plan import HERE, MODELS, read
from versioning import version, names, check_sums

ROOT = Path(__file__).resolve().parents[1]


def test_frozen_file_contract():
    pins = pinned()
    assert len(pins) == 43
    assert {k for k in pins if b"\r\n" in (ROOT / k).read_bytes()} == CRLF
    attrs = (ROOT / ".gitattributes").read_text(encoding="utf8").splitlines()
    for k in CRLF:
        assert k + " -text !eol" in attrs
    assert version() == "0.3.0"
    assert read(ROOT / "web/public/presentation.json")["presentation_version"] == "2.1"
    assert (
        read(ROOT / "web/public/traces/v21_hydraulic_manifold.json")["schema_version"]
        == "2.0"
    )


def test_public_evidence_projection():
    v1 = original()
    view = read(MANIFEST)
    index = read(SITE / "index.json")
    proto = read(HERE / "protocol.json")
    assert read(SITE / "protocol.json") == public_protocol(proto)
    assert original_index(index, v1, proto)["version"] == 1
    assert index["version"] == view["version"] == 2
    assert (
        index["missing"] == 0
        and index["unresolved"] == 4
        and index["status"] == "partial"
    )
    assert sum(view["tariff_bands"].values()) == 2671
    assert all(k not in read(SITE / "protocol.json") for k in ("ceiling", "opening"))
    assert all(set(v) == {"pilot", "main", "repeat"} for v in index["usage"].values())
    unknown = 0
    for m in index["models"]:
        file = read(SITE / m["file"])
        assert file["version"] == 2
        for c in file["pilots"] + [c for r in file["rows"] for c in r["calls"]]:
            assert (
                not {"started", "ended", "response_id", "reply", "history"} & c.keys()
            )
            if c["status"] == "unknown":
                unknown += 1
                assert (
                    c["estimate"] is None
                    and c["charge"] is None
                    and c["hold"] == bound(m["id"])
                )
            else:
                assert c["hold"] is None
                assert price_band(m["id"], c["usage"], c["tariff_band"]) == (
                    c["charge"],
                    c["estimate"],
                )
        if m["id"] in MODELS[1:3]:
            assert m["groups"]["complex"]["arms"]["C"]["cost_nano"] is None
    assert unknown == 5
    changed = copy.deepcopy(index)
    changed["models"][0]["groups"]["complex"]["arms"]["C"]["correct"] += 1
    with pytest.raises(ValueError):
        original_index(changed, v1, proto)


def test_invalid_pricing_never_degrades_silently():
    u = dict(input=1500, cached=1000, cache_write=0, output=400, reasoning=300)
    assert (
        price_band(MODELS[3], u, "peak")[1]
        == 2 * price_band(MODELS[3], u, "off_peak")[1]
    )
    with pytest.raises(ValueError):
        price_band(MODELS[1], u, "off_peak")
    with pytest.raises(ValueError):
        price_band(MODELS[3], u, "flat")
    with pytest.raises(ValueError):
        price_band(MODELS[0], dict(u, reasoning=401), "flat")
    fake = dict(
        status="unknown",
        usage=None,
        charge=None,
        estimate=0,
        hold=bound(MODELS[2]),
        started=4,
        ended=5,
    )
    with pytest.raises(ValueError):
        sanitize(fake, MODELS[2])


def test_recruiting_numbers_are_independently_derived():
    facts = claims()
    assert (
        facts["executable_complex"] == 33
        and facts["repaired"] == 271
        and facts["silent_B_calls"] == 0
    )
    assert facts["comparison"] == [273, 1, 50, 0]
    assert facts["stability"] == [88, 108, 83, 5]
    assert facts["regressions"] == 31


@pytest.mark.parametrize(
    "name",
    [
        "../untrusted.py",
        "raw/private.pem",
        "x.sqlite-wal",
        "test.dpapi",
        "build/map.js.map",
        "settings/credentials.yaml",
        "runs/ledger.json",
        "unsafe.db",
        "config.key",
    ],
)
def test_sensitive_paths(name):
    with pytest.raises(ValueError):
        allowed_path(name)


def test_detect_sensitive_data_in_runtime_assets():
    with pytest.raises(ValueError):
        walk_json({"extras": {"author": "not reviewed"}}, "fixture", True)
    with pytest.raises(ValueError):
        walk_json({"calls": [{"started": 42}]}, "benchmark/v2/test.json")
    with pytest.raises(ValueError):
        Audit().add("payload.js", b"//" + b"# sourceMappingURL" + "=".encode() + b"x")
    with pytest.raises(ValueError):
        Audit().add("payload.py", b"sk" + b"-" + b"x" * 40)
    with pytest.raises(ValueError):
        check_lock(
            b'{"packages":{"a":{"resolved":"https://example.invalid/x"}}}',
            "package-lock.json",
        )


def test_ffprobe_empty_vendor_is_specific_to_mp4_video(monkeypatch):
    stream = {"codec_type": "video", "tags": {"language": "und"}}
    probe = {"format": {}, "streams": [stream]}
    monkeypatch.setattr(
        "audit_release.subprocess.check_output", lambda cmd: json.dumps(probe).encode()
    )
    film = Path("clip.mp4")
    assert video_tags(film) == ["language"]
    stream["tags"]["vendor_id"] = "[0][0][0][0]"
    assert video_tags(film) == ["language", "vendor_id"]
    with pytest.raises(ValueError, match="unreviewed media metadata"):
        video_tags(Path("clip.webm"))
    probe["format"]["tags"] = {"vendor_id": stream["tags"].pop("vendor_id")}
    with pytest.raises(ValueError, match="unreviewed media metadata"):
        video_tags(film)
    probe["format"].clear()
    for key, value in [
        ("vendor_id", "[0][0][0][1]"),
        ("vendor_id", "ACME"),
        ("artist", "[0][0][0][0]"),
    ]:
        stream["tags"] = {key: value}
        with pytest.raises(ValueError, match="unreviewed media metadata"):
            video_tags(film)


def test_provenance_and_manual_gate():
    def load(f):
        return yaml.load(
            (ROOT / ".github/workflows" / f).read_text(encoding="utf8"),
            Loader=yaml.BaseLoader,
        )

    ci = load("ci.yml")
    pages = load("pages.yml")
    assert (
        set(pages["on"]) == {"workflow_dispatch"}
        and pages["on"]["workflow_dispatch"]["inputs"]["publish"]["default"] == "false"
    )
    assert "workflow_call" in ci["on"] and ci["permissions"] == pages[
        "permissions"
    ] == {"contents": "read"}
    verify = ci["jobs"]["verify"]
    assert set(verify["strategy"]["matrix"]["os"]) == {"windows-latest", "ubuntu-24.04"}
    steps = verify["steps"]
    assert steps[0]["with"]["persist-credentials"] == "false"
    commands = "\n".join(step.get("run", "") for step in steps)
    for expected in (
        "check_frozen.py --index",
        "pytest -q",
        "run_mini_eval.py --verify",
        "run_nine.py --verify",
        "npm ci",
        "npm run build",
        "npm run local",
        "npm run typecheck",
        "npm test",
        "release_candidate.py",
        "audit_release.py",
        "check_pages.py",
        "test_packages.py",
    ):
        assert expected in commands
    assert " --host" not in commands and "collect.py" not in commands
    jobs = pages["jobs"]
    assert jobs["acceptance"]["uses"] == "./.github/workflows/ci.yml"
    deploy = jobs["deploy"]
    assert (
        set(deploy["needs"]) == {"acceptance", "artifact"}
        and "inputs.publish" in deploy["if"]
        and "refs/heads/main" in deploy["if"]
    )
    assert deploy["permissions"] == {"pages": "write", "id-token": "write"}
    assert len(deploy["steps"]) == 1 and "stage_pages" in steps[-1]["if"]
    prefix = "${{ runner.temp }}/"
    release_files = (*names(version()), "SHA256SUMS.txt")
    expected = {prefix + "verified/" + f for f in release_files}
    actual = steps[-1]["with"]["path"].splitlines()
    assert sorted(actual) == sorted(expected | {prefix + "site.json"})
    handoff = jobs["artifact"]
    assert handoff["needs"] == "acceptance" and handoff["permissions"] == {
        "contents": "read"
    }
    gates = handoff["steps"]
    assert (
        gates[1]["with"]["name"] == steps[-1]["with"]["name"]
        and gates[1]["with"]["digest-mismatch"] == "error"
    )
    assert "promote_pages.py" in gates[2]["run"] and "npm" not in str(gates)
    assert gates[-1]["with"]["name"] == deploy["steps"][0]["with"]["artifact_name"]
    assert (
        "github.sha" in steps[-1]["with"]["name"]
        and "github.run_attempt" in steps[-1]["with"]["name"]
    )
    for step in [*steps, *gates, *deploy["steps"]]:
        if "uses" in step:
            assert re.fullmatch(r"actions/[a-z-]+@[0-9a-f]{40}", step["uses"])


def test_unique_candidate_set(tmp_path):
    v = version()
    members = names(v)
    lines = []
    for name in members:
        data = name.encode()
        (tmp_path / name).write_bytes(data)
        lines.append(sha256(data).hexdigest() + "  " + name)
    (tmp_path / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="ascii")
    assert len(check_sums(tmp_path, v)) == 3
    (tmp_path / members[0]).write_bytes(b"changed")
    with pytest.raises(ValueError):
        check_sums(tmp_path, v)


def test_pages_handoff_validates_commit_zip_and_file_hashes(tmp_path):
    from zipfile import ZipFile
    from promote_pages import stage

    archive = tmp_path / "geoassert-pages-0.3.0.zip"
    names = ["index.html", "benchmark.html", "benchmark/v2/index.json", "LICENSE"]
    with ZipFile(archive, "x") as z:
        for n in names:
            z.writestr(n, n.encode())
    sha = "1" * 40
    receipt = tmp_path / "site.json"
    data = dict(
        version="0.3.0",
        commit=sha,
        hashes={archive.name: sha256(archive.read_bytes()).hexdigest()},
        site={n: sha256(n.encode()).hexdigest() for n in names},
    )
    receipt.write_text(json.dumps(data), encoding="utf8")
    assert stage(archive, receipt, sha, tmp_path / "approved") == 4
    with pytest.raises(ValueError, match="source"):
        stage(archive, receipt, "2" * 40, tmp_path / "refused")
    data["site"]["index.html"] = "0" * 64
    receipt.write_text(json.dumps(data), encoding="utf8")
    with pytest.raises(ValueError, match="site file"):
        stage(archive, receipt, sha, tmp_path / "refused")
    with archive.open("ab") as fp:
        fp.write(b"changed")
    with pytest.raises(ValueError, match="ZIP"):
        stage(archive, receipt, sha, tmp_path / "refused")
    assert not (tmp_path / "refused").exists()


def test_generic_boundaries_do_not_announce_private_research_names():
    samples = [
        "C" + ":/" + "account" + "/draft.txt",
        "/mnt/" + "d/" + "internal/notes.md",
        "77" + "_" + "Internal/research.py",
        "EXAMPLE" + "2029 results",
        "private" + "29_" + "runs",
    ]
    for sample in samples:
        with pytest.raises(ValueError):
            Audit().add("example.md", sample.encode())
