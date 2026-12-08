"""GUT follows Godot: the table, the runner's refusal text and installing a release (offline)."""

from __future__ import annotations

import io
import tempfile
import unittest
import zipfile
from pathlib import Path

import tools.gut_versions as gv


def gut_zip(version: str, top: str = "Gut-x", extra: dict[str, str] | None = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(f"{top}/addons/gut/plugin.cfg", f'[plugin]\nname="Gut"\nversion="{version}"\n')
        z.writestr(f"{top}/addons/gut/gut.gd", "extends Node\n")
        z.writestr(f"{top}/README.md", "not part of the addon\n")
        z.writestr(f"{top}/addons/other/x.gd", "not GUT\n")
        for name, text in (extra or {}).items():
            z.writestr(name, text)
    return buf.getvalue()


class TableTest(unittest.TestCase):
    def test_each_godot_gets_a_gut_that_runs_on_it(self) -> None:
        for godot, gut in gv.GUT_FOR_GODOT.items():
            self.assertIn(gut, gv.GODOT_FOR_GUT, gut)
            self.assertIn(godot, gv.GODOT_FOR_GUT[gut], f"{gut} is installed for {godot} but not measured there")
            self.assertIn(gut, gv.GUT_TAGS, gut)

    def test_measured_rows(self) -> None:
        self.assertEqual(gv.gut_for_godot("4.5.2.stable.official"), "9.5.0")
        self.assertEqual(gv.gut_for_godot("4.6"), "9.6.1")
        self.assertEqual(gv.gut_for_godot("4.7.2"), "9.7.1")
        self.assertTrue(gv.gut_runs_on("9.6.1", "4.7.2.stable"))
        self.assertFalse(gv.gut_runs_on("9.7.1", "4.6.3.stable"))
        self.assertFalse(gv.gut_runs_on("9.5.0", "4.6"))

    def test_older_than_the_harness_and_unreadable_versions(self) -> None:
        self.assertIsNone(gv.gut_for_godot("4.4.1"))
        self.assertIsNone(gv.gut_for_godot("garbage"))
        self.assertFalse(gv.gut_runs_on("9.7.1", "4.4"))

    def test_a_godot_newer_than_the_table_takes_the_newest_gut(self) -> None:
        self.assertEqual(gv.gut_for_godot("4.99"), gv.GUT_FOR_GODOT["4.8"])  # the newest row
        self.assertTrue(gv.gut_runs_on(gv.gut_for_godot("4.99") or "", "4.99"))
        self.assertFalse(gv.gut_runs_on("9.5.0", "4.99"))


class ProjectTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.project = Path(self._tmp.name)
        (self.project / "addons" / "gut").mkdir(parents=True)
        (self.project / "addons" / "gut" / "plugin.cfg").write_text('[plugin]\nversion="9.7.1"\n')
        (self.project / "addons" / "gut" / "old_only.gd").write_text("")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_mismatch_names_the_command_that_fixes_it(self) -> None:
        msg = gv.mismatch_message("4.5.2.stable.official.6ce3de25a", self.project)
        self.assertEqual(
            msg,
            "GUT 9.7.1 (test_project/addons/gut) does not run on Godot 4.5.2.stable.official.6ce3de25a: install "
            "GUT 9.5.0, the release for Godot 4.5, with: python setup.py install-gut --godot 4.5",
        )
        self.assertIsNone(gv.mismatch_message("4.7.2.stable", self.project))
        self.assertIsNone(gv.mismatch_message("not a version", self.project))
        old = gv.mismatch_message("4.4.1.stable", self.project) or ""
        self.assertIn("older than the test harness supports (Godot 4.5 or newer", old)

    def test_check_without_gut_says_so_and_names_the_fix(self) -> None:
        import contextlib
        import io
        from unittest import mock

        empty = self.project / "elsewhere"
        empty.mkdir()
        out = io.StringIO()
        with mock.patch.object(gv, "PROJECT", empty), contextlib.redirect_stdout(out):
            code = gv.main(["--check", "--godot", "4.7"])
        self.assertEqual(code, 1, "no GUT: the tests cannot run")
        self.assertNotIn("None", out.getvalue())
        self.assertIn("python setup.py install-gut", out.getvalue())

    def test_install_replaces_the_whole_folder_with_the_release(self) -> None:
        gv.install_gut("9.5.0", self.project, gut_zip("9.5.0"))
        gut = self.project / "addons" / "gut"
        self.assertEqual(gv.installed_gut(self.project), "9.5.0")
        self.assertTrue((gut / "gut.gd").is_file())
        self.assertFalse((gut / "old_only.gd").exists(), "files of the old release are gone")
        self.assertFalse((self.project / "addons" / "other").exists(), "only addons/gut is taken")
        self.assertEqual(sorted(p.name for p in (self.project / "addons").iterdir()), ["gut"], "no temp folder left")

    def test_a_wrong_or_unsafe_archive_changes_nothing(self) -> None:
        for archive in (gut_zip("9.6.1"), gut_zip("9.5.0", extra={"../evil.gd": "x"})):
            with self.assertRaises(ValueError):
                gv.install_gut("9.5.0", self.project, archive)
            self.assertEqual(gv.installed_gut(self.project), "9.7.1")
            self.assertTrue((self.project / "addons" / "gut" / "old_only.gd").is_file())
        self.assertFalse((self.project.parent / "evil.gd").exists())

    def test_ensure_is_a_no_op_when_the_installed_gut_runs(self) -> None:
        self.assertEqual(gv.ensure_gut_for("4.8", self.project), 0)
        self.assertEqual(gv.installed_gut(self.project), "9.7.1")

    def test_retarget_note(self) -> None:
        self.assertIsNone(gv.retarget_note("4.7", self.project))
        self.assertIn("install-gut --godot 4.5", gv.retarget_note("4.5", self.project) or "")
        self.assertIn("needs Godot 4.5 or newer", gv.retarget_note("4.3", self.project) or "")


if __name__ == "__main__":
    unittest.main()
