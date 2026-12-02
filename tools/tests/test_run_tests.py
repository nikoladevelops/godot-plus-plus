"""The test runner's pure parts: verdicts, JUnit parsing, leak and script-error
patterns, partial output decoding and the --changed-only narrowing."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import run_tests

JUNIT = """<?xml version="1.0" encoding="UTF-8"?>
<testsuites><testsuite name="x">
  <testcase name="test_ok"/>
  <testcase name="test_bad"><failure message="m">expected 1 got 2</failure></testcase>
  <testcase name="test_param"><failure>params[0] a</failure><failure>params[1]   b</failure></testcase>
</testsuite></testsuites>"""


class ClassifyTest(unittest.TestCase):
    ok = (3, 0, [])

    def test_every_verdict(self) -> None:
        c = run_tests.classify
        self.assertEqual(c(None, 0, [], []), "CRASH", "no report is never a pass")
        self.assertEqual(c(self.ok, 0, [], []), "PASS")
        self.assertEqual(c((3, 1, [("t", "m")]), 0, [], []), "FAIL")
        self.assertEqual(c(self.ok, 1, [], []), "FAIL", "a non-zero exit fails even with green asserts")
        self.assertEqual(c((0, 0, []), 0, [], []), "EMPTY")
        self.assertEqual(c(self.ok, 0, ["Leaked instance: X"], []), "LEAK")
        self.assertEqual(c(self.ok, 0, [], ["SCRIPT ERROR: x"]), "SCRIPT")
        self.assertEqual(c((3, 1, []), 0, ["leak"], ["script"]), "FAIL", "a failure is reported first")


class JunitTest(unittest.TestCase):
    def parse(self, text: str) -> tuple[int, int, list[tuple[str, str]]] | None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "r.xml")
            path.write_text(text, encoding="utf-8")
            return run_tests.parse_junit(str(path))

    def test_counts_and_joins_parameterized_failures(self) -> None:
        report = self.parse(JUNIT)
        assert report is not None
        tests, failures, details = report
        self.assertEqual((tests, failures), (3, 2))
        self.assertEqual(details[0], ("test_bad", "expected 1 got 2"))
        self.assertEqual(details[1], ("test_param", "params[0] a | params[1] b"), "whitespace collapsed, joined")

    def test_missing_or_broken_report_is_none(self) -> None:
        self.assertIsNone(run_tests.parse_junit("/no/such/file.xml"))
        self.assertIsNone(self.parse("<testsuites><unclosed>"))

    def test_failure_text_is_clipped_unless_full(self) -> None:
        long = JUNIT.replace("expected 1 got 2", "x" * 1000)
        report = self.parse(long)
        assert report is not None
        self.assertEqual(len(report[2][0][1]), 400)
        with mock.patch.object(run_tests, "detail_limit", None):
            report = self.parse(long)
        assert report is not None
        self.assertEqual(len(report[2][0][1]), 1000)


class PatternsTest(unittest.TestCase):
    def test_godot_exit_report_lines_are_leaks(self) -> None:
        for line in (
            "WARNING: ObjectDB instances leaked at exit (run with --verbose for details).",
            "Leaked instance: Node2D:123",
            "ERROR: 3 RID allocations of type 'X' were leaked at exit.",
            "WARNING: 2 resources still in use at exit.",
            "Orphan StringName: foo",
        ):
            self.assertTrue(any(p.search(line) for p in run_tests.LEAK_PATTERNS), line)
        self.assertFalse(any(p.search("All tests passed") for p in run_tests.LEAK_PATTERNS))

    def test_script_and_registration_errors_are_red(self) -> None:
        for line in (
            "SCRIPT ERROR: Parse Error: x",
            'Failed to load script "res://a.gd"',
            "ERROR: at godot-cpp/src/core/class_db.cpp:123",
        ):
            self.assertTrue(any(p.search(line) for p in run_tests.SCRIPT_ERROR_PATTERNS), line)


class AsTextTest(unittest.TestCase):
    def test_mixed_partial_output(self) -> None:
        self.assertEqual(
            run_tests._as_text(b"ab\xff") + run_tests._as_text("cd") + run_tests._as_text(None),  # pyright: ignore[reportPrivateUsage]
            "ab�cd",
        )


class ChangedOnlyTest(unittest.TestCase):
    tests = ["tests/test_item_data.gd", "tests/test_inventory.gd", "tests/test_other.gd"]

    def narrow(self, changed: set[str]) -> list[str]:
        with mock.patch.object(run_tests, "changed_files", return_value=changed), mock.patch("builtins.print"):
            return run_tests.filter_changed(self.tests)

    def test_a_source_runs_the_tests_named_after_it(self) -> None:
        self.assertEqual(self.narrow({"src/item_data.cpp"}), ["tests/test_item_data.gd"])

    def test_a_changed_test_runs(self) -> None:
        self.assertEqual(self.narrow({"test_project/tests/test_other.gd"}), ["tests/test_other.gd"])

    def test_shared_code_or_nothing_changed_runs_everything(self) -> None:
        self.assertEqual(self.narrow({"src/register_types.cpp"}), self.tests)
        self.assertEqual(self.narrow(set()), self.tests)


if __name__ == "__main__":
    unittest.main()


class MacStringNameTest(unittest.TestCase):
    LINE = "Orphan StringName: Mesh (static: 0, total: 2)"

    def leaks(self, platform: str, env: dict[str, str]) -> bool:
        return any(p.search(self.LINE) for p in run_tests.leak_patterns(platform, env))

    def test_only_macos_skips_orphan_stringnames_and_strict_mode_restores_them(self) -> None:
        self.assertTrue(self.leaks("linux", {}))
        self.assertTrue(self.leaks("win32", {}))
        self.assertFalse(self.leaks("darwin", {}))
        self.assertTrue(self.leaks("darwin", {"GODOTPP_STRICT_STRINGNAMES": "1"}))

    def test_real_leaks_stay_red_on_macos(self) -> None:
        for line in (
            "WARNING: ObjectDB instances leaked at exit (run with --verbose for details).",
            "Leaked instance: Node2D:123",
            "ERROR: 1 RID allocations of type 'N10GodotArea2DE' were leaked at exit.",
            "ERROR: 1 resources still in use at exit.",
        ):
            self.assertTrue(any(p.search(line) for p in run_tests.leak_patterns("darwin", {})), line)


class LibraryFindTest(unittest.TestCase):
    def test_a_macos_framework_binary_counts_as_a_built_library(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            framework = Path(tmp, "macos", "libplugin_name.macos.template_debug.single.framework")
            framework.mkdir(parents=True)
            (framework / "Info.plist").write_text("<plist/>", encoding="utf-8")
            self.assertEqual(run_tests.newest_library_mtime(tmp), 0.0, "a plist alone is no library")
            (framework / "libplugin_name.macos.template_debug.single").write_bytes(b"\xcf\xfa\xed\xfe")
            self.assertGreater(run_tests.newest_library_mtime(tmp), 0.0)

    def test_so_dll_and_dylib_count_and_other_files_do_not(self) -> None:
        for name in ("lib.so", "lib.dll", "lib.dylib"):
            with tempfile.TemporaryDirectory() as tmp:
                Path(tmp, name).write_bytes(b"x")
                self.assertGreater(run_tests.newest_library_mtime(tmp), 0.0, name)
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, ".build_stamp").write_text("x", encoding="utf-8")
            Path(tmp, "README").write_text("x", encoding="utf-8")
            self.assertEqual(run_tests.newest_library_mtime(tmp), 0.0)
