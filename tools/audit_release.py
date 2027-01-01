"""Fail-closed public-boundary audit of the Git candidate, history and distributions.

This checker reports file paths and rule names only. It never opens credential
stores, runs a provider or exports rejected content. Run on a reviewed checkout.
"""

from __future__ import annotations

import argparse
from collections import Counter
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import struct
import subprocess
import tarfile
from urllib.parse import urlsplit
import zipfile

ROOT = Path(__file__).resolve().parents[1]
LIST = ROOT / "tools/public-files.json"
BAD_EXT = {
    ".db",
    ".sqlite",
    ".sqlite3",
    ".key",
    ".pem",
    ".pfx",
    ".p12",
    ".dpapi",
    ".keychain",
    ".pyc",
    ".map",
    ".log",
    ".bak",
    ".orig",
    ".zip",
    ".tar",
    ".tar.gz",
    ".pdf",
    ".tex",
    ".rst.private",
    ".parquet",
    ".dump",
    ".har",
    ".stl",
    ".step",
    ".stp",
    ".ipynb",
}
PRIVATE = {
    ".env",
    ".dsh",
    ".aws",
    ".azure",
    ".ssh",
    ".git",
    ".cache",
    "credentials",
    "secrets",
    "node_modules",
    "raw-responses",
    "private-runs",
    "results",
    "events",
    "choices",
    "selections",
    "visible-rpc",
    "independent",
    "__pycache__",
    "private",
    "runs",
    "checkpoints",
    "research",
}
TEXT = {
    ".json",
    ".jsonl",
    ".ts",
    ".tsx",
    ".html",
    ".md",
    ".txt",
    ".js",
    ".css",
    ".py",
    ".mjs",
    ".yml",
    ".yaml",
    ".toml",
    ".lock",
    ".in",
    ".svg",
    ".cfg",
    ".pem",
    ".tsv",
    ".csv",
}
SECRETS = {
    "access token": rb"(?i)(?:\bsk-[a-z0-9_.-]{18,}|\bgh[pousr]_[a-z0-9]{20,}|github_pat_[a-z0-9_]{24,}|(?:AKIA|LTAI)[A-Za-z0-9]{16,})",
    "private key": rb"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----",
    "credential value": rb"""(?i)(?:api[_-]?key|access[_-]?token|password|authorization|client_secret)["']?\s*[=:]\s*["'](?:bearer\s+)?[a-z0-9./_+~-]{14,}["']""",
    "private path": rb"(?i)(?:\b[a-z]:[\\/]+[a-z0-9_.-][^/:\\\n]{0,78}[\\/]|/mnt/[a-z]/[a-z0-9_.-]+/|/(?:users|home)/[a-z0-9_.@-]+/|/root/\.|\\\\[^\\/\s]+\\Users\\)",
    "private endpoint": rb"(?i)(?:ws-[a-z0-9]{7,}\.cn-beijing|https?://[^\s/<>]+:[^\s/<>]+@|(?:https?|git\+https)://(?:10\.\d{1,3}\.|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.))",
    "research tree": rb"\b[A-Z]{3,15}[_ -]?20\d\d\b|\b[a-z]{3,14}\d{2}_[a-z][a-z0-9_]+|\b\d{2}_[A-Za-z]\w*[\\/]",
}
PATTERNS = {name: re.compile(pat) for name, pat in SECRETS.items()}
RECORD_ROOT = "benchmark/v2/"


def require(value, reason):
    if not value:
        raise ValueError(reason)


def git(*args, source=None):
    return subprocess.check_output(
        ["git", "--no-optional-locks", *args], input=source, cwd=ROOT
    )


def paths():
    return sorted(
        git("ls-files", "-z", "--cached", "--others", "--exclude-standard")
        .decode()
        .split("\0")[:-1]
    )


def allowed_path(name):
    path = PurePosixPath(name)
    leaf = path.name.lower()
    require(
        name == path.as_posix()
        and "\\" not in name
        and not path.is_absolute()
        and not re.match(r"^[a-zA-Z]:", name)
        and ".." not in path.parts
        and "\0" not in name,
        "unsafe archive or source path",
    )
    require(
        not PRIVATE.intersection(p.lower() for p in path.parts)
        and not any(part.lower().startswith((".env.", ".venv")) for part in path.parts)
        and path.suffix.lower() not in BAD_EXT
        and not leaf.endswith("~")
        and not re.search(
            r"(^|[-_.])(credentials?|secrets?|keyring|id_rsa|id_ed25519)(?:\.|$)", leaf
        )
        and not re.search(r"\.(?:sqlite3?|db)(?:[-.].*)?$", leaf),
        "private file category: " + path.suffix,
    )


