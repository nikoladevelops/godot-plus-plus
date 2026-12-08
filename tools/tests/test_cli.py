"""setup.py's command line: help, unknown commands, non-interactive mode."""

from __future__ import annotations

import os
import unittest
from unittest import mock

from tools.tests.helpers import run_setup


class CliTest(unittest.TestCase):
    def test_help_lists_every_command(self) -> None:
        out = run_setup("--help").stdout
        for command in (
            "build",
            "build-web",
            "build-debug",
            "test",
            "self-test",
            "check",
            "probe",
            "export-web",
            "serve-web",
            "easy-setup",
            "update-template",
            "check-binary",
            "link-godot",
            "docs",
        ):
            self.assertIn(f"  {command} ", out, command)

    def test_unknown_command_exits_2_and_shows_help(self) -> None:
        r = run_setup("no-such-command")
        self.assertEqual(r.returncode, 2)
        self.assertIn("Unknown command 'no-such-command'", r.stdout)
        self.assertIn("Usage:", r.stdout)

    def test_build_rejects_threads_outside_web(self) -> None:
        r = run_setup("build", "--platform", "linux", "--threads", "no")
        self.assertEqual(r.returncode, 2)
        self.assertIn("--threads only applies to web builds", r.stdout)


class NonInteractiveTest(unittest.TestCase):
    def test_env_flag_and_ci_make_prompts_return_at_once(self) -> None:
        from tools.file_utils import is_non_interactive, safe_input

        for env in ({"GODOTPP_NONINTERACTIVE": "1"}, {"CI": "true"}):
            with mock.patch.dict(os.environ, env, clear=False):
                self.assertTrue(is_non_interactive(), env)
                self.assertIsNone(safe_input("never blocks: "), env)

    def test_flag_off_with_a_terminal_is_interactive(self) -> None:
        from tools import file_utils

        with (
            mock.patch.dict(os.environ, {"GODOTPP_NONINTERACTIVE": "0", "CI": ""}),
            mock.patch.object(file_utils.sys.stdin, "isatty", return_value=True),
        ):
            self.assertFalse(file_utils.is_non_interactive())


class PythonVersionTest(unittest.TestCase):
    """The tools support Python 3.10+: no file may use newer syntax (a formatter
    targeting a newer Python once rewrote `except (A, B):` into 3.14-only syntax)."""

    def test_every_tool_parses_with_the_python_3_10_grammar(self) -> None:
        import ast

        from tools.tests.helpers import ROOT

        files = [
            *ROOT.glob("tools/**/*.py"),
            *ROOT.glob(".github/scripts/*.py"),
            ROOT / "setup.py",
            ROOT / "SConstruct",
        ]
        self.assertGreater(len(files), 40)
        for path in files:
            try:
                ast.parse(path.read_text(encoding="utf-8"), filename=str(path), feature_version=(3, 10))
            except SyntaxError as e:
                self.fail(f"{path.relative_to(ROOT)}:{e.lineno}: {e.msg}")


if __name__ == "__main__":
    unittest.main()


class PipedOutputOrderTest(unittest.TestCase):
    def test_lines_printed_before_a_tool_stay_before_its_output(self) -> None:
        # A pipe (CI logs, agents) block-buffers Python's stdout: a header printed
        # before a tool ran came out after the tool's own output.
        import subprocess
        import sys

        from tools.tests.helpers import ROOT

        code = (
            "from tools.scons_helpers import run_tool_script\n"
            "print('HEADER-BEFORE-TOOL')\n"
            "run_tool_script('format_code.py', ['--help'])\n"
        )
        out = subprocess.run(
            [sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60, check=True
        ).stdout
        self.assertIn("HEADER-BEFORE-TOOL", out)
        self.assertIn("usage:", out)
        self.assertLess(out.index("HEADER-BEFORE-TOOL"), out.index("usage:"), out)
