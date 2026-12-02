#!/usr/bin/env python3
"""Build dist/ucd-core-impact.zip for upload in claude.ai (Settings > Capabilities > Skills).

Files come from git: tracked files when the repo has commits, otherwise every file git would
add (not matched by .gitignore). Tests, dist/ and caches are left out. Everything sits under a
ucd-core-impact/ prefix so the zip unpacks to one skill folder.

    python tools/build_skill_zip.py
"""
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "ucd-core-impact"
EXCLUDE_DIRS = {"tests", "dist", "__pycache__", ".pytest_cache", ".git", ".claude", "_validation", ".github"}
EXCLUDE_SUFFIX = {".pyc", ".pyo"}


def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True).stdout.decode("utf-8")


def files():
    try:
        has_commits = subprocess.run(["git", "rev-parse", "--verify", "HEAD"], cwd=ROOT,
                                     capture_output=True).returncode == 0
        out = _git("ls-files", "-z") if has_commits else _git("ls-files", "-z", "--cached", "--others",
                                                               "--exclude-standard")
        paths = [p for p in out.split("\0") if p]
    except (OSError, subprocess.CalledProcessError):
        sys.exit("git is needed to decide which files belong in the skill (run inside the repo).")
    keep = []
    for p in sorted(set(paths)):
        parts = Path(p).parts
        if set(parts) & EXCLUDE_DIRS or Path(p).suffix in EXCLUDE_SUFFIX or not (ROOT / p).is_file():
            continue
        keep.append(p)
    return keep


def build(dest=None):
    dest = Path(dest or ROOT / "dist" / f"{NAME}.zip")
    dest.parent.mkdir(parents=True, exist_ok=True)
    keep = files()
    if "SKILL.md" not in keep:
        print("warning: SKILL.md is missing; claude.ai will not recognise the skill", file=sys.stderr)
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for p in keep:
            z.write(ROOT / p, f"{NAME}/{Path(p).as_posix()}")
    return dest, keep


if __name__ == "__main__":
    path, keep = build()
    print(f"Wrote {path} ({len(keep)} files)")
