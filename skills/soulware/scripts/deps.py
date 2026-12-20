"""Run one feature with dependencies isolated by task and Python version."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import venv

here = Path(__file__).resolve().parent
profiles = {"stems": here / "stems.txt", "editor": here / "editor.txt"}
profiles.update(
    {
        p.stem.removeprefix("requirements-"): p
        for p in (here / "watermarks").glob("requirements-*.txt")
    }
)
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("profile", choices=sorted(profiles))
p.add_argument(
    "--install",
    action="store_true",
    help="Create or update the selected local environment",
)
p.add_argument("--cache", type=Path, default=Path.home() / ".cache" / "soulware")
p.add_argument(
    "--run",
    nargs=argparse.REMAINDER,
    help="Run assist.py with stems or semantic dependencies",
)
args = p.parse_args()
if args.run is not None and args.profile not in ("stems", "semantic"):
    p.error("--run supports stems and semantic")
req = profiles[args.profile].resolve()
env = (
    args.cache.resolve()
    / f"{args.profile}-{sys.version_info.major}.{sys.version_info.minor}"
)
exe = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
if args.install:
    if not exe.exists():
        venv.EnvBuilder(with_pip=True).create(env)
    cmd = [
        str(exe),
        "-I",
        "-m",
        "pip",
        "install",
        "--disable-pip-version-check",
        "--no-input",
    ]
    if args.profile == "editor":
        cmd += ["--only-binary=:all:"]
    if args.profile == "stems":
        cmd += ["--only-binary=:all:", "--require-hashes"]
    subprocess.run(cmd + ["-r", str(req)], check=True, stdout=sys.stderr)
if args.run is not None:
    if not exe.exists():
        p.error("Environment missing. Use --install to enable it.")
    sys.exit(
        subprocess.call(
            [str(exe), "-E", "-s", "-B", "-X", "utf8", str(here / "assist.py"), *args.run]
        )
    )
print(exe if exe.exists() else f"Not installed. Requirements: {req}")
