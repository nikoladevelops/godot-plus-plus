"""Release packaging: the CI manifest rewrite, the target-project sync on a
runner and the package check the release workflow runs before zipping."""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import check_release_package, gdextension_file_helper
from tools.tests.helpers import ROOT


class ReleaseManifestTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.manifest = self.tmp / "plugin_name.gdextension"
        shutil.copy2(ROOT / "plugin_name.gdextension", self.manifest)

    def test_release_mode_rewrites_the_multi_line_dependencies_block(self) -> None:
        gdextension_file_helper.set_editor_target_mode("release", self.manifest, sync=False)
        text = self.manifest.read_text(encoding="utf-8")
        self.assertNotIn("template_debug", text)
        gdextension_file_helper.set_editor_target_mode("debug", self.manifest, sync=False)
        text = self.manifest.read_text(encoding="utf-8")
        self.assertIn('ios.debug = {\n  "./bin/ios/libplugin_name.ios.template_debug.single.xcframework": ""\n}', text)
        self.assertIn(
            'ios.release = {\n  "./bin/ios/libplugin_name.ios.template_release.single.xcframework": ""\n}', text
        )

    def test_set_reloadable_without_sync_touches_no_project(self) -> None:
        with mock.patch.object(gdextension_file_helper, "sync_gdextension_to_target_project") as sync:
            gdextension_file_helper.set_reloadable(False, self.manifest, sync=False)
        sync.assert_not_called()
        self.assertIn("reloadable = false", self.manifest.read_text(encoding="utf-8"))

    def test_sync_never_creates_a_missing_project(self) -> None:
        missing_plugin_dir = self.tmp / "no_such_project" / "addons" / "plugin_name"
        for env in ({"CI": "true"}, {"CI": ""}):
            with (
                mock.patch.dict(os.environ, env),
                mock.patch.object(gdextension_file_helper, "get_gdextension_file_path", return_value=self.manifest),
                mock.patch.object(gdextension_file_helper, "get_plugin_dir", return_value=missing_plugin_dir),
            ):
                gdextension_file_helper.sync_gdextension_to_target_project()
            self.assertFalse((self.tmp / "no_such_project").exists(), env)

    def test_sync_reaches_an_existing_project_on_ci_too(self) -> None:
        plugin_dir = self.tmp / "project" / "addons" / "plugin_name"
        plugin_dir.parent.parent.mkdir()
        with (
            mock.patch.dict(os.environ, {"CI": "true"}),
            mock.patch.object(gdextension_file_helper, "get_gdextension_file_path", return_value=self.manifest),
            mock.patch.object(gdextension_file_helper, "get_plugin_dir", return_value=plugin_dir),
        ):
            gdextension_file_helper.sync_gdextension_to_target_project()
        self.assertTrue((plugin_dir / "plugin_name.gdextension").is_file())


class PackageCheckTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.addon = self.tmp / "addons" / "plugin_name"
        self.addon.mkdir(parents=True)
        manifest = self.addon / "plugin_name.gdextension"
        shutil.copy2(ROOT / "plugin_name.gdextension", manifest)
        gdextension_file_helper.set_editor_target_mode("release", manifest, sync=False)
        gdextension_file_helper.set_reloadable(False, manifest, sync=False)
        for section, rel in check_release_package.manifest_paths(manifest.read_text(encoding="utf-8")):
            path = self.addon / rel[2:]
            if section == "icons" or not rel.endswith("framework"):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("x", encoding="utf-8")
            else:
                path.mkdir(parents=True, exist_ok=True)

    def test_a_complete_package_passes(self) -> None:
        self.assertEqual(check_release_package.check(self.addon), [])

    def test_a_missing_build_fails(self) -> None:
        (self.addon / "bin/linux/libplugin_name.linux.template_release.x86_64.single.so").unlink()
        problems = check_release_package.check(self.addon)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("linux.template_release.x86_64", problems[0])

    def test_hot_reload_debug_builds_and_leftovers_fail(self) -> None:
        manifest = self.addon / "plugin_name.gdextension"
        gdextension_file_helper.set_reloadable(True, manifest, sync=False)
        (self.addon / "bin/windows/plugin_name.windows.template_release.x86_64.single.lib").write_text("x")
        problems = "\n".join(check_release_package.check(self.addon))
        self.assertIn("reloadable = false", problems)
        self.assertIn(".lib", problems)


if __name__ == "__main__":
    unittest.main()
