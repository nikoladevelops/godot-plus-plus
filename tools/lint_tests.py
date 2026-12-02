#!/usr/bin/env python3
"""Static lint for the GUT suites (run automatically by
tools/run_tests.py; exit code 1 on any violation).

Rules (each one exists because a past change silently weakened the suites):
  R1  no `extends SceneTree` scripts under test_project/ (legacy print-based
      suites bypass GUT, strict errors and the leak gate).
  R2  every tests/**/test_*.gd extends ExtensionTest (tests_meta/ canaries are
      exempt and extend GutTest on purpose).
  R3  no GUT `wait_physics_frames(` / `wait_process_frames(` /
      `wait_idle_frames(` in suites: they resume after N+1 frames. Use
      ExtensionTest.physics(n) / idle(n).
  R6  every suite is listed in tests/README.md (by its tests/-relative path).
  R7  no `print(` debugging left in suites, except lines starting with
      print("BENCH (benchmark output parsed by humans/tools).
  R8  no suite defines a function that shadows a GutTest internal (a
      `func _fail(` helper replaced GUT's own: every failing assert of the
      file passed silently). The names come from addons/gut/test.gd.

Usage:
    python3 tools/lint_tests.py            # lint, exit 1 on violations
"""

from __future__ import annotations

from collections.abc import Iterator


import os
import re
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT = os.path.join(REPO_ROOT, "test_project")
TESTS_DIR = os.path.join(PROJECT, "tests")
README = os.path.join(TESTS_DIR, "README.md")

GUT_WAIT = re.compile(r"\bwait_(physics|process|idle)_frames\s*\(")


def code_part(line: str) -> str:
    """Line without its trailing comment (good enough: suites never put '#'
    inside strings that matter for these rules)."""
    stripped = line.lstrip()
    if stripped.startswith("#"):
        return ""
    idx = line.find(" #")
    return line if idx < 0 else line[:idx]


def suites() -> Iterator[tuple[str, str]]:
    for dirpath, _, files in os.walk(TESTS_DIR):
        for name in sorted(files):
            if name.startswith("test_") and name.endswith(".gd"):
                full = os.path.join(dirpath, name)
                yield os.path.relpath(full, TESTS_DIR).replace(os.sep, "/"), full


GODOT_VIRTUALS = {
    "_init",
    "_ready",
    "_process",
    "_physics_process",
    "_notification",
    "_enter_tree",
    "_exit_tree",
    "_input",
    "_unhandled_input",
    "_to_string",
    "_get",
    "_set",
    "_get_property_list",
}


def gut_internals() -> set[str]:
    """Every `func _name` GutTest defines (a suite must never redefine one)."""
    path = os.path.join(PROJECT, "addons", "gut", "test.gd")
    if not os.path.exists(path):
        return set()
    with open(path, encoding="utf-8") as handle:
        names = set(re.findall(r"^func\s+(_\w+)\s*\(", handle.read(), re.M))
    return names - GODOT_VIRTUALS


def lint() -> list[str]:
    problems = []
    internals = gut_internals()
    # R1 over the whole project (addons excluded).
    for dirpath, dirs, files in os.walk(PROJECT):
        # Folders Godot ignores (.gdignore) hold tools, never suites.
        dirs[:] = [
            d
            for d in dirs
            if d not in ("addons", ".godot") and not os.path.isfile(os.path.join(dirpath, d, ".gdignore"))
        ]
        for name in files:
            if not name.endswith(".gd"):
                continue
            full = os.path.join(dirpath, name)
            with open(full, encoding="utf-8") as handle:
                head = handle.read(4096)
            if re.search(r"^extends\s+SceneTree\b", head, re.M):
                problems.append(
                    f"R1 {os.path.relpath(full, REPO_ROOT)}: legacy `extends SceneTree` suite; port it to ExtensionTest"
                )

    readme = open(README, encoding="utf-8").read() if os.path.exists(README) else ""
    for rel, full in suites():
        with open(full, encoding="utf-8") as handle:
            lines = handle.read().split("\n")
        first_code = next((ln for ln in lines if ln.strip() and not ln.startswith("#")), "")
        if not re.match(r"extends\s+ExtensionTest\b", first_code):
            problems.append(f"R2 tests/{rel}: must start with `extends ExtensionTest` (got `{first_code.strip()}`)")
        for no, line in enumerate(lines, 1):
            code = code_part(line)
            if GUT_WAIT.search(code):
                problems.append(
                    f"R3 tests/{rel}:{no}: GUT wait_*_frames resumes after N+1 frames; use physics(n)/idle(n)"
                )
            shadow = re.match(r"^(?:static\s+)?func\s+(_\w+)\s*\(", code)
            if shadow and shadow.group(1) in internals:
                problems.append(
                    f"R8 tests/{rel}:{no}: `{shadow.group(1)}` shadows GutTest's own (its asserts would stop failing); rename it"  # noqa: E501
                )
            if re.search(r"^\s*print\(", code) and not re.search(r'print\("BENCH', code):
                problems.append(
                    f"R7 tests/{rel}:{no}: stray print(); assert instead (or prefix BENCH for benchmark output)"
                )
        if f"`{rel}`" not in readme:
            problems.append(f"R6 tests/{rel}: not listed in tests/README.md (add a `{rel}` entry)")
    return problems


def main() -> int:
    problems = lint()
    if problems:
        print(f"test lint: {len(problems)} violation(s)")
        for p in problems:
            print("  " + p)
        return 1
    print("test lint: clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
