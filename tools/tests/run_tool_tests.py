"""Runs the template's tool tests (tools/tests/test_*.py). Run: python setup.py test-tools

They test the Godot++ tools against the template as it ships (plugin_name, the shipped
config.json, the template's own classes), so they run in the Godot++ repository (and its
forks) only. In your plugin (renamed, a Godot selected, classes added) they would fail for
reasons that have nothing to do with your code: there they are skipped with a note, and
`python setup.py check` and your CI stay green. GODOTPP_TOOL_TESTS=1 runs them anyway.
"""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def plugin_name() -> str:
    try:
        return str(json.loads((ROOT / "tools" / "config.json").read_text(encoding="utf-8")).get("pluginName", ""))
    except (OSError, ValueError):
        return ""


def origin_url() -> str:
    try:
        r = subprocess.run(
            ["git", "remote", "get-url", "origin"], cwd=ROOT, capture_output=True, text=True, timeout=30, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def is_template_repository() -> bool:
    """The Godot++ repository itself (or a fork of it), still named plugin_name."""
    url = origin_url().rstrip("/")
    url = url[: -len(".git")] if url.endswith(".git") else url
    return plugin_name() == "plugin_name" and url.replace(":", "/").endswith("/godot-plus-plus")


def main() -> int:
    if os.environ.get("GODOTPP_TOOL_TESTS", "").strip() != "1" and not is_template_repository():
        print(
            f"Skipped the template's own tool tests: they check an untouched Godot++ template, and this is "
            f"your plugin ({plugin_name() or 'unnamed'}). Your code is tested by `python setup.py test`. "
            "Run them anyway: GODOTPP_TOOL_TESTS=1 python setup.py test-tools"
        )
        return 0
    sys.path.insert(0, str(ROOT))
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tools" / "tests"), top_level_dir=str(ROOT))
    return 0 if unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
