"""update-template: replaces only files the user never edited (checked against
the template's own git history), writes <file>.template-new for edited ones,
adds new files, deletes removed ones the user never edited, keeps backups."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from tools import update_template
from tools.tests.helpers import git

MANIFEST = {"owned": ["tools/*.py", "tools/template_manifest.json", "setup.py"], "never": ["tools/config.json"]}


def write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@unittest.skipUnless(shutil.which("git"), "git is required")
class UpdateTemplateTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        # The template's history: v1, then v2.
        self.template = self.tmp / "template"
        self.template.mkdir()
        git("init", "-q", cwd=self.template)
        write(self.template, "tools/template_manifest.json", json.dumps(MANIFEST))
        write(self.template, "setup.py", "v1 setup\n")
        write(self.template, "tools/a.py", "v1 a\n")
        write(self.template, "tools/b.py", "v1 b\n")
        write(self.template, "tools/gone.py", "v1 gone\n")
        write(self.template, "tools/config.json", "{}\n")
        git("add", "-A", cwd=self.template)
        git("commit", "-qm", "v1", cwd=self.template)
        # The user's project: made from v1, then edited.
        self.project = self.tmp / "project"
        shutil.copytree(self.template, self.project, ignore=shutil.ignore_patterns(".git"))
        write(self.project, "tools/b.py", "v1 b + my change\n")
        write(self.project, "tools/config.json", '{"mine": true}\n')
        write(self.project, "src/plugin.cpp", "my code\n")
        # The template moves on: v2.
        write(self.template, "setup.py", "v2 setup\n")
        write(self.template, "tools/a.py", "v2 a\n")
        write(self.template, "tools/b.py", "v2 b\n")
        write(self.template, "tools/new.py", "v2 new\n")
        (self.template / "tools/gone.py").unlink()
        git("add", "-A", cwd=self.template)
        git("commit", "-qm", "v2", cwd=self.template)

    def test_manifest_notes_name_the_template_lines_your_manifest_lacks(self) -> None:
        # The manifest is yours (renamed, edited): the updater never writes it, so it lists
        # what the new template's manifest has that yours does not.
        write(
            self.template,
            "plugin_name.gdextension",
            '[libraries]\nandroid.release.arm64 = "./bin/android/libplugin_name.android.template_release.arm64.so"\n'
            'android.release.x86_32 = "./bin/android/libplugin_name.android.template_release.x86_32.so"\n',
        )
        write(
            self.project,
            "my_plugin.gdextension",
            '[libraries]\nandroid.release.arm64 = "./bin/android/libmy_plugin.android.template_release.arm64.so"\n'
            "[dependencies]\nios.release = {\n"
            '  "./bin/ios/libmy_plugin.ios.template_release.xcframework": ""\n}\n'
            '[libraries]\nios.release = "./bin/ios/libmy_plugin.ios.template_release.xcframework"\n',
        )
        notes = update_template.manifest_notes(self.project, self.template)
        self.assertEqual(len(notes), 2, notes)
        line = 'android.release.x86_32 = "./bin/android/libmy_plugin.android.template_release.x86_32.so"'
        self.assertIn(line, notes[0])
        self.assertIn("[dependencies]", notes[1])
        (self.project / "my_plugin.gdextension").unlink()
        self.assertEqual(update_template.manifest_notes(self.project, self.template), [], "no manifest: nothing to say")

    def test_project_notes_find_a_missing_or_ignored_test_project_license(self) -> None:
        write(self.template, "test_project/LICENSE", "MIT License\n")
        notes = update_template.project_notes(self.project, self.template)
        self.assertEqual(len(notes), 1, notes)
        self.assertIn("test_project/LICENSE", notes[0])
        write(self.project, "test_project/LICENSE", "MIT License\n")
        git("init", "-q", cwd=self.project)
        write(self.project, ".gitignore", "test_project/**/LICENSE*\ntools/config.local.json\n")
        notes = update_template.project_notes(self.project, self.template)
        self.assertEqual(len(notes), 1, notes)
        self.assertIn(".gitignore", notes[0])
        write(self.project, ".gitignore", "test_project/addons/**/LICENSE*\n")
        notes = update_template.project_notes(self.project, self.template)
        self.assertEqual(len(notes), 1, notes)
        self.assertIn("tools/config.local.json", notes[0])
        write(self.project, ".gitignore", "test_project/addons/**/LICENSE*\ntools/config.local.json\n")
        self.assertEqual(update_template.project_notes(self.project, self.template), [])

    def test_project_notes_ask_for_the_load_check_in_register_types(self) -> None:
        git("init", "-q", cwd=self.project)
        write(self.project, ".gitignore", "tools/config.local.json\n")
        write(self.project, "src/register_types.cpp", "GDREGISTER_CLASS(Turret)\n")
        notes = update_template.project_notes(self.project, self.template)
        self.assertEqual(len(notes), 1, notes)
        self.assertIn("PluginLoadCheck_", notes[0])
        write(self.project, "src/register_types.cpp", "class PluginLoadCheck_turret : public Object {};\n")
        self.assertEqual(update_template.project_notes(self.project, self.template), [])

    def test_plan(self) -> None:
        plan = update_template.make_plan(self.project, self.template)
        self.assertEqual(plan.update, ["setup.py", "tools/a.py"])
        self.assertEqual(plan.conflict, ["tools/b.py"])
        self.assertEqual(plan.add, ["tools/new.py"])
        self.assertEqual(plan.remove, ["tools/gone.py"])
        self.assertEqual(plan.same, 1, "the manifest itself")

    def test_apply_keeps_the_users_work(self) -> None:
        plan = update_template.make_plan(self.project, self.template)
        backup = update_template.apply_plan(plan, self.project, self.template)
        p = self.project
        self.assertEqual((p / "setup.py").read_text(encoding="utf-8"), "v2 setup\n")
        self.assertEqual((p / "tools/a.py").read_text(encoding="utf-8"), "v2 a\n")
        self.assertEqual(
            (p / "tools/b.py").read_text(encoding="utf-8"), "v1 b + my change\n", "an edited file is never overwritten"
        )
        self.assertEqual((p / "tools/b.py.template-new").read_text(encoding="utf-8"), "v2 b\n")
        self.assertEqual((p / "tools/new.py").read_text(encoding="utf-8"), "v2 new\n")
        self.assertFalse((p / "tools/gone.py").exists())
        self.assertEqual(
            (p / "tools/config.json").read_text(encoding="utf-8"), '{"mine": true}\n', "never-owned files untouched"
        )
        self.assertEqual((p / "src/plugin.cpp").read_text(encoding="utf-8"), "my code\n")
        self.assertEqual(
            (backup / "setup.py").read_text(encoding="utf-8"), "v1 setup\n", "replaced files are backed up"
        )
        self.assertEqual((backup / "tools/gone.py").read_text(encoding="utf-8"), "v1 gone\n")

    def test_an_updated_project_has_nothing_left_to_do(self) -> None:
        update_template.apply_plan(update_template.make_plan(self.project, self.template), self.project, self.template)
        (self.project / "tools/b.py.template-new").unlink()
        again = update_template.make_plan(self.project, self.template)
        self.assertEqual((again.add, again.update, again.remove), ([], [], []))
        self.assertEqual(again.conflict, ["tools/b.py"], "the user's merge is still theirs to do")


if __name__ == "__main__":
    unittest.main()