def scan_bytes(data, where):
    # The negative isolation test asserts that this unmounted directory is absent.
    if where.endswith("tests/test_isolated.py"):
        literal = b'assert not any(Path(p).exists() for p in ["/' + b'root/.cache",'
        data = data.replace(literal, b"", 1)
    for kind, pattern in PATTERNS.items():
        require(not pattern.search(data), kind + " in " + where)


def walk_json(obj, where, metadata=False):
    if isinstance(obj, dict):
        if metadata:
            require(
                "extras" not in obj or obj["extras"] in ({}, None),
                "unreviewed glTF extras: " + where,
            )
            require("uri" not in obj, "external geometry dependency: " + where)
        for k, v in obj.items():
            if RECORD_ROOT in where:
                if k == "reply" and where.endswith("/protocol.json"):
                    approved = json.loads(
                        (ROOT / "eval/nine/protocol.json").read_bytes()
                    )["prompts"]
                    require(obj == approved, "unapproved prompt schema")
                    continue
                require(
                    k
                    not in {
                        "started",
                        "ended",
                        "ceiling",
                        "opening",
                        "cap",
                        "history",
                        "projected_nano",
                        "raw_response",
                        "reply",
                        "authorization",
                        "response_id",
                    },
                    "private ledger field: " + where,
                )
            walk_json(v, where, metadata)
    elif isinstance(obj, list):
        for item in obj:
            walk_json(item, where, metadata)
    elif isinstance(obj, str) and metadata:
        scan_bytes(obj.encode(), where)


def audit_glb(b, name):
    require(
        len(b) > 20 and struct.unpack_from("<4sII", b) == (b"glTF", 2, len(b)),
        "bad GLB: " + name,
    )
    i = 12
    chunks = []
    while i < len(b):
        size, kind = struct.unpack_from("<I4s", b, i)
        i += 8
        require(i + size <= len(b) and size % 4 == 0, "bad GLB length")
        if kind == b"JSON":
            obj = json.loads(b[i : i + size])
            require(
                obj["asset"]["version"] == "2.0"
                and obj["asset"].get("generator")
                == "https://github.com/mikedh/trimesh",
                "unregistered CAD metadata: " + name,
            )
            walk_json(obj, name, True)
        chunks.append(kind)
        i += size
    require(chunks == [b"JSON", b"BIN\0"], "unrecognized GLB chunk")


def audit_webp(b, name):
    require(
        b[:4] == b"RIFF"
        and b[8:12] == b"WEBP"
        and struct.unpack_from("<I", b, 4)[0] + 8 == len(b),
        "invalid WebP",
    )
    i = 12
    color = []
    while i < len(b):
        tag, n = struct.unpack_from("<4sI", b, i)
        require(
            tag in (b"VP8 ", b"VP8L", b"VP8X", b"ALPH", b"ICCP"),
            "unreviewed image metadata: " + name,
        )
        if tag == b"ICCP":
            profile = b[i + 8 : i + 8 + n]
            scan_bytes(profile, name)
            require(profile[36:40] == b"acsp", "invalid ICC profile")
            color.append(sha256(profile).hexdigest())
        i += 8 + n + (n & 1)
    require(i == len(b), "WebP length mismatch")
    return color


