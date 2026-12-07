"""tools/ci_build.py: quiet CI output, readable failures, exact SCons cache pruning."""

from __future__ import annotations

import argparse
import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import ci_build


def run_script(body: str, log: Path, env: dict[str, str] | None = None) -> tuple[int, str]:
    out = io.StringIO()
    with mock.patch.dict(os.environ, env or {}, clear=False), contextlib.redirect_stdout(out):
        code = ci_build.run_quiet([sys.executable, "-c", body], log)
    return code, out.getvalue()


class SummaryTest(unittest.TestCase):
    def test_compile_lines_are_summarized_with_progress(self) -> None:
        s = ci_build.Summary()
        shown = [s.feed(f"Compiling src/f{i}.cpp ...") for i in range(250)]
        shown.append(s.feed("Retrieved `bin/x.o' from cache"))
        self.assertEqual(
            [x for x in shown if x],
            ["... 100 build steps done (0 from the cache)", "... 200 build steps done (0 from the cache)"],
        )
        self.assertEqual((s.files, s.retrieved), (251, 1))

    def test_cache_debug_lines_record_the_used_files_and_never_print(self) -> None:
        s = ci_build.Summary()
        self.assertIsNone(s.feed("CacheRetrieve(a.o):  retrieving from 0a1b2c\n"))
        self.assertIsNone(s.feed("CachePush(b.o):  pushing to ffee01\n"))
        self.assertIsNone(s.feed("CachePush(c.o):  123abc already exists in cache\n"))
        self.assertIsNone(s.feed("CacheRetrieve(d.o):  777 not in cache\n"))
        self.assertIsNone(s.feed("requests: 3, hits: 1, misses: 2, hit rate: 33.33%\n"))
        self.assertEqual(s.used, {"0a1b2c", "ffee01", "123abc"})
        self.assertEqual(s.tail, [])

    def test_errors_are_deduplicated_capped_and_clipped(self) -> None:
        s = ci_build.Summary()
        for _ in range(250_000):  # the MinGW fallback printed 255k such lines in one step
            s.feed("ld.exe: x.o: undefined reference to `foo'" + "x" * 900)
        for i in range(100):
            s.feed(f"src/a.cpp:{i}: error: boom")
        report = s.report(1, 1.0, Path("build.log"))
        self.assertLess(len(report), 2 * ci_build.MAX_ERRORS + ci_build.TAIL_LINES + 10)
        self.assertTrue(all(len(line) < ci_build.LINE_CHARS + 20 for line in report))
        self.assertTrue(any("FAILED (exit code 1)" in line for line in report))

    def test_file_names_holding_error_are_not_errors(self) -> None:
        s = ci_build.Summary()
        s.feed("Compiling godot-cpp/src/core/error_macros.cpp ...")
        s.feed("Building for architecture x86_64 on platform linux")
        self.assertEqual(s.errors, {})

    def test_a_green_report_lists_warnings_once(self) -> None:
        s = ci_build.Summary()
        for _ in range(3):
            s.feed("src/a.cpp:1: warning: unused variable")
        report = s.report(0, 2.0, Path("build.log"))
        self.assertEqual(sum("unused variable" in r for r in report), 1)
        self.assertFalse(any("FAILED" in r for r in report))


class RunTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_a_failure_prints_the_error_and_keeps_the_whole_log(self) -> None:
        log = self.tmp / "logs" / "build.log"
        body = (
            "import sys\nfor i in range(5000): print('Compiling f%d.cpp ...' % i)\n"
            "print('a.cpp:3: error: nope')\nsys.exit(3)"
        )
        code, out = run_script(body, log)
        self.assertEqual(code, 3)
        self.assertIn("::error::a.cpp:3: error: nope", out)
        self.assertLess(out.count("\n"), 150, "a failing step stays short")
        self.assertEqual(log.read_text(encoding="utf-8").count("Compiling"), 5000)

    def test_a_scons_cache_gets_cache_debug_and_a_usage_list(self) -> None:
        cache = self.tmp / "cache"
        body = "import os\nprint(os.environ['SCONSFLAGS'])\nprint('CachePush(x):  pushing to abc123')"
        code, out = run_script(body, self.tmp / "b.log", {"SCONS_CACHE": str(cache), "SCONSFLAGS": "-k"})
        self.assertEqual(code, 0)
        self.assertIn("-k --cache-debug=-", out)
        self.assertEqual(ci_build.used_list_path(cache.resolve()).read_text(encoding="utf-8"), "abc123\n")

    def test_a_missing_program_fails_cleanly(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = ci_build.run_quiet(["definitely-not-a-program-xyz"], self.tmp / "b.log")
        self.assertEqual(code, 127)
        self.assertIn("::error::Could not start", out.getvalue())


class PruneTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.cache = self.tmp / ".scons-cache" / "plug_linux"
        for name in ("aa11", "aa22", "bb33"):
            d = self.cache / name[:2].upper()
            d.mkdir(parents=True, exist_ok=True)
            (d / name).write_bytes(b"x" * 10)
        (self.cache / "config").write_text("{}", encoding="utf-8")

    def test_only_the_files_a_build_used_survive(self) -> None:
        ci_build.record_used(self.cache, ["aa11"])
        ci_build.record_used(self.cache, ["bb33"])  # a second build of the same job
        self.assertEqual(ci_build.prune_cache(self.cache), (2, 20, 1, 10))
        left = sorted(p.name for p in self.cache.rglob("*") if p.is_file())
        self.assertEqual(left, ["aa11", "bb33", "config"])

    def test_without_a_usage_list_nothing_is_removed(self) -> None:
        self.assertEqual(ci_build.prune_cache(self.cache), (0, 0, 0, 0))
        ci_build.used_list_path(self.cache).write_text("\n", encoding="utf-8")
        self.assertEqual(ci_build.prune_cache(self.cache), (0, 0, 0, 0))
        self.assertEqual(len([p for p in self.cache.rglob("*") if p.is_file()]), 4)

    def test_the_usage_list_lives_outside_the_saved_folder(self) -> None:
        self.assertNotIn(self.cache, ci_build.used_list_path(self.cache).parents)

    def test_emptied_subfolders_go(self) -> None:
        ci_build.record_used(self.cache, ["bb33"])
        ci_build.prune_cache(self.cache)
        self.assertFalse((self.cache / "AA").exists())


class CommandTest(unittest.TestCase):
    def ns(self, **kw: str) -> argparse.Namespace:
        base = {"target": "template_release", "platform": "linux", "arch": "x86_64", "lto": "none", "threads": ""}
        base.update(kw)
        return argparse.Namespace(**base)

    def test_scons_arguments(self) -> None:
        cmd = ci_build.scons_command(self.ns(lto="auto"))
        self.assertEqual(cmd[1:3], ["-m", "SCons"])
        self.assertEqual(
            cmd[3:], ["target=template_release", "platform=linux", "arch=x86_64", "precision=single", "lto=auto"]
        )

    def test_threads_only_for_web(self) -> None:
        self.assertIn("threads=no", ci_build.scons_command(self.ns(platform="web", arch="wasm32", threads="no")))
        self.assertNotIn("threads=no", ci_build.scons_command(self.ns(threads="no")))

    def test_windows_extras_are_removed(self) -> None:
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        (tmp / "windows").mkdir()
        for n in ("p.dll", "p.lib", "p.exp", "p.PDB"):
            (tmp / "windows" / n).write_bytes(b"")
        ci_build.remove_windows_extras(tmp)
        self.assertEqual([p.name for p in (tmp / "windows").iterdir()], ["p.dll"])

    def test_run_needs_a_command(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ci_build.main(["run", "--"]), 2)


if __name__ == "__main__":
    unittest.main()
