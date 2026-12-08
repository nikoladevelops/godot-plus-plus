"""tools/export_test_project.py: the test project zip with the packaged addon in it."""

from __future__ import annotations

import shutil
import tempfile
import unittest
from unittest import mock
import zipfile
from pathlib import Path

from tools import export_test_project as etp

PROJECT_GODOT = """config_version=5

[application]

run/main_scene="res://main.tscn"

[editor_plugins]

enabled=PackedStringArray("res://addons/gut/plugin.cfg")

[rendering]

textures/x=1
"""


class ExportTestProjectTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.project = self.tmp / "test_project"
        self.write("project.godot", PROJECT_GODOT)
        self.write("main.tscn", '[ext_resource type="Script" path="res://main.gd" id="1"]\n')
        self.write("main.gd", "extends Node\n")
        self.write("tests/test_a.gd", "extends Node\n")
        self.write("addons/gut/plugin.cfg", "[plugin]\n")
        self.write("addons/plug/plug.gdextension", "local manifest\n")
        self.write("addons/plug/bin/linux/libplug.template_debug.so", "debug")
        self.write(".godot/imported/cache.bin", "cache")
        self.addon = self.tmp / "packaged" / "addons" / "plug"
        (self.addon / "bin" / "linux").mkdir(parents=True)
        (self.addon / "plug.gdextension").write_bytes(b"packaged manifest\n")
        (self.addon / "bin" / "linux" / "libplug.template_release.so").write_bytes(b"release")
        self.out = self.tmp / "out.zip"

    def write(self, rel: str, text: str) -> None:
        path = self.project / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))  # "\n" on every OS; CRLF has its own test

    def export(self, excludes: list[str]) -> tuple[list[str], dict[str, str]]:
        problems = etp.build(self.addon, self.out, self.project, excludes)
        if problems:
            return problems, {}
        with zipfile.ZipFile(self.out) as z:
            return [], {n: z.read(n).decode("utf-8", errors="replace") for n in z.namelist()}

    def test_the_packaged_addon_replaces_the_project_one_and_excludes_stay_out(self) -> None:
        problems, files = self.export(["tests/", "addons/gut/"])
        self.assertEqual(problems, [])
        self.assertEqual(files["test_project/addons/plug/plug.gdextension"], "packaged manifest\n")
        self.assertIn("test_project/addons/plug/bin/linux/libplug.template_release.so", files)
        self.assertNotIn("test_project/addons/plug/bin/linux/libplug.template_debug.so", files)
        self.assertFalse(any("/tests/" in n or "/addons/gut/" in n or "/.godot/" in n for n in files), files)
        self.assertIn("test_project/main.gd", files)
        self.assertTrue(all(n.startswith("test_project/") for n in files))

    def test_the_project_license_ships_and_a_placeholder_name_warns(self) -> None:
        self.write("LICENSE", "MIT License\n\nCopyright (c) 2026 Your Name\n")
        with mock.patch("builtins.print") as out:
            problems, files = self.export([])
        self.assertEqual(problems, [], "a placeholder never fails the export")
        own = "the project's own LICENSE wins over the repository's"
        self.assertIn("Your Name", files["test_project/LICENSE"], own)
        printed = "\n".join(str(c.args[0]) for c in out.call_args_list)
        self.assertIn('LICENSE still says "Your Name"', printed)

    def test_the_repository_never_ignores_the_project_license(self) -> None:
        # The zip holds git-tracked files only: an ignore rule for addon licenses once hid
        # test_project/LICENSE, so it never shipped.
        import subprocess

        from tools.tests.helpers import ROOT

        for rel in ("test_project/LICENSE", "test_project/addons/gut/LICENSE.md"):
            ignored = subprocess.run(["git", "check-ignore", "-q", rel], cwd=ROOT, check=False).returncode == 0
            self.assertFalse(ignored, f"{rel} is git-ignored, so the test project zip leaves it out")

    def test_an_excluded_editor_plugin_leaves_project_godot(self) -> None:
        _, files = self.export(["tests/", "addons/gut/"])
        text = files["test_project/project.godot"]
        self.assertNotIn("gut", text)
        self.assertNotIn("[editor_plugins]", text)
        self.assertIn('run/main_scene="res://main.tscn"', text)
        self.assertIn("[rendering]", text)

    def test_windows_line_endings_are_handled_and_kept(self) -> None:
        (self.project / "project.godot").write_bytes(PROJECT_GODOT.replace("\n", "\r\n").encode())
        problems, files = self.export(["tests/", "addons/gut/"])
        self.assertEqual(problems, [])
        text = files["test_project/project.godot"]
        self.assertNotIn("gut", text)
        self.assertNotIn("[editor_plugins]", text)
        self.assertIn('run/main_scene="res://main.tscn"\r\n', text)

    def test_a_shipped_editor_plugin_stays_enabled(self) -> None:
        _, files = self.export(["tests/"])
        self.assertIn('enabled=PackedStringArray("res://addons/gut/plugin.cfg")', files["test_project/project.godot"])

    def test_a_reference_into_an_excluded_path_fails_the_export(self) -> None:
        self.write("main.tscn", '[ext_resource type="Script" path="res://tests/test_a.gd" id="1"]\n')
        problems, _ = self.export(["tests/", "addons/gut/"])
        self.assertEqual(problems, ["main.tscn: res://tests/test_a.gd is not in the zip"])
        self.assertFalse(self.out.exists(), "nothing written on failure")

    def test_a_folder_without_a_manifest_is_refused(self) -> None:
        (self.addon / "plug.gdextension").unlink()
        problems, _ = self.export([])
        self.assertEqual(len(problems), 1)
        self.assertIn("no plug.gdextension", problems[0])

    def test_exclude_prefixes_match_whole_names(self) -> None:
        self.assertTrue(etp.is_excluded("tests/a.gd", ["tests/"]))
        self.assertFalse(etp.is_excluded("tests_meta/a.gd", ["tests/"]))
        self.assertTrue(etp.is_excluded(".gutconfig.json", [".gutconfig.json"]))
        self.assertFalse(etp.is_excluded("x/.gutconfig.json", [".gutconfig.json"]))

    def test_a_plugin_zip_is_taken_as_the_addon(self) -> None:
        plugin_zip = self.tmp / "plug.zip"
        with zipfile.ZipFile(plugin_zip, "w") as z:
            for f in self.addon.rglob("*"):
                if f.is_file():
                    z.write(f, "addons/plug/" + f.relative_to(self.addon).as_posix())
        code = etp.main(["--addon", str(plugin_zip), "--out", str(self.out), "--project", str(self.project)])
        self.assertEqual(code, 0)
        with zipfile.ZipFile(self.out) as z:
            self.assertEqual(z.read("test_project/addons/plug/plug.gdextension"), b"packaged manifest\n")

    def test_a_renamed_test_project_is_found_and_names_the_zip_folder(self) -> None:
        demo = self.tmp / "my_demo"
        self.project.rename(demo)
        (self.tmp / "godot-cpp").mkdir()
        (self.tmp / "godot-cpp" / "project.godot").write_bytes(b"")  # never a candidate
        with mock.patch("tools.paths.get_godot_project_dir", return_value=Path("/nonexistent/user/path")):
            self.assertEqual(etp.project_candidates(self.tmp), [demo.resolve()])
        self.project = demo
        problems, files = self.export(["tests/", "addons/gut/"])
        self.assertEqual(problems, [])
        self.assertTrue(files and all(n.startswith("my_demo/") for n in files), list(files)[:3])

    def test_the_configured_project_wins_and_one_outside_the_repository_is_ignored(self) -> None:
        other = self.tmp / "other"
        (other).mkdir()
        (other / "project.godot").write_bytes(b"")
        with mock.patch("tools.paths.get_godot_project_dir", return_value=other):
            self.assertEqual(etp.project_candidates(self.tmp)[0], other.resolve())
        outside = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, outside)
        (outside / "project.godot").write_bytes(b"")
        with mock.patch("tools.paths.get_godot_project_dir", return_value=outside):
            self.assertEqual(etp.project_candidates(self.tmp), [self.project.resolve(), other.resolve()])

    def test_the_same_inputs_give_the_same_bytes(self) -> None:
        self.export(["tests/"])
        first = self.out.read_bytes()
        self.export(["tests/"])
        self.assertEqual(first, self.out.read_bytes())


if __name__ == "__main__":
    unittest.main()
