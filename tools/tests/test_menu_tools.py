"""Every entry of the `python setup.py` menu, driven end to end the way a person
uses it: the real menu in a throwaway copy of the template, answers fed one line
per prompt (GODOTPP_INTERACTIVE=1), a fake SCons that records what it was asked.
Every setting a tool changes is changed back by the same tool (reversible), and
config.json stays well-formed JSON with the shipped keys and types after each step."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools.tests.helpers import ROOT

FAKE_SCONS = """import sys, pathlib
log = pathlib.Path(__file__).with_name("scons.log")
with log.open("a", encoding="utf-8") as f:
    f.write(" ".join(sys.argv[1:]) + "\\n")
"""

FAKE_GODOT = """#!/bin/sh
echo "4.6.3.stable.official.abc123"
"""

IGNORE = shutil.ignore_patterns(
    ".git",
    "godot-cpp",
    ".godot",
    "bin",
    "*.os",
    "*.o",
    "*.obj",
    ".scons_cache",
    "releases",
    "__pycache__",
    "compile_commands.json",
    ".godot-bin",
    "test_results",
    ".template_backup",
    "config.local.json",
    "*.dblite",
)


class MenuSandbox:
    """A copy of the template with its own config, a fake SCons and the godot-cpp
    files the tools read (API files, android.py), never the real build."""

    def __init__(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="godotpp-menu-"))
        self.root = self.tmp / "project"
        shutil.copytree(ROOT, self.root, ignore=IGNORE)
        cpp = self.root / "godot-cpp"
        shutil.copytree(ROOT / "godot-cpp" / "gdextension", cpp / "gdextension")
        (cpp / "tools").mkdir()
        shutil.copy2(ROOT / "godot-cpp" / "tools" / "android.py", cpp / "tools" / "android.py")
        (cpp / "SConstruct").write_text("# sandbox\n", encoding="utf-8")
        shipped = json.loads((ROOT / "tools" / "config.json").read_text(encoding="utf-8"))
        (self.root / "tools" / "config.json").write_text(json.dumps(shipped, indent=2) + "\n", encoding="utf-8")
        self.fake_scons = self.tmp / "fake_scons.py"
        self.fake_scons.write_text(FAKE_SCONS, encoding="utf-8")
        self.scons_log = self.tmp / "scons.log"

    def menu(self, *answers: str) -> str:
        """Runs `python setup.py` (the menu) answering one prompt per line."""
        env = dict(os.environ)
        env.pop("GODOTPP_NONINTERACTIVE", None)
        env.pop("CI", None)
        env.update(
            GODOTPP_INTERACTIVE="1", GODOTPP_SCONS=f'"{sys.executable}" "{self.fake_scons}"', PYTHONIOENCODING="utf-8"
        )
        proc = subprocess.run(
            [sys.executable, "setup.py"],
            cwd=self.root,
            input="\n".join(answers) + "\n",
            capture_output=True,
            text=True,
            env=env,
            timeout=180,
            encoding="utf-8",
        )
        out = proc.stdout + proc.stderr
        assert "Traceback" not in out, out[-3000:]
        assert proc.returncode == 0, out[-3000:]
        return out

    def config(self) -> dict[str, object]:
        """The settings as the tools read them: config.json, then this machine's config.local.json."""
        data = json.loads((self.root / "tools" / "config.json").read_text(encoding="utf-8"))
        local = self.root / "tools" / "config.local.json"
        if local.exists():
            data.update(json.loads(local.read_text(encoding="utf-8")))
        return data

    def scons_calls(self) -> list[str]:
        return self.scons_log.read_text(encoding="utf-8").splitlines() if self.scons_log.exists() else []

    def close(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)