def check_lock(b, name):
    if name.endswith("uv.lock"):
        import tomllib

        data = tomllib.loads(b.decode("utf8"))
        for pkg in data["package"]:
            source = pkg["source"]
            require(
                source
                in (
                    {"editable": "."},
                    {"editable": "../../"},
                    {"virtual": "."},
                    {"registry": "https://pypi.org/simple"},
                ),
                "nonpublic dependency source",
            )
            for item in [
                *pkg.get("wheels", []),
                *([pkg["sdist"]] if "sdist" in pkg else []),
            ]:
                u = urlsplit(item["url"])
                require(
                    u.netloc == "files.pythonhosted.org"
                    and u.scheme == "https"
                    and re.fullmatch(r"sha256:[a-f0-9]{64}", item["hash"]),
                    "unverified Python artifact",
                )
    if name.endswith("package-lock.json"):
        packages = json.loads(b)["packages"]
        for k, pkg in packages.items():
            if not k:
                continue
            if pkg.get("inBundle"):
                parent, sep, child = k.rpartition("/node_modules/")
                owner = packages.get(parent, {})
                require(
                    sep
                    and "resolved" not in pkg
                    and "integrity" not in pkg
                    and child in owner.get("bundleDependencies", [])
                    and child in owner.get("dependencies", {})
                    and "integrity" in owner,
                    "unregistered bundled dependency",
                )
                continue
            u = urlsplit(pkg.get("resolved", ""))
            require(
                u.scheme == "https"
                and u.netloc == "registry.npmjs.org"
                and pkg.get("integrity", "").startswith("sha512-"),
                "unverified npm source",
            )


def video_tags(path):
    command = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format_tags:stream_tags:stream=codec_type",
        "-of",
        "json",
        str(path),
    ]
    data = json.loads(subprocess.check_output(command))
    require(
        [s["codec_type"] for s in data["streams"]] == ["video"],
        "unexpected media streams",
    )
    keys = set()
    for item in (data["format"], *data["streams"]):
        for key, value in item.get("tags", {}).items():
            key = key.lower()
            # FFprobe 6 renders the empty MP4 sample-entry vendor as four
            # zero bytes. FFprobe 8 omits the same field on these films.
            empty_vendor = (
                item is data["streams"][0]
                and path.suffix == ".mp4"
                and key == "vendor_id"
                and value == "[0][0][0][0]"
            )
            require(
                empty_vendor
                or key
                in {
                    "encoder",
                    "language",
                    "handler_name",
                    "duration",
                    "major_brand",
                    "minor_version",
                    "compatible_brands",
                },
                "unreviewed media metadata",
            )
            scan_bytes(value.encode(), path.name)
            keys.add(key)
    return sorted(keys)


@lru_cache(maxsize=1)
def media_hashes():
    pin = json.loads((ROOT / "web/approved-media.json").read_bytes())
    return {
        item["sha256"]
        for name, item in pin["files"].items()
        if name.endswith((".mp4", ".webm"))
    }


class Audit:
    def __init__(self):
        self.summary = Counter()
        self.icc = set()
        self.names = set()

    def add(self, name, b):
        allowed_path(name)
        require(name.casefold() not in self.names, "duplicate candidate path: " + name)
        self.names.add(name.casefold())
        self.summary["files"] += 1
        self.summary["bytes"] += len(b)
        suffix = PurePosixPath(name).suffix.lower()
        if suffix in (".mp4", ".webm"):
            require(sha256(b).hexdigest() in media_hashes(), "unapproved film: " + name)
            self.summary["videos"] += 1
            return
        if suffix == ".webp":
            self.icc.update(audit_webp(b, name))
            self.summary["images"] += 1
            return
        if suffix == ".glb":
            audit_glb(b, name)
            self.summary["glb"] += 1
            return
        if suffix == ".woff2":
            require(b[:4] == b"wOF2", "unrecognized font")
            return
        require(
            suffix in TEXT
            or PurePosixPath(name).name
            in {
                ".gitattributes",
                ".gitignore",
                "LICENSE",
                "RECORD",
                "WHEEL",
                "METADATA",
                "PKG-INFO",
            },
            "unreviewed source type: " + name,
        )
        scan_bytes(b, name)
        if suffix in (".js", ".mjs", ".css"):
            require(b"sourceMappingURL=" not in b, "source map link: " + name)
        if suffix in (".json", ".jsonl"):
            values = (
                [json.loads(b)]
                if suffix == ".json"
                else [json.loads(line) for line in b.splitlines() if line.strip()]
            )
            for obj in values:
                # Scan decoded data, too, including JSON escaped separators.
                scan_bytes(json.dumps(obj, ensure_ascii=False).encode(), name)
                walk_json(obj, name)
            self.summary["json"] += 1
        if name.endswith(("uv.lock", "package-lock.json")):
            check_lock(b, name)
            self.summary["locks"] += 1
        if suffix == ".svg":
            require(
                not re.search(
                    rb"(?i)<!--.*?(?:creator|author)|<metadata\b|<script\b|href=.https?://",
                    b,
                ),
                "unreviewed SVG metadata: " + name,
            )

    def record(self):
        return {**self.summary, "icc_profiles": sorted(self.icc)}


