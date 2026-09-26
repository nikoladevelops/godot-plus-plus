"""Compiles the release (optimized) build. Run: python tools/compile_release_build.py"""
from __future__ import annotations

import sys
from pathlib import Path

# Bootstrap so absolute imports work whether run as `python tools/foo.py` or `python -m tools.foo`
if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from tools.scons_helpers import clear_screen, run_scons_build

if __name__ == "__main__":
    import os as _os

    try:
        clear_screen()
        # CI/non-interactive: generous timeout instead of hanging forever.
        timeout = 3600 if _os.environ.get("CI") else None
        rc = run_scons_build(target="template_release", timeout=timeout)
        raise SystemExit(rc)
    except KeyboardInterrupt:
        print("\nBuild cancelled by user.")
        sys.exit(130)