class MenuTest(unittest.TestCase):
    box: MenuSandbox
    shipped: dict[str, object]

    @classmethod
    def setUpClass(cls) -> None:
        cls.box = MenuSandbox()
        cls.shipped = cls.box.config()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.box.close()

    def setUp(self) -> None:
        if self.box.scons_log.exists():
            self.box.scons_log.unlink()

    def tearDown(self) -> None:
        # Well-formed after every step: 2-space JSON, a final newline, the shipped keys and types.
        path = self.box.root / "tools" / "config.json"
        text = path.read_text(encoding="utf-8")
        data = json.loads(text)
        self.assertEqual(text, json.dumps(data, indent=2) + "\n", "config.json keeps its format")
        self.assertEqual(list(data), list(self.shipped), "the same keys, in the shipped order")
        for key, value in data.items():
            self.assertIs(type(value), type(self.shipped[key]), key)

    # ---------------------------------------------------------- [3] build settings

    def test_lto_mode_set_and_back(self) -> None:
        self.box.menu("3", "7", "4", "", "q", "q")
        self.assertEqual(self.box.config()["ltoMode"], "full")
        self.box.menu("3", "7", "1", "", "q", "q")
        self.assertEqual(self.box.config()["ltoMode"], "none")

    def test_debug_symbols_on_and_off(self) -> None:
        self.box.menu("3", "9", "y", "", "q", "q")
        self.assertEqual(self.box.config()["debugSymbols"], "yes")
        self.box.menu("3", "9", "n", "", "q", "q")
        self.assertEqual(self.box.config()["debugSymbols"], "no")

    def test_editor_target_release_and_back(self) -> None:
        self.box.menu("3", "8", "2", "", "q", "q")
        self.assertEqual(self.box.config()["editorTargetMode"], "release")
        self.box.menu("3", "8", "1", "", "q", "q")
        self.assertEqual(self.box.config()["editorTargetMode"], "debug")

    def test_build_profile_selected_then_none_cleans_each_time(self) -> None:
        self.box.menu("3", "5", "1", "", "q", "q")
        self.assertNotEqual(self.box.config()["selectedBuildProfile"], "none")
        self.box.menu("3", "5", "0", "", "q", "q")
        self.assertEqual(self.box.config()["selectedBuildProfile"], "none")
        self.assertEqual(self.box.scons_calls(), ["-c", "-c"], "a profile change cleans the old objects")

    def test_debug_and_release_builds_reach_scons(self) -> None:
        self.box.menu("3", "1", "", "q", "q")
        self.box.menu("3", "2", "", "q", "q")
        debug, release = self.box.scons_calls()
        self.assertIn("target=template_debug", debug)
        self.assertIn("target=template_release", release)
        self.assertIn("api_version=", debug)

    def test_another_platform_without_its_sdk_never_starts_scons(self) -> None:
        out = self.box.menu("3", "3", "macos", "n", "n", "", "q", "q")
        if sys.platform != "darwin":
            self.assertIn("Cannot build for macos here", out)
            self.assertEqual(self.box.scons_calls(), [])

    def test_clean_removes_the_build_folders(self) -> None:
        (self.box.root / "bin" / "linux").mkdir(parents=True)
        self.box.menu("3", "10", "", "", "q", "q")
        self.assertFalse((self.box.root / "bin").exists())
        self.assertEqual(self.box.scons_calls(), ["-c"])

    # ---------------------------------------------------------- [1] Godot settings

    def test_target_version_changes_the_api_and_manifest_and_back(self) -> None:
        manifest = self.box.root / "plugin_name.gdextension"
        self.box.menu("1", "1", "2", "", "q", "q")  # [2] = the second newest API
        cfg = self.box.config()
        self.assertEqual(cfg["godotVersion"], "4.6")
        self.assertTrue(str(cfg["extensionApiPath"]).endswith("extension_api-4-6.json"))
        self.assertTrue((self.box.root / str(cfg["extensionApiPath"])).is_file())
        self.assertIn('compatibility_minimum = "4.6"', manifest.read_text(encoding="utf-8"))
        self.box.menu("1", "1", "1", "", "q", "q")
        cfg = self.box.config()
        self.assertEqual(cfg["godotVersion"], "4.7")
        self.assertEqual(cfg["extensionApiPath"], self.shipped["extensionApiPath"])
        self.assertIn('compatibility_minimum = "4.7"', manifest.read_text(encoding="utf-8"))

    def test_project_folder_external_then_back_to_test_project(self) -> None:
        external = self.box.tmp / "my game"
        external.mkdir()
        (external / "project.godot").write_text("config_version=5\n", encoding="utf-8")
        self.box.menu("1", "4", "p", str(external), "", "q", "q")
        self.assertEqual(Path(str(self.box.config()["godotProjectFolder"])), external.resolve())
        self.box.menu("1", "4", "1", "", "q", "q")
        self.assertEqual(self.box.config()["godotProjectFolder"], "", "test_project is stored as '', never a path")

    def test_extra_project_folders_add_and_remove(self) -> None:
        extra = self.box.tmp / "other"
        extra.mkdir()
        self.box.menu("1", "5", "a", str(extra), "q", "q", "q")
        self.assertEqual(self.box.config()["extraProjectFolders"], [str(extra)])
        self.box.menu("1", "5", "r", "1", "q", "q", "q")
        self.assertEqual(self.box.config()["extraProjectFolders"], [])

    @unittest.skipIf(os.name == "nt", "the fake Godot is a shell script")
    def test_godot_path_added_validated_and_linked_for_debuggers(self) -> None:
        godot = self.box.tmp / "Godot_v4.6.3"
        godot.write_text(FAKE_GODOT, encoding="utf-8")
        godot.chmod(0o755)
        out = self.box.menu("1", "2", "p", str(godot), "", "q", "q", "q")
        self.assertIn("does not match target version '4.7'", out, "a version mismatch is pointed out")
        cfg = self.box.config()
        committed = (self.box.root / "tools" / "config.json").read_text(encoding="utf-8")
        self.assertNotIn(godot.name, committed, "this machine's Godot never enters the committed config")
        # The tool stores the resolved path (macOS: /var is a link to /private/var).
        self.assertEqual(Path(str(cfg["godotActivePath"])).resolve(), godot.resolve())
        saved = cfg["savedGodotPaths"]
        assert isinstance(saved, list)
        self.assertEqual([Path(e["path"]).resolve() for e in saved], [godot.resolve()])
        self.assertEqual([e["version"] for e in saved], ["4.6.3.stable.official.abc123"])
        for name in ("godot", "godot.exe"):
            self.assertEqual((self.box.root / ".godot-bin" / name).resolve(), godot.resolve(), name)
        self.box.menu("1", "2", "r", "1", "", "q", "q", "q")
        cfg = self.box.config()
        self.assertEqual((cfg["godotActivePath"], cfg["savedGodotPaths"]), ("", []))

    # ---------------------------------------------------------- [2] plugin, [4] workflow

    def test_rename_and_back(self) -> None:
        self.box.menu("2", "1", "space_rocks", "", "q", "q")
        self.assertEqual(self.box.config()["pluginName"], "space_rocks")
        self.assertTrue((self.box.root / "space_rocks.gdextension").is_file())
        self.assertTrue((self.box.root / "test_project" / "addons" / "space_rocks").is_dir())
        self.box.menu("2", "1", "plugin_name", "", "q", "q")
        self.assertEqual(self.box.config()["pluginName"], "plugin_name")
        self.assertTrue((self.box.root / "plugin_name.gdextension").is_file())
        self.assertFalse((self.box.root / "test_project" / "addons" / "space_rocks").exists())

    def test_hot_reload_on_and_off_keeps_config_and_manifest_in_step(self) -> None:
        manifest = self.box.root / "plugin_name.gdextension"
        self.box.menu("4", "1", "1", "", "q", "q")
        self.assertIs(self.box.config()["reloadable"], True)
        self.assertIn("reloadable = true", manifest.read_text(encoding="utf-8"))
        self.box.menu("4", "1", "2", "", "q", "q")
        self.assertIs(self.box.config()["reloadable"], False)
        self.assertIn("reloadable = false", manifest.read_text(encoding="utf-8"))

    def test_export_without_a_build_explains_and_exports_with_one(self) -> None:
        out = self.box.menu("4", "2", "", "", "q", "q")
        self.assertIn("Compile the plugin before packaging", out)
        lib = self.box.root / "bin" / "linux" / "libplugin_name.linux.template_release.x86_64.so"
        lib.parent.mkdir(parents=True)
        lib.write_bytes(b"\0")
        try:
            self.box.menu("4", "2", "", "", "q", "q")
            import zipfile

            with zipfile.ZipFile(self.box.root / "releases" / "plugin_name.zip") as z:
                manifest = z.read("addons/plugin_name/plugin_name.gdextension").decode()
                self.assertIn("reloadable = false", manifest, "a shipped plugin never hot reloads")
                self.assertIn("addons/plugin_name/bin/linux/" + lib.name, z.namelist())
        finally:
            shutil.rmtree(self.box.root / "bin", ignore_errors=True)
            shutil.rmtree(self.box.root / "releases", ignore_errors=True)

    def test_wizard_and_tutorials_and_bad_input_never_crash(self) -> None:
        self.box.menu("c", "q", "q")
        self.assertIn("youtube.com", self.box.menu("4", "6", "", "q", "q"))
        out = self.box.menu("9", "", "3", "99", "", "abc", "", "q", "q")
        self.assertIn("Invalid category selection", out)
        self.assertIn("Invalid choice", out)

    def test_help_of_every_command_answers_and_changes_nothing(self) -> None:
        import setup

        def tree() -> dict[str, bytes]:
            return {
                str(p.relative_to(self.box.root)): p.read_bytes()
                for p in self.box.root.rglob("*")
                if p.is_file() and "__pycache__" not in p.parts
            }

        before = tree()
        env = dict(os.environ, GODOTPP_NONINTERACTIVE="1", GODOTPP_SCONS=f'"{sys.executable}" "{self.box.fake_scons}"')
        for command in [*setup.CLI_COMMANDS, "check"]:
            proc = subprocess.run(
                [sys.executable, "setup.py", command, "--help"],
                cwd=self.box.root,
                env=env,
                capture_output=True,
                text=True,
                timeout=120,
                stdin=subprocess.DEVNULL,
            )
            self.assertEqual(proc.returncode, 0, f"{command} --help: {proc.stdout[-500:]}{proc.stderr[-500:]}")
            self.assertRegex(proc.stdout, r"(?i)usage|python setup\.py", f"{command} --help says how to use it")
        self.assertEqual(self.box.scons_calls(), [], "no --help starts a build")
        self.assertEqual(tree(), before, "no --help changes a file")

    def test_without_a_terminal_the_menu_points_at_the_commands(self) -> None:
        env = dict(os.environ, GODOTPP_NONINTERACTIVE="1")
        proc = subprocess.run(
            [sys.executable, "setup.py"],
            cwd=self.box.root,
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
            stdin=subprocess.DEVNULL,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn("python setup.py --help", proc.stdout)


if __name__ == "__main__":
    unittest.main()
