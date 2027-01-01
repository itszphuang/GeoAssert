"""Key-free CLI. Arbitrary input is never implicitly trusted."""

import argparse
import json
from pathlib import Path


def main(argv=None):
    parser = argparse.ArgumentParser(prog="geoassert")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("check", help="Verify a reviewed local CadQuery program")
    p.add_argument("program", type=Path)
    p.add_argument("--checks", type=Path)
    p.add_argument("--output", default="result")
    p.add_argument(
        "--trusted",
        action="store_true",
        help="I reviewed this Python code and trust it to run locally",
    )
    p.add_argument("--timeout", type=float, default=30)
    p = sub.add_parser("run", help="Run a seeded through-bore repair")
    p.add_argument("--provider", choices=["mock"], default="mock")
    p.add_argument("--out", type=Path, default=Path("results/mock"))
    p.add_argument("--max-repairs", type=int, choices=range(4), default=3)
    p = sub.add_parser("trace", help="Validate and print a replay without running code")
    p.add_argument("path", type=Path)
    p.add_argument("--policy", choices=["C", "D", "E"], default="C")
    p = sub.add_parser("studio", help="Serve installed replay assets on loopback")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument(
        "--enable-mock",
        action="store_true",
        help="Allow local runs of the fixed, trusted plate example",
    )
    p = sub.add_parser("eval", help="Read a checked offline evaluation")
    p.add_argument(
        "--batch", choices=["paired-2.1", "paired-nine-1"], default="paired-2.1"
    )
    p.add_argument("--summary", type=Path)
    p.add_argument(
        "--model", help="Exact benchmark model ID, or sol / flash for paired-2.1"
    )
    args = parser.parse_args(argv)
    if args.command == "check":
        if not args.trusted:
            parser.error(
                "Only reviewed programs are supported. An isolated runner is required for untrusted code."
            )
        from .checker import check

        code = args.program.read_text(encoding="utf8")
        report = check(
            code,
            args.checks.read_text(encoding="utf8") if args.checks else code,
            timeout=args.timeout,
            output=args.output,
        )
        print(report.render())
        return 0 if report.ok else 1
    if args.command == "studio":
        try:
            import uvicorn
            from .server import create_app
        except ImportError:
            parser.error("Install the studio extra to use this command.")
        if not 1024 <= args.port <= 65535:
            parser.error("Choose an unprivileged local port.")
        uvicorn.run(
            create_app(args.port, enable_mock=args.enable_mock),
            host="127.0.0.1",
            port=args.port,
            access_log=False,
            proxy_headers=False,
        )
        return 0
    from .contracts import validate, validator, resource

    if args.command == "eval":
        if args.batch == "paired-nine-1":
            from .benchmark import load_index

            if args.summary:
                parser.error("paired-nine-1 reads its bundled index")
            index = load_index()
            result = index
            if args.model:
                result = next(
                    (row for row in index["models"] if row["id"] == args.model), None
                )
                if result is None:
                    parser.error("choose an exact model ID in the benchmark")
            print(json.dumps(result, indent=2))
            return 0
        if args.model not in {None, "sol", "flash"}:
            parser.error("choose sol or flash for paired-2.1")
        summary = json.loads(
            (
                args.summary
                or resource(
                    "eval/summary_flash.json"
                    if args.model == "flash"
                    else "eval/summary.json"
                )
            ).read_text(encoding="utf8")
        )
        validator("evaluation").validate(summary)
        print(json.dumps(summary, indent=2))
        return 0
    if args.command == "trace":
        data = json.loads(args.path.read_text(encoding="utf8"))
        base = args.path.parent
        if base.name == "traces" and (base.parent / "models").exists():
            base = base.parent
        trace = validate(data, base, policy=args.policy)
    else:
        from .agent import mock_run

        path = args.out
        if path.exists() and any(path.iterdir()):
            from uuid import uuid4

            path = path / uuid4().hex
        trace = mock_run(directory=path, max_repairs=args.max_repairs)
        print(f"Replay: {path / 'trace.json'}")
    for r in trace["rounds"]:
        c = r["coverage"]
        print(
            f"R{r['round_index']} {r['verdict']} {c['passed']}/{c['required']} {r['decision']}  {r['decision_reason']}"
        )
    print(json.dumps(trace["summary"]))
    return 0 if args.command == "trace" or trace["summary"]["converged"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
