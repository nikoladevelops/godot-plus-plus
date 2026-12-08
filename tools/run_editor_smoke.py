#!/usr/bin/env python3
"""Editor smoke run for the extension: the headless test suites run with
Engine.is_editor_hint() == false, so editor-only paths (@tool code, inspector
plugins, editor previews) are exercised here instead. Each scene under
test_project/tests/editor_smoke/ is opened in a headless EDITOR; a @tool
probe inside it drives the editor paths and prints "SMOKE OK" (or
"SMOKE FAIL: <step>" lines) before quitting.

The editor runs on a THROWAWAY COPY of test_project (no .godot/editor
session state, log file in the copy): an editor run on the real project
saves its open scenes, and the developer's next editor launch would reopen
the smoke scene. The probes only act when started with --godotpp-editor-smoke,
and each scene is also opened WITHOUT it to prove the probe stays inert.

Green when, for every scene: the flagged run exits 0 with SMOKE OK and no
SCRIPT ERROR / ERROR: / crash line, and the unflagged run prints no SMOKE
line at all.

Usage:
    python3 tools/run_editor_smoke.py
"""

from __future__ import annotations

from collections.abc import Iterator


import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run_tests import (  # noqa: E402
    PROJECT,
    REPO_ROOT,
    godot_binary,
    gut_mismatch,
    refresh_class_cache,
    stale_binary_reason,
)

SMOKE_DIR = os.path.join(PROJECT, "tests", "editor_smoke")
RUNNER_FLAG = "--godotpp-editor-smoke"
BAD_LINE = re.compile(
    r"SCRIPT ERROR|^\s*ERROR:|Parse Error|Failed to load|Segmentation fault|signal 11|Program crashed"
)


def scenes() -> Iterator[str]:
    for name in sorted(os.listdir(SMOKE_DIR)):
        if name.endswith(".tscn"):
            yield "res://tests/editor_smoke/" + name


def copy_project(dest: str) -> None:
    """test_project without bulky results and without the editor session."""

    def ignore(directory: str, names: list[str]) -> set[str]:
        skip = set()
        rel = os.path.relpath(directory, PROJECT)
        if rel == ".":
            skip.add("test_results")
        if rel == ".godot":
            skip.add("editor")
        # Folders Godot ignores (a .gdignore inside) are invisible to the editor.
        skip.update(n for n in names if os.path.isfile(os.path.join(directory, n, ".gdignore")))
        return skip & set(names)

    shutil.copytree(PROJECT, dest, ignore=ignore, symlinks=True)
    disable_gut_editor_plugin(dest)


GUT_PLUGIN = '"res://addons/gut/plugin.cfg"'


def disable_gut_editor_plugin(project: str) -> None:
    """The copy's editor runs without GUT's editor plugin: the smoke never uses
    it, and on every fresh copy it asks the GitHub API for GUT updates, so a
    rate-limited (CI) or offline machine failed the smoke with its error."""
    path = os.path.join(project, "project.godot")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if GUT_PLUGIN not in text:
        return  # not enabled in this project
    entry = GUT_PLUGIN if GUT_PLUGIN + "," not in text else GUT_PLUGIN + ","
    text = text.replace(entry, "").replace(", )", ")")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def run_editor(
    godot: str, project: str, scene: str, flagged: bool, frames: int, log_file: str
) -> tuple[int, list[str]]:
    cmd = [
        godot,
        "--headless",
        "--editor",
        "--path",
        project,
        "--log-file",
        log_file,
        scene,
        "--quit-after",
        str(frames),
    ]
    if flagged:
        cmd += ["--", RUNNER_FLAG]
    # The class reference probe reads the docs from the repository (the editor runs on a copy).
    env = dict(os.environ, GODOTPP_DOC_CLASSES=os.path.join(REPO_ROOT, "doc_classes"))
    proc = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True, errors="replace", timeout=300, env=env)
    return proc.returncode, (proc.stdout + proc.stderr).splitlines()


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="Run the @tool probes of tests/editor_smoke/ in a headless editor.")
    ap.add_argument("--scene", action="append", help="only smoke scenes whose name contains this (repeatable)")
    args = ap.parse_args(sys.argv[1:] if argv is None else argv)
    reason = stale_binary_reason()
    if reason:
        print("refusing to run: " + reason)
        return 1
    godot = godot_binary()
    gut_problem = gut_mismatch(godot)
    if gut_problem:
        print("refusing to run: " + gut_problem)
        return 1
    if not refresh_class_cache(godot):
        return 1
    ok = True
    if not os.path.isdir(SMOKE_DIR):
        print("no editor smoke probes (test_project/tests/editor_smoke/*.tscn)")
        return 0
    work = tempfile.mkdtemp(prefix="godotpp_editor_smoke_")
    try:
        project = os.path.join(work, "test_project")
        copy_project(project)
        log_file = os.path.join(work, "editor.log")
        picked = [s for s in scenes() if not args.scene or any(f in s for f in args.scene)]
        if not picked:
            print("no editor smoke scene matched")
            return 1
        for scene in picked:
            code, lines = run_editor(godot, project, scene, True, 900, log_file)
            smoke = [line for line in lines if line.startswith("SMOKE")]
            bad = [line for line in lines if BAD_LINE.search(line)]
            passed = (
                code == 0 and "SMOKE OK" in smoke and not bad and not any(s.startswith("SMOKE FAIL") for s in smoke)
            )
            # Without the runner flag the probe must not act (a developer's
            # editor reopening or previewing the scene must never be touched).
            code_inert, lines_inert = run_editor(godot, project, scene, False, 240, log_file)
            stray = [line for line in lines_inert if line.startswith("SMOKE") or BAD_LINE.search(line)]
            inert = code_inert == 0 and not stray
            print(("PASS  " if passed and inert else "FAIL  ") + scene)
            for line in smoke + bad:
                print("    " + line)
            if not inert:
                print("    probe acted without " + RUNNER_FLAG + ": " + "; ".join(stray or ["exit %d" % code_inert]))
            ok = ok and passed and inert
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print("EDITOR SMOKE OK" if ok else "EDITOR SMOKE FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
