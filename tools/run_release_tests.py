#!/usr/bin/env python3
"""Runs the test suites against the RELEASE (template_release, LTO) library:
the binary an exported game ships, not the debug one the suites normally load.

Builds the release library (unless --no-build), swaps it in for the installed
template_debug library, runs tools/run_tests.py with every other argument
passed through, and ALWAYS puts the original library back.

Why: optimizer and LTO differences (undefined behavior the debug build hides,
inlining across translation units, a symbol only one TU defines) show up only
in the release binary. Keep the bound API the same in both builds (no
DEBUG_ENABLED gates around binds) so every suite runs unchanged.

Linux (.so) and Windows (.dll); macOS ships .framework bundles (not swapped).

The release build shares SCons object files with the debug build, so the next
debug build recompiles everything. compile_commands.json is restored to the
debug flags afterwards (tools/run_sanitizer_tests.py reads it).

Usage:
    python3 tools/run_release_tests.py                    # build + every suite
    python3 tools/run_release_tests.py --no-build         # reuse the last release build (refused when stale)
    python3 tools/run_release_tests.py --suite item       # any run_tests.py filter
"""

from __future__ import annotations


import argparse
import filecmp
import glob
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run_tests import ADDON_BIN_DIR, PROJECT, REPO_ROOT  # noqa: E402

WORK_DIR = os.path.join(PROJECT, "test_results", "release")
SRC_DIR = os.path.join(REPO_ROOT, "src")


def newest_source_mtime() -> float:
    newest = 0.0
    for root, _dirs, files in os.walk(SRC_DIR):
        for name in files:
            if name.endswith((".cpp", ".hpp", ".h", ".inc")):
                newest = max(newest, os.path.getmtime(os.path.join(root, name)))
    return newest


def build_release() -> None:
    commands = os.path.join(REPO_ROOT, "compile_commands.json")
    saved = os.path.join(WORK_DIR, "compile_commands.debug.json")
    if os.path.exists(commands):
        shutil.copy2(commands, saved)
    env = dict(os.environ, GODOTPP_NONINTERACTIVE="1")  # no "press Enter" after the build
    try:
        code = subprocess.run(
            [sys.executable, os.path.join(REPO_ROOT, "tools", "compile_release_build.py")], env=env, cwd=REPO_ROOT
        ).returncode
    finally:
        if os.path.exists(saved):
            shutil.copy2(saved, commands)
            os.remove(saved)
    if code != 0:
        sys.exit("release build failed (exit %d)" % code)


def one_library(pattern: str) -> str:
    found = sorted(glob.glob(os.path.join(ADDON_BIN_DIR, "**", pattern), recursive=True))
    if len(found) != 1:
        sys.exit("expected one installed %s library, found: %s" % (pattern, found))
    return found[0]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-build", action="store_true", help="reuse the installed release library")
    args, runner_args = ap.parse_known_args()
    if sys.platform not in ("linux", "win32"):
        sys.exit("run_release_tests.py supports Linux and Windows (macOS frameworks are not swapped)")
    os.makedirs(WORK_DIR, exist_ok=True)
    if not args.no_build:
        build_release()
    ext = "dll" if sys.platform == "win32" else "so"
    release = one_library("*template_release*." + ext)
    stamp = os.path.join(ADDON_BIN_DIR, ".build_stamp.template_release")  # written by every successful release build
    built = max(os.path.getmtime(release), os.path.getmtime(stamp) if os.path.exists(stamp) else 0.0)
    if built < newest_source_mtime():
        sys.exit("refusing to run: %s is older than src/ (build it, or drop --no-build)" % release)
    installed = one_library("*template_debug*." + ext)

    backup = os.path.join(WORK_DIR, "original.so")
    shutil.copy2(installed, backup)
    try:
        shutil.copyfile(release, installed)
        runner = [sys.executable, os.path.join(REPO_ROOT, "tools", "run_tests.py")] + runner_args
        code = subprocess.run(runner, cwd=REPO_ROOT).returncode
    finally:
        shutil.copy2(backup, installed)
    if not filecmp.cmp(backup, installed, shallow=False):
        sys.exit("FAILED TO RESTORE %s: copy %s back by hand" % (installed, backup))
    os.remove(backup)
    print("release library: %s" % ("ALL GREEN" if code == 0 else "FAILED (exit %d)" % code))
    return code


if __name__ == "__main__":
    sys.exit(main())