def inspect_tree(root, items):
    result = Audit()
    for name in items:
        allowed_path(name)
        p = root / name
        require(
            p.is_file()
            and not p.is_symlink()
            and p.resolve().is_relative_to(root.resolve()),
            "unsafe path",
        )
        result.add(name, p.read_bytes())
    return result.record()


def history():
    revisions = git("rev-list", "--all").decode().splitlines()
    # In an intentionally commit-free checkout, history must be checked separately
    # against the original repository. Never treat an empty history as a pass.
    require(revisions, "no commit history available")
    authors = set()
    blobs = {}
    for rev in revisions:
        scan_bytes(git("show", "-s", "--format=%B", rev), "commit message " + rev[:12])
        for email in git("show", "-s", "--format=%ae%n%ce", rev).decode().splitlines():
            if email and "noreply" not in email.lower():
                authors.add(email)
        for row in git("ls-tree", "-r", "-z", rev).split(b"\0"):
            if not row:
                continue
            info, name = row.split(b"\t", 1)
            mode, kind, oid = info.decode().split()
            require(
                mode in {"100644", "100755"} and kind == "blob",
                "non-file object in history",
            )
            allowed_path(name.decode())
            blobs.setdefault(oid, name.decode())
    raw = git("cat-file", "--batch", source=("\n".join(blobs) + "\n").encode())
    cursor = 0
    result = Audit()
    for oid, name in blobs.items():
        end = raw.index(b"\n", cursor)
        actual, kind, length = raw[cursor:end].decode().split()
        require(actual == oid and kind == "blob", "history read failure")
        cursor = end + 1
        result.add(oid + "/" + name, raw[cursor : cursor + int(length)])
        cursor += int(length) + 1
    require(cursor == len(raw), "unverified history bytes")
    return dict(
        commits=len(revisions), non_noreply_addresses=len(authors), **result.record()
    )


def inspect_package(path):
    result = Audit()
    if path.name.endswith(".tar.gz"):
        with tarfile.open(path, "r:gz") as archive:
            for item in archive:
                require(item.isfile() or item.isdir(), "non-file in sdist")
                if item.isfile():
                    allowed_path(item.name)
                    result.add(item.name, archive.extractfile(item).read())
    else:
        with zipfile.ZipFile(path) as archive:
            for item in archive.infolist():
                require(
                    (item.external_attr >> 16) & 0o170000 != 0o120000, "archive symlink"
                )
                if not item.is_dir():
                    allowed_path(item.filename)
                    result.add(item.filename, archive.read(item))
    return result.record()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", action="store_true")
    parser.add_argument("--dist", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument(
        "--strict-media",
        action="store_true",
        help="Require ffprobe for container and stream metadata",
    )
    args = parser.parse_args()
    items = paths()
    reviewed = json.loads(LIST.read_bytes())["paths"]
    require(items == reviewed, "candidate files differ from tools/public-files.json")
    out = {"candidate": inspect_tree(ROOT, items)}
    if args.history:
        out["history"] = history()
    if shutil.which("ffprobe"):
        out["video_tags"] = {
            f.name: video_tags(f)
            for f in (ROOT / "web/public/media").iterdir()
            if f.suffix in {".webm", ".mp4"}
        }
        require(len(out["video_tags"]) == 4, "missing video metadata")
    else:
        require(not args.strict_media, "ffprobe required")
        out["video_tags"] = "unavailable, file digests only"
    if args.dist:
        for name in ("dist", "local-dist"):
            base = ROOT / "web" / name
            require((base / "benchmark.html").is_file(), "missing site")
            out[name] = inspect_tree(
                base,
                [
                    p.relative_to(base).as_posix()
                    for p in base.rglob("*")
                    if p.is_file()
                ],
            )
        for suffix in ("*.whl", "*.tar.gz", "*.zip"):
            (path,) = args.dist.glob(suffix)
            out[path.name] = inspect_package(path)
    print(json.dumps(out, indent=2))
    if args.report:
        args.report.write_text(
            json.dumps(out, indent=2) + "\n", encoding="utf8", newline="\n"
        )


if __name__ == "__main__":
    main()
