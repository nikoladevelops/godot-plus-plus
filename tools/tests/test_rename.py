"""`python setup.py rename <name>` on a copy of the template: every place the
plugin name lives follows (root manifest, entry symbol, addon folder, config),
and bad names change nothing."""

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


def copy_template(dest: Path) -> None:
    """The parts renaming touches (no godot-cpp, no builds)."""
    shutil.copytree(ROOT / "tools", dest / "tools", ignore=shutil.ignore_patterns("__pycache__", "tests"))
    shutil.copytree(ROOT / "src", dest / "src", ignore=shutil.ignore_patterns("*.os", "*.o", "*.obj"))
    shutil.copy2(ROOT / "setup.py", dest / "setup.py")
    shutil.copy2(ROOT / "plugin_name.gdextension", dest / "plugin_name.gdextension")
    addon = dest / "test_project" / "addons" / "plugin_name"
    addon.mkdir(parents=True)
    shutil.copy2(ROOT / "plugin_name.gdextension", addon / "plugin_name.gdextension")
    (dest / "test_project" / "project.godot").write_text("config_version=5\n", encoding="utf-8")
    config = json.loads((ROOT / "tools/config.json").read_text(encoding="utf-8"))
    config.update(pluginName="plugin_name", godotProjectFolder="")
    (dest / "tools" / "config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")


class RenameTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        copy_template(self.root)

    def rename(self, name: str) -> subprocess.CompletedProcess[str]:
        env = dict(os.environ, GODOTPP_NONINTERACTIVE="1")
        return subprocess.run(
            [sys.executable, "setup.py", "rename", name],
            cwd=self.root,
            capture_output=True,
            text=True,
            timeout=120,
            env=env,
        )

    def test_every_place_follows_the_new_name(self) -> None:
        r = self.rename("My_Shiny_Plugin")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        manifest = self.root / "my_shiny_plugin.gdextension"
        self.assertTrue(manifest.exists(), "root manifest renamed (lowercase)")
        self.assertFalse((self.root / "plugin_name.gdextension").exists())
        self.assertIn('entry_symbol = "my_shiny_plugin_init"', manifest.read_text(encoding="utf-8"))
        self.assertIn("reloadable = false", manifest.read_text(encoding="utf-8"), "the rename keeps hot reload off")
        self.assertIn("my_shiny_plugin_init(", (self.root / "src/register_types.cpp").read_text(encoding="utf-8"))
        register = (self.root / "src/register_types.cpp").read_text(encoding="utf-8")
        self.assertIn("class PluginLoadCheck_my_shiny_plugin : public Object", register, "the load check follows")
        self.assertIn('Engine.get_singleton("PluginLoadCheck_my_shiny_plugin")', register)
        self.assertNotIn("PluginLoadCheck_plugin_name", register)
        self.assertTrue((self.root / "test_project/addons/my_shiny_plugin/my_shiny_plugin.gdextension").exists())
        self.assertFalse((self.root / "test_project/addons/plugin_name").exists(), "the old addon folder is gone")
        self.assertEqual(
            json.loads((self.root / "tools/config.json").read_text(encoding="utf-8"))["pluginName"], "my_shiny_plugin"
        )

    def test_names_are_sanitized_never_escaping_the_project(self) -> None:
        r = self.rename("../Bad Name!")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((self.root / "bad_name.gdextension").exists(), "spaces to _, punctuation dropped, lowercase")
        self.assertTrue((self.root / "test_project/addons/bad_name").is_dir())
        self.assertFalse((self.root.parent / "bad_name.gdextension").exists(), "no path traversal")

    def test_unusable_names_change_nothing(self) -> None:
        before = (self.root / "src/register_types.cpp").read_text(encoding="utf-8")
        for bad in ("9starts_with_digit", "CON", "!!!"):
            r = self.rename(bad)
            self.assertNotEqual(r.returncode, 0, f"'{bad}' was accepted: {r.stdout}")
            self.assertTrue((self.root / "plugin_name.gdextension").exists(), bad)
            self.assertEqual((self.root / "src/register_types.cpp").read_text(encoding="utf-8"), before, bad)


if __name__ == "__main__":
    unittest.main()
