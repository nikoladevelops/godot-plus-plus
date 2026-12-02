"""Shared helpers for the tool tests (python setup.py test-tools)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def git(*args: str, cwd: Path) -> str:
    env = dict(
        os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t"
    )
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env=env).stdout


def run_setup(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    """`python setup.py ...` in the repository, non-interactive."""
    full = dict(os.environ, GODOTPP_NONINTERACTIVE="1", **(env or {}))
    return subprocess.run(
        [sys.executable, "setup.py", *args], cwd=ROOT, capture_output=True, text=True, env=full, timeout=120
    )
