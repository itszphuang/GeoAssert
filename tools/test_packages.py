"""Check already built candidate packages in separate, new environments."""

from pathlib import Path
import argparse
import os
import subprocess
import tarfile
import venv

from versioning import ROOT, check_sums, names, require, version


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dist", type=Path, required=True)
    p.add_argument("--workspace", type=Path, required=True)
    args = p.parse_args()
    where = args.workspace.resolve()
    require(
        not where.exists() and not where.is_relative_to(ROOT),
        "use a new directory outside this checkout",
    )
    folder = args.dist.resolve()
    tag = version()
    check_sums(folder, tag)
    whl, sdist, _ = names(tag)
    where.mkdir(parents=True)
    env = {k: v for k, v in os.environ.items() if k not in {"PYTHONPATH", "PYTHONHOME"}}
    env["PYTHONNOUSERSITE"] = "1"
    for kind in ("wheel", "sdist"):
        base = where / kind
        venv.create(base, with_pip=True)
        exe = base / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

        def run(*cmd, cwd=where):
            subprocess.run([exe, *cmd], check=True, cwd=cwd, env=env)

        if kind == "wheel":
            run("-m", "pip", "install", "--no-input", str(folder / whl) + "[studio]")
        else:
            with tarfile.open(folder / sdist, "r:gz") as arc:
                require(
                    all(x.isdir() or x.isfile() for x in arc),
                    "unexpected source archive entry",
                )
                arc.extractall(where, filter="data")
            tree = where / ("geoassert-" + tag)
            run("-m", "pip", "install", "--no-input", ".[studio]", cwd=tree)
            run("eval/run_mini_eval.py", "--verify", cwd=tree)
            run("eval/run_nine.py", "--verify", cwd=tree)
        run("-m", "pip", "check")
        run("-I", str(ROOT / "tools/check_install.py"), "--kind", kind)


if __name__ == "__main__":
    main()
