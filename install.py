"""Install the bundled Soulware skill offline without replacing existing files."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


SOURCE = Path(__file__).resolve().parent / "skills" / "soulware"


def verify(folder):
    for name in ("SKILL.md", "scripts/assist.py", "benchmarks/test_editor.py"):
        if not (folder / name).is_file():
            raise SystemExit(f"Missing file: {folder / name}")
    subprocess.run(
        [sys.executable, "-B", "-X", "utf8", "-m", "unittest", "discover", "-s", "benchmarks"],
        cwd=folder, check=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skills-dir", type=Path, default=Path.home() / ".codex" / "skills",
                        help="Parent directory for the soulware folder")
    parser.add_argument("--check", action="store_true", help="Compare installed files and run tests")
    args = parser.parse_args()
    parent = args.skills_dir.expanduser().resolve()
    target = parent / "soulware"
    if target.is_symlink():
        parser.error(f"Cannot use a symlink as the destination: {target}")
    if target.exists():
        for path in SOURCE.rglob("*"):
            if not path.is_file() or "__pycache__" in path.parts or path.suffix == ".pyc":
                continue
            other = target / path.relative_to(SOURCE)
            if not other.is_file() or other.read_bytes() != path.read_bytes():
                parser.error(f"Missing or different file: {other}. Nothing overwritten.")
        verify(SOURCE)
        print(f"Verified bundled files in {target}")
        return
    if args.check:
        parser.error(f"Not installed: {target}")
    if SOURCE in parent.parents or parent == SOURCE:
        parser.error("Choose a directory outside the skill source.")
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        staged = Path(tmp) / "soulware"
        shutil.copytree(SOURCE, staged, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        verify(staged)
        if target.exists() or target.is_symlink():
            parser.error(f"Destination appeared during installation: {target}")
        staged.rename(target)
    print(f"Installed {target}. Open a new chat.")


if __name__ == "__main__":
    main()
