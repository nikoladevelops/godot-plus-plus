"""THE tool version table (tools/godot_versions.py): one row per Godot version, read by
every tool and workflow, and the README table generated from it."""

from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tools import apple_helpers, build, doctor, godot_versions, gut_versions
from tools.tests.helpers import ROOT


class TableTest(unittest.TestCase):
    def test_rows_are_ordered_unique_and_complete(self) -> None:
        keys = [godot_versions.major_minor(r.godot) or (0, 0) for r in godot_versions.ROWS]
        self.assertEqual(keys, sorted(set(keys)), "one row per Godot minor, oldest first")
        for row in godot_versions.ROWS:
            for field, value in godot_versions.as_dict(row).items():
                self.assertTrue(value, f"{row.godot}: {field} is empty")
            self.assertRegex(row.android_ndk, r"^\d+\.\d+\.\d+$")
            self.assertRegex(row.android_ndk_release, r"^r\d+[a-z]?$")
            self.assertTrue(row.android_ndk.startswith(row.android_ndk_release[1:3] + "."), row)

    def test_the_target_godot_has_a_row(self) -> None:
        from tools.config_manager import config

        self.assertIsNotNone(godot_versions.exact_row(config.getGodotVersion()), "add your target's row")

    def test_newer_godot_takes_the_newest_row_but_no_emscripten(self) -> None:
        newest = godot_versions.ROWS[-1]
        self.assertEqual(godot_versions.row_for("4.99"), newest)
        self.assertIsNone(godot_versions.exact_row("4.99"))
        self.assertIsNone(godot_versions.row_for("4.1"))
        self.assertIsNone(godot_versions.row_for("garbage"))
        self.assertEqual(godot_versions.row_for("4.7.2-stable").godot, "4.7")  # pyright: ignore[reportOptionalMemberAccess]

    def test_every_tool_reads_the_table(self) -> None:
        for row in godot_versions.ROWS:
            self.assertEqual(build.required_emscripten(row.godot), row.emscripten)
            self.assertEqual(gut_versions.gut_for_godot(row.godot), row.gut)
            self.assertTrue(gut_versions.gut_runs_on(row.gut, row.godot), f"GUT {row.gut} not measured on {row.godot}")
            self.assertEqual(apple_helpers.apple_min_versions(row.godot), (row.macos_min, row.ios_min))
            self.assertEqual(doctor.android_ndk_version(row.godot), row.android_ndk)

    def test_android_builds_pass_the_ndk_of_the_target_godot(self) -> None:
        from tools import scons_helpers

        seen: list[list[str]] = []

        def fake_popen(args: list[str], cwd: str, timeout: int | None = None) -> tuple[int, str, str]:
            seen.append(args)
            return 1, "", ""

        with (
            mock.patch.object(scons_helpers, "_stream_popen", fake_popen),
            mock.patch.object(scons_helpers.config, "getGodotVersion", return_value="4.5"),
            mock.patch.object(scons_helpers, "bindings_need_regeneration", return_value=False),
            redirect_stdout(io.StringIO()),
        ):
            scons_helpers.run_scons_build("template_debug", platform="android", arch="arm64")
            scons_helpers.run_scons_build("template_debug", platform="web", arch="wasm32")
        self.assertIn("ndk_version=28.1.13356709", seen[0])
        self.assertFalse(any(a.startswith("ndk_version=") for a in seen[1]))


class CliTest(unittest.TestCase):
    def run_cli(self, *args: str) -> str:
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(godot_versions.main(list(args)), 0)
        return out.getvalue()

    def test_github_output_writes_every_field_and_the_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out"
            with mock.patch.dict(os.environ, {"GITHUB_OUTPUT": str(path)}):
                self.run_cli("--godot", "4.8", "--github-output")
            lines = dict(line.split("=", 1) for line in path.read_text(encoding="utf-8").splitlines())
        self.assertEqual(lines["emscripten"], "6.0.12")
        self.assertEqual(lines["android_ndk_release"], "r29")
        self.assertEqual(json.loads(lines["json"])["jdk"], "17")

    def test_a_godot_past_the_table_gets_no_emscripten(self) -> None:
        values = json.loads(self.run_cli("--godot", "4.99", "--json"))
        self.assertEqual(values["emscripten"], "")
        self.assertEqual(values["android_ndk"], godot_versions.ROWS[-1].android_ndk)

    def test_the_readme_table_is_generated_from_the_rows(self) -> None:
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        if godot_versions.README_START not in text:
            self.skipTest("README.md is your own (no generated version table in it)")
        self.assertEqual(godot_versions.readme_text(text), text, "run: python setup.py versions --readme")
        for row in godot_versions.ROWS:
            self.assertIn(f"| {row.godot} | {row.emscripten} |", text)
        with self.assertRaises(ValueError):
            godot_versions.readme_text("no markers")


if __name__ == "__main__":
    unittest.main()


class TargetCommandTest(unittest.TestCase):
    def test_an_unknown_target_is_refused_without_changing_anything(self) -> None:
        import contextlib
        import io

        from tools import change_godot_target_version as target
        from tools.config_manager import config

        before = config.getGodotVersion()
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(target.set_target("3.9"), 1)
        self.assertIn("has no Godot 3.9 API", err.getvalue())
        self.assertEqual(config.getGodotVersion(), before)

    def test_setup_offers_the_target_command(self) -> None:
        text = (ROOT / "setup.py").read_text(encoding="utf-8")
        self.assertIn('"target": (', text)
        self.assertIn("change_godot_target_version.py", text)
