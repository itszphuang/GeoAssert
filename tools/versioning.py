"""Distribution identity and invariants for a new release of the same experiments."""

from __future__ import annotations

import ast
from hashlib import sha256
import json
from pathlib import Path
import re
import tomllib

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_bytes())


def require(test, message):
    if not test:
        raise ValueError(message)


def version(root=ROOT):
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf8"))[
        "project"
    ]
    tag = project["version"]
    require(
        re.fullmatch(r"\d+\.\d+\.\d+", tag)
        and project["license"] == "LicenseRef-MITNC-1.0",
        "release metadata",
    )
    values = [
        ast.literal_eval(node.value)
        for node in ast.parse(
            (root / "src/geoassert/__init__.py").read_text(encoding="utf8")
        ).body
        if isinstance(node, ast.Assign)
        and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id == "__version__"
    ]
    require(values == [tag], "Python import version")
    web = read(root / "web/package.json")
    lock = read(root / "web/package-lock.json")
    require(
        web["version"] == lock["version"] == lock["packages"][""]["version"] == tag,
        "web version mismatch",
    )
    env = root / "tools/rc-env"
    active = tomllib.loads((env / "uv.lock").read_text(encoding="utf8"))
    current = {p["name"]: p["version"] for p in active["package"]}
    require(
        current["geoassert"] == current["geoassert-release-environment"] == tag,
        "release lock mismatch",
    )
    require(
        tomllib.loads((env / "pyproject.toml").read_text(encoding="utf8"))["project"][
            "version"
        ]
        == tag,
        "environment manifest",
    )
    original = sha256((root / "uv.lock").read_bytes()).hexdigest()
    require(
        original
        == read(root / "eval/freeze.json")["sha256"]["../uv.lock"]
        == read(root / "eval/protocol.json")["sha256"]["../uv.lock"]
        == read(root / "eval/nine/protocol.json")["hashes"]["uv.lock"],
        "archival lock changed",
    )
    require(
        read(root / "web/public/presentation.json")["presentation_version"] == "2.1"
        and read(root / "eval/protocol.json")["protocol"] == "paired-2.1"
        and read(root / "eval/nine/protocol.json")["batch"] == "paired-nine-1",
        "independent identifiers",
    )
    return tag


def names(tag):
    return (
        f"geoassert-{tag}-py3-none-any.whl",
        f"geoassert-{tag}.tar.gz",
        f"geoassert-pages-{tag}.zip",
    )


def check_sums(folder, tag):
    expected = set(names(tag))
    files = {p.name for p in folder.iterdir()}
    require(files == expected | {"SHA256SUMS.txt"}, "unexpected release inventory")
    lines = (folder / "SHA256SUMS.txt").read_text(encoding="ascii").splitlines()
    require(len(lines) == 3, "three checksums required")
    table = {}
    for line in lines:
        key, filename = line.split("  ", 1)
        require(
            filename in expected and filename not in table,
            "unknown or duplicate artifact",
        )
        path = folder / filename
        require(
            not path.is_symlink() and sha256(path.read_bytes()).hexdigest() == key,
            "artifact hash mismatch",
        )
        table[filename] = key
    return table


if __name__ == "__main__":
    print(version())
