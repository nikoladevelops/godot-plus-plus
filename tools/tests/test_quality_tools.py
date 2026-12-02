"""The quality tools: sanitizer report collection, the portability checks
(std includes, non-ASCII literals) and the GUT suite lint rules."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import check_portability, lint_tests, run_sanitizer_tests


class SanitizerReportsTest(unittest.TestCase):
    def test_ubsan_reports_are_deduplicated_by_location(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "log.1").write_text(
                "src/a.cpp:12:5: runtime error: signed integer overflow\n    #0 0x1 in f() src/a.cpp:12\n",
                encoding="utf-8",
            )
            Path(tmp, "log.2").write_text("src/a.cpp:12:5: runtime error: signed integer overflow\n", encoding="utf-8")
            reports = run_sanitizer_tests.collect_reports("undefined", tmp)
        self.assertEqual(list(reports), ["src/a.cpp:12: signed integer overflow"])

    def test_asan_report_names_the_plugin_frame(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "log.7").write_text(
                "==7==ERROR: AddressSanitizer: heap-use-after-free on address 0x1\n"
                "    #0 0x1 in godot::Object::get() godot-cpp/x.cpp:1\n"
                "    #1 0x2 in ItemData::print_node_name() src/item_data.cpp:40\n",
                encoding="utf-8",
            )
            reports = run_sanitizer_tests.collect_reports("address", tmp)
        self.assertEqual(list(reports), ["heap-use-after-free at ItemData::print_node_name() src/item_data.cpp:40"])

    def test_clean_logs_report_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "log.1").write_text("all fine\n", encoding="utf-8")
            self.assertEqual(run_sanitizer_tests.collect_reports("address", tmp), {})


class PortabilityTest(unittest.TestCase):
    def check(self, files: dict[str, str]) -> list[str]:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp, "src")
            src.mkdir()
            for name, text in files.items():
                (src / name).write_text(text, encoding="utf-8")
            findings: list[str] = []
            with (
                mock.patch.object(check_portability, "SRC", str(src)),
                mock.patch.object(check_portability, "SEARCH", [str(src)]),
                mock.patch.object(check_portability, "REPO_ROOT", tmp),
            ):
                check_portability.check_includes(findings)
                check_portability.check_literals(findings)
            return findings

    def test_std_names_need_their_own_header(self) -> None:
        findings = self.check({"a.cpp": "std::vector<int> v; std::sort(v.begin(), v.end());\n"})
        self.assertEqual(len(findings), 2, findings)
        self.assertTrue(any("std::vector without #include <vector>" in f for f in findings))
        self.assertTrue(any("std::sort without #include <algorithm>" in f for f in findings))

    def test_a_header_included_by_the_file_counts(self) -> None:
        findings = self.check(
            {"util.hpp": "#include <vector>\n", "a.cpp": '#include "util.hpp"\nstd::vector<int> v;\n'}
        )
        self.assertEqual(findings, [])

    def test_non_ascii_literals_need_utf8(self) -> None:
        findings = self.check({"a.cpp": 'String a = "px/s²";\nString b = String::utf8("px/s²");\n'})
        self.assertEqual(len(findings), 1, findings)
        self.assertIn("a.cpp:1", findings[0])


class LintTest(unittest.TestCase):
    def lint(self, suite: str, listed: bool = True) -> list[str]:
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            tests = project / "tests"
            tests.mkdir()
            (tests / "test_x.gd").write_text(suite, encoding="utf-8")
            (tests / "README.md").write_text("- `test_x.gd` — x\n" if listed else "", encoding="utf-8")
            gut = project / "addons" / "gut"
            gut.mkdir(parents=True)
            (gut / "test.gd").write_text("func _fail(text):\n\tpass\nfunc _ready():\n\tpass\n", encoding="utf-8")
            with (
                mock.patch.object(lint_tests, "PROJECT", str(project)),
                mock.patch.object(lint_tests, "TESTS_DIR", str(tests)),
                mock.patch.object(lint_tests, "README", str(tests / "README.md")),
                mock.patch.object(lint_tests, "REPO_ROOT", tmp),
            ):
                return lint_tests.lint()

    def test_a_good_suite_is_clean(self) -> None:
        self.assertEqual(self.lint("extends ExtensionTest\n\nfunc test_a() -> void:\n\tawait idle(2)\n"), [])

    def test_each_rule(self) -> None:
        rules = {
            "R2": self.lint("extends GutTest\n"),
            "R3": self.lint("extends ExtensionTest\nfunc test_a():\n\tawait wait_physics_frames(2)\n"),
            "R6": self.lint("extends ExtensionTest\n", listed=False),
            "R7": self.lint('extends ExtensionTest\nfunc test_a():\n\tprint("debug")\n'),
            "R8": self.lint("extends ExtensionTest\nfunc _fail(t):\n\tpass\n"),
        }
        for rule, problems in rules.items():
            self.assertEqual([p.split()[0] for p in problems], [rule], f"{rule}: {problems}")


if __name__ == "__main__":
    unittest.main()
