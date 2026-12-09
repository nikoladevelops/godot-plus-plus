"""The rest of the template's tooling: the docs checker, the editor configurations,
the ownership manifest, the build command, the export preset, the SCons build
wrapper (binding regeneration, stamps), the binary verdicts and the updater's globs."""

from __future__ import annotations

import importlib
import fnmatch
import json
import re
import sys
import shutil
import subprocess
import tempfile
import unittest
import xml.dom.minidom
from pathlib import Path
from unittest import mock

import setup
from tools import build, check_binary, docs, editor_configs, export_web, scons_helpers, update_template
from tools.tests.helpers import ROOT


def jsonc(path: Path) -> object:
    """JSON with whole-line // comments (VS Code and Zed accept them)."""
    return json.loads(re.sub(r"^\s*//.*$", "", path.read_text(encoding="utf-8"), flags=re.M))


class DocsCheckTest(unittest.TestCase):
    XML = """<?xml version="1.0" encoding="UTF-8" ?>
<class name="Thing" inherits="Resource">
	<brief_description>{brief}</brief_description>
	<description></description>
	<methods>
		<method name="go"><return type="void" /><description>{method}</description></method>
	</methods>
	<members>
		<member name="speed" type="float">{member}</member>
	</members>
	<signals>
		<signal name="done"><description>{signal}</description></signal>
	</signals>
</class>"""

    def test_everything_documented(self) -> None:
        self.assertEqual(docs.undocumented(self.XML.format(brief="b", method="m", member="x", signal="s")), [])

    def test_each_missing_description_is_named(self) -> None:
        missing = docs.undocumented(self.XML.format(brief=" ", method="", member="\n\t", signal=""))
        self.assertEqual(
            missing, ["Thing (brief_description)", "Thing.go() (method)", "Thing.speed (member)", "Thing.done (signal)"]
        )

    def test_the_template_itself_is_fully_documented(self) -> None:
        self.assertEqual(docs.report_undocumented(), [])


class EditorConfigsTest(unittest.TestCase):
    FILES = [
        ".vscode/tasks.json",
        ".vscode/launch.json",
        ".vscode/extensions.json",
        ".zed/tasks.json",
        ".zed/debug.json",
    ]

    @unittest.skipUnless(shutil.which("git") and (ROOT / ".git").exists(), "needs the git checkout")
    def test_every_editor_configuration_is_tracked_not_ignored(self) -> None:
        files = self.FILES + [str(p.relative_to(ROOT)) for p in (ROOT / ".run").glob("*.run.xml")]
        for rel in files:
            ignored = subprocess.run(["git", "check-ignore", "-q", rel], cwd=ROOT).returncode == 0
            self.assertFalse(ignored, f"{rel} is gitignored: users would never get it")

    def test_the_committed_files_are_what_the_generator_writes(self) -> None:
        self.assertEqual(editor_configs.stale_files(), [], "run: python setup.py editor-configs")

    def test_every_button_runs_an_existing_setup_command(self) -> None:
        commands = set(setup.CLI_COMMANDS) | {"check"}
        used: list[str] = []
        for t in jsonc(ROOT / ".vscode/tasks.json")["tasks"]:  # type: ignore[index]
            used.append(t["args"][1])
        for t in jsonc(ROOT / ".zed/tasks.json"):  # type: ignore[union-attr]
            used.append(t["args"][1])
        for path in (ROOT / ".run").glob("*.run.xml"):
            dom = xml.dom.minidom.parse(str(path))
            for o in dom.getElementsByTagName("option"):
                if o.getAttribute("name") == "SCRIPT_TEXT":
                    used.append(re.search(r"setup\.py (\S+)", o.getAttribute("value")).group(1))  # type: ignore[union-attr]
        self.assertEqual(len(used), 3 * len(editor_configs.TASKS))
        for command in used:
            self.assertIn(command, commands, f"an editor button runs unknown command '{command}'")

    def test_the_three_build_flavours_have_plain_names(self) -> None:
        builds = {t.label: t.args for t in editor_configs.TASKS if t.build}
        self.assertEqual(builds["Build: Debug"], ("build-debug",))
        self.assertEqual(builds["Build: Debug With Debug Symbols (for debugging)"], ("build", "--debug-symbols"))
        self.assertEqual(builds["Build: Release"], ("build-release",))
        labels = [t.label for t in editor_configs.TASKS]
        self.assertEqual(len(labels), len(set(labels)), "labels are unique (editors find tasks by label)")
        vscode = jsonc(ROOT / ".vscode/tasks.json")["tasks"]  # type: ignore[index]
        groups = {t["label"]: t.get("group") for t in vscode}
        for label in builds:
            self.assertEqual(groups[label], "build", "Ctrl+Shift+B lists every build (no default to skip the list)")

    def test_every_debug_launch_builds_with_symbols_then_starts_the_linked_godot(self) -> None:
        symbols = editor_configs.BUILD_SYMBOLS
        labels = {t.label for t in editor_configs.TASKS}
        self.assertIn(symbols, labels)
        for c in jsonc(ROOT / ".vscode/launch.json")["configurations"]:  # type: ignore[index]
            if c["request"] == "launch":
                self.assertRegex(c["program"], r"\.godot-bin/godot(\.exe)?$", c["name"])
                self.assertEqual(c["preLaunchTask"], symbols)
        for c in jsonc(ROOT / ".zed/debug.json"):  # type: ignore[union-attr]
            self.assertEqual(c["adapter"], "CodeLLDB")
            self.assertEqual(c["program"], "$ZED_WORKTREE_ROOT/.godot-bin/godot.exe")
            self.assertEqual(c["build"], symbols, "Zed runs the task of that name first")
        natives = 0
        for path in (ROOT / ".run").glob("*.run.xml"):
            conf = xml.dom.minidom.parse(str(path)).getElementsByTagName("configuration")[0]
            if conf.getAttribute("type") != "RunNativeExe":
                self.assertEqual(conf.getAttribute("type"), "ShConfigurationType")
                continue
            natives += 1
            options = {o.getAttribute("name"): o for o in conf.getElementsByTagName("option")}
            self.assertEqual(options["EXE_PATH"].getAttribute("value"), "$PROJECT_DIR$/.godot-bin/godot.exe")
            before = options["RunConfigurationTask"]
            self.assertEqual(before.getAttribute("run_configuration_name"), symbols)
            self.assertEqual(before.getAttribute("run_configuration_type"), "ShConfigurationType")
        self.assertEqual(natives, len(editor_configs.LAUNCHES), "Rider: Run or Debug the editor and the game")

    def test_a_rider_build_waits_for_its_end(self) -> None:
        # A "before launch" build that ran in a terminal tab would not be waited for.
        for path in (ROOT / ".run").glob("*.run.xml"):
            for o in xml.dom.minidom.parse(str(path)).getElementsByTagName("option"):
                if o.getAttribute("name") == "EXECUTE_IN_TERMINAL":
                    self.assertEqual(o.getAttribute("value"), "false", path.name)

    def test_generation_is_repeatable_and_removes_what_it_no_longer_makes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".run").mkdir()
            (root / ".run" / "Old_ task.run.xml").write_text("<old/>", encoding="utf-8")
            (root / ".run" / "notes.txt").write_text("mine", encoding="utf-8")
            written = editor_configs.write_all(root)
            self.assertIn(".run/Old_ task.run.xml", written)
            self.assertFalse((root / ".run" / "Old_ task.run.xml").exists())
            self.assertTrue((root / ".run" / "notes.txt").exists(), "only generated .run.xml files are touched")
            self.assertEqual(editor_configs.write_all(root), [], "a second run changes nothing")
            self.assertEqual(editor_configs.stale_files(root), [])
            (root / ".zed" / "tasks.json").write_text("[]", encoding="utf-8")
            self.assertEqual(editor_configs.stale_files(root), [".zed/tasks.json"])


class ProjectTasksTest(unittest.TestCase):
    """A project's own buttons (tools/editor_tasks.json): any script, extra env, its own debug build."""

    TASKS = {
        "debug_build": "Build: Debug With Debug Symbols (for debugging)",
        "tasks": [
            {"label": "Build: Debug", "command": ["setup.py", "build-debug"], "build": True},
            {
                "label": "Build: Debug With Debug Symbols (for debugging)",
                "command": ["setup.py", "build-debug"],
                "build": True,
                "env": {"GODOTPP_DEBUG_SYMBOLS": "yes"},
            },
            {"label": "Test: All Suites", "command": ["tools/run_tests.py"]},
        ],
    }

    def write(self, root: Path, data: object) -> None:
        (root / "tools").mkdir(exist_ok=True)
        (root / "tools" / "editor_tasks.json").write_text(json.dumps(data), encoding="utf-8")

    def test_every_editor_gets_the_projects_tasks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write(root, self.TASKS)
            editor_configs.write_all(root)
            vscode = {t["label"]: t for t in jsonc(root / ".vscode/tasks.json")["tasks"]}  # type: ignore[index]
            symbols = vscode["Build: Debug With Debug Symbols (for debugging)"]
            self.assertEqual(symbols["args"], ["setup.py", "build-debug"])
            self.assertEqual(symbols["options"]["env"]["GODOTPP_DEBUG_SYMBOLS"], "yes")
            self.assertEqual(vscode["Test: All Suites"]["args"], ["tools/run_tests.py"])
            zed = {t["label"]: t for t in jsonc(root / ".zed/tasks.json")}  # type: ignore[union-attr]
            self.assertEqual(
                zed["Build: Debug With Debug Symbols (for debugging)"]["env"]["GODOTPP_DEBUG_SYMBOLS"], "yes"
            )
            rider = (root / ".run" / "Build_ Debug With Debug Symbols (for debugging).run.xml").read_text(
                encoding="utf-8"
            )
            self.assertIn('<env name="GODOTPP_DEBUG_SYMBOLS" value="yes" />', rider)
            self.assertIn(
                '"$PY" tools/run_tests.py', (root / ".run" / "Test_ All Suites.run.xml").read_text(encoding="utf-8")
            )
            self.assertEqual(len(list((root / ".run").glob("*.run.xml"))), 3 + len(editor_configs.LAUNCHES))
            self.assertEqual(editor_configs.stale_files(root), [])

    def test_a_broken_task_file_is_refused_with_the_reason(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write(root, {**self.TASKS, "debug_build": "Build: Nope"})
            with self.assertRaisesRegex(ValueError, "not a task label"):
                editor_configs.load_setup(root)
            self.write(root, {"debug_build": "A", "tasks": [{"label": "A", "command": ["x"]}] * 2})
            with self.assertRaisesRegex(ValueError, "unique"):
                editor_configs.load_setup(root)


class ManifestTest(unittest.TestCase):
    def setUp(self) -> None:
        self.manifest = json.loads((ROOT / "tools/template_manifest.json").read_text(encoding="utf-8"))

    def test_every_owned_pattern_matches_a_shipped_file(self) -> None:
        files = [p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file() and ".git" not in p.parts]
        for pattern in self.manifest["owned"]:
            glob = pattern.replace("/**", "/*")
            self.assertTrue(any(fnmatch.fnmatchcase(f, glob) for f in files), f"'{pattern}' matches nothing")

    def test_the_users_files_are_never_owned(self) -> None:
        owned = update_template.owned_files(ROOT, self.manifest)
        for rel in (
            "tools/config.json",
            "README.md",
            "src/item_data.cpp",
            "plugin_name.gdextension",
            "doc_classes/ItemData.xml",
            "test_project/tests/test_item_data.gd",
            "test_project/project.godot",
        ):
            self.assertNotIn(rel, owned)
        self.assertIn("setup.py", owned)
        self.assertIn("test_project/addons/gut/plugin.cfg", owned, "** reaches nested files")


class OwnedGlobTest(unittest.TestCase):
    def test_globs_skip_backups_caches_and_never_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel in (
                "tools/a.py",
                "tools/a.py.template-new",
                "tools/__pycache__/a.cpython.pyc",
                "tools/config.json",
                "deep/x/y/z.txt",
                "other.py",
            ):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text("x", encoding="utf-8")
            owned = update_template.owned_files(root, {"owned": ["tools/*", "deep/**"], "never": ["tools/config.json"]})
            self.assertEqual(owned, {"tools/a.py", "deep/x/y/z.txt"})


class BuildCommandTest(unittest.TestCase):
    def test_a_web_build_with_the_wrong_emscripten_never_starts_scons(self) -> None:
        with (
            mock.patch.object(build, "web_toolchain_problem", return_value="wrong emcc"),
            mock.patch.object(build, "run_scons_build") as scons,
        ):
            self.assertEqual(build.main(["--platform", "web"]), 2)
            scons.assert_not_called()

    def test_options_reach_scons(self) -> None:
        with (
            mock.patch.object(build, "web_toolchain_problem", return_value=None),
            mock.patch.object(build, "run_scons_build", return_value=0) as scons,
        ):
            self.assertEqual(build.main(["--platform", "web", "--threads", "no", "--release", "--lto", "full"]), 0)
            scons.assert_called_once_with(
                "template_release", platform="web", arch=None, threads="no", debug_symbols=None, lto="full"
            )
            build.main(["--debug-symbols"])
            self.assertEqual(scons.call_args.kwargs["debug_symbols"], "yes")
            self.assertEqual(scons.call_args.args[0], "template_debug")


class ExportPresetFileTest(unittest.TestCase):
    def test_existing_presets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(export_web, "project", lambda: Path(tmp)):
            cfg = Path(tmp, "export_presets.cfg")
            self.assertEqual(export_web.ensure_preset(threads=False), export_web.PRESET_NAME)
            self.assertIn("[preset.0]", cfg.read_text(encoding="utf-8"))
            self.assertEqual(export_web.ensure_preset(threads=False), export_web.PRESET_NAME, "found, not added twice")
            self.assertEqual(cfg.read_text(encoding="utf-8").count('platform="Web"'), 1)
            # A project with its own Web preset (extensions off) keeps it, with a warning.
            cfg.write_text(
                '[preset.0]\n\nname="Linux"\nplatform="Linux"\n\n[preset.1]\n\nname="My Web"\nplatform="Web"\n'
                "\n[preset.1.options]\n\nvariant/extensions_support=false\n",
                encoding="utf-8",
            )
            with mock.patch("builtins.print") as out:
                self.assertEqual(export_web.ensure_preset(threads=False), "My Web")
            self.assertIn("GDExtension support OFF", " ".join(str(c) for c in out.call_args_list))
            # Only non-Web presets: a new one gets the next index.
            cfg.write_text('[preset.0]\n\nname="Linux"\nplatform="Linux"\n', encoding="utf-8")
            export_web.ensure_preset(threads=True)
            self.assertIn("[preset.1]", cfg.read_text(encoding="utf-8"))
            self.assertIn("variant/thread_support=true", cfg.read_text(encoding="utf-8"))

    def test_every_key_godot_reads_without_a_default_is_written(self) -> None:
        block = export_web.preset_block(0, False)
        for key in (
            "custom_features",
            "include_filter",
            "exclude_filter",
            "export_filter",
            "encrypt_pck",
            "encrypt_directory",
            "encryption_include_filters",
            "encryption_exclude_filters",
            "seed",
            "patch_delta_encoding",
            "script_export_mode",
        ):
            self.assertRegex(block, rf"(?m)^{key}=", key)


class SconsWrapperTest(unittest.TestCase):
    """run_scons_build with SCons itself mocked: what it passes and what it records."""

    def run_build(self, key_before: str | None, **kwargs: object) -> tuple[list[str], Path, Path]:
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        key_file, stamp = tmp / "key", tmp / "stamp"
        if key_before is not None:
            key_file.write_text(key_before + "\n", encoding="utf-8")
        calls: list[list[str]] = []

        def fake_popen(args: list[str], cwd: str, timeout: int | None = None) -> tuple[int, str, str]:
            calls.append(args)
            return 0, "", ""

        with (
            mock.patch.object(scons_helpers, "BINDINGS_KEY_FILE", key_file),
            mock.patch.object(scons_helpers, "_stream_popen", side_effect=fake_popen),
            mock.patch.object(scons_helpers, "build_stamp_path", return_value=stamp),
            mock.patch("tools.sync_project_folders.sync_extra_project_folders"),
            mock.patch("builtins.print"),
        ):
            self.assertEqual(scons_helpers.run_scons_build("template_debug", **kwargs), 0)  # type: ignore[arg-type]
        return calls[0], key_file, stamp

    def test_same_target_reuses_the_bindings_and_stamps(self) -> None:
        args, key, stamp = self.run_build("64-single")
        self.assertNotIn("generate_bindings=yes", args)
        self.assertTrue(stamp.exists(), "a build for this machine is what the tests load")
        target_stamp = stamp.with_name(stamp.name + ".template_debug")
        self.assertTrue(target_stamp.exists(), "per target: a cache-restored library keeps an old file time")
        self.assertEqual(key.read_text(encoding="utf-8").strip(), "64-single")

    def test_no_stamp_and_no_folder_without_a_project(self) -> None:
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        missing = tmp / "renamed_away" / "addons" / "plug"
        with mock.patch("tools.paths.get_plugin_dir", return_value=missing):
            scons_helpers.write_build_stamp("template_debug")
        self.assertFalse((tmp / "renamed_away").exists(), "a build never creates a project folder")

    def test_web_after_desktop_regenerates_and_never_stamps(self) -> None:
        args, key, stamp = self.run_build("64-single", platform="web", threads="no")
        self.assertIn("generate_bindings=yes", args)
        self.assertIn("platform=web", args)
        self.assertIn("threads=no", args)
        self.assertFalse(stamp.exists(), "a web library is not the one the tests load")
        self.assertEqual(key.read_text(encoding="utf-8").strip(), "32-single")

    def test_desktop_after_web_regenerates(self) -> None:
        args, _, _ = self.run_build("32-single")
        self.assertIn("generate_bindings=yes", args)

    def test_debug_symbols_override(self) -> None:
        args, _, _ = self.run_build("64-single", debug_symbols="yes")
        self.assertIn("debug_symbols=yes", args)


class CheckBinaryVerdictTest(unittest.TestCase):
    def analyze(self, versions: str, notes: str) -> check_binary.Report:
        outputs = iter([versions, notes])
        with mock.patch.object(
            check_binary.subprocess,
            "run",
            side_effect=lambda *a, **k: subprocess.CompletedProcess(a, 0, next(outputs), ""),
        ):
            return check_binary.analyze(Path("lib.so"), "readelf")

    def test_ci_like_build_is_portable(self) -> None:
        r = self.analyze("Name: GLIBC_2.34\nName: GLIBC_2.2.5", "no isa note")
        self.assertTrue(r.portable, r.problems)

    def test_new_glibc_and_avx512_are_both_reported(self) -> None:
        r = self.analyze("Name: GLIBC_2.38", "x86 ISA used: x86-64-baseline, x86-64-v4")
        self.assertFalse(r.portable)
        self.assertEqual(len(r.problems), 2)
        self.assertIn("glibc 2.38", r.problems[0])
        self.assertIn("AVX-512", r.problems[1])

    def test_v3_alone_is_avx2(self) -> None:
        r = self.analyze("Name: GLIBC_2.31", "x86 ISA used: x86-64-baseline, x86-64-v3")
        self.assertEqual(len(r.problems), 1)
        self.assertIn("AVX2", r.problems[0])


class SetupStructureTest(unittest.TestCase):
    def test_every_command_and_gate_script_exists(self) -> None:
        for name, (script, _) in setup.CLI_COMMANDS.items():
            self.assertTrue((ROOT / "tools" / script).is_file(), f"{name} -> tools/{script}")
        for script, _ in setup.CHECK_STEPS:
            self.assertTrue((ROOT / "tools" / script).is_file(), script)

    def test_every_menu_entry_exists(self) -> None:
        for submenu in setup.SUBMENUS.values():
            for label, script in submenu["items"]:
                self.assertTrue((ROOT / "tools" / script).is_file(), f"menu '{label}' -> tools/{script}")


if __name__ == "__main__":
    unittest.main()


class CiWorkflowTest(unittest.TestCase):
    def test_web_builds_use_the_emscripten_of_the_target_godot(self) -> None:
        from tools.config_manager import config

        self.assertIsNotNone(
            build.required_emscripten(config.getGodotVersion()),
            "add the configured Godot version's row to tools/godot_versions.py",
        )
        for wf in ("build-plugin.yml", "tests.yml"):
            text = (ROOT / ".github/workflows" / wf).read_text(encoding="utf-8")
            hard_coded = r"(em-version|version):\s*\d+\.\d+\.\d+"
            self.assertNotRegex(text, hard_coded, f"{wf} hard-codes an Emscripten version")
            self.assertIn("tools/godot_versions.py --github-output", text, wf)

    def test_android_tool_versions_come_from_the_table(self) -> None:
        text = (ROOT / ".github/workflows/build-plugin.yml").read_text(encoding="utf-8")
        self.assertNotRegex(text, r"ndk-version:\s*r\d", "the NDK is hard-coded: use the versions output")
        self.assertIn("android_ndk_release", text)
        self.assertIn("--ndk=", text)
        self.assertNotIn("JAVA_HOME_17", text, "the JDK comes from the table (setup-java)")
        self.assertIn("fromJson(needs.init-config.outputs.versions).jdk", text)

    def test_every_build_job_runs_its_own_library(self) -> None:
        """Every build matrix entry has a runtime check (check_build.py plans it), which no input
        can turn off, and merge / release wait for it (they need the build jobs)."""
        sys.path.insert(0, str(ROOT / ".github" / "scripts"))
        check_build = importlib.import_module("check_build")

        text = (ROOT / ".github/workflows/build-plugin.yml").read_text(encoding="utf-8")
        entries = re.findall(r"\{ platform: (\w+), arch: (\w+),[^}]*?(?:threads: \"(\w+)\")?[^}]*\}", text)
        self.assertEqual(len(entries), 15, "the build matrix changed: check this test")
        for platform, arch, threads in entries:
            check_build.plan(platform, arch, threads)  # raises for a target without a check
        self.assertEqual(text.count("python .github/scripts/check_build.py"), 3)  # desktop/web, xvfb, Android
        self.assertNotIn("runtime_check:", text, "the runtime check is never optional")
        self.assertNotIn("runtime-check:", text, "the runtime check runs in the build job, not a job of its own")
        self.assertIn("needs: [init-config, build]", text, "merge waits for every build and its check")

    def test_tool_tests_run_on_every_os(self) -> None:
        text = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        self.assertIn("python setup.py test-tools", text)
        self.assertIn("os: [ubuntu-24.04, windows-2025, macos-15]", text)


class BuildMenuTest(unittest.TestCase):
    def test_the_menu_asks_and_builds_what_was_chosen(self) -> None:
        answers = iter(["web", "n", "y", "n"])  # platform, release?, debug symbols?, threads?
        with (
            mock.patch("tools.file_utils.is_non_interactive", return_value=False),
            mock.patch("tools.file_utils.safe_input", side_effect=lambda *_: next(answers)),
            mock.patch.object(build, "web_toolchain_problem", return_value=None),
            mock.patch.object(build, "run_scons_build", return_value=0) as scons,
            mock.patch("builtins.print"),
            mock.patch.object(build.sys, "argv", ["build.py"]),
        ):
            self.assertEqual(build.main(), 0)
        scons.assert_called_once_with(
            "template_debug", platform="web", arch=None, threads="no", debug_symbols="yes", lto=None
        )

    def test_unknown_platform_or_quit_cancels(self) -> None:
        for first in ("amiga", "q"):
            with (
                mock.patch("tools.file_utils.is_non_interactive", return_value=False),
                mock.patch("tools.file_utils.safe_input", return_value=first),
                mock.patch.object(build, "run_scons_build") as scons,
                mock.patch("builtins.print"),
                mock.patch.object(build.sys, "argv", ["build.py"]),
            ):
                self.assertEqual(build.main(), 0)
            scons.assert_not_called()


class DocsConsistencyTest(unittest.TestCase):
    """README.md and AGENTS.md never name a command or a section that does not exist."""

    def test_every_documented_command_exists(self) -> None:
        commands = set(setup.CLI_COMMANDS) | {"check"}
        docs = ["README.md", "AGENTS.md"] + [
            str(p.relative_to(ROOT)) for p in (ROOT / ".claude/skills").glob("*/SKILL.md")
        ]
        self.assertGreater(len(docs), 2, "the skills are found")
        for doc in docs:
            text = (ROOT / doc).read_text(encoding="utf-8")
            for name in re.findall(r"python3? setup\.py ([a-z][a-z-]+)", text):
                self.assertIn(name, commands, f"{doc} mentions `python setup.py {name}`")
            for chain in re.findall(r"python setup\.py ((?:[a-z-]+ \| )+[a-z-]+)", text):
                for name in chain.split(" | "):
                    self.assertIn(name, commands, f"{doc}: {chain}")

    def test_every_skill_has_a_name_matching_its_folder_and_a_description(self) -> None:
        for path in (ROOT / ".claude/skills").glob("*/SKILL.md"):
            text = path.read_text(encoding="utf-8")
            front = re.match(r"---\n(.*?)\n---\n", text, flags=re.S)
            self.assertIsNotNone(front, f"{path}: YAML frontmatter")
            fields = dict(line.split(": ", 1) for line in front.group(1).splitlines())  # type: ignore[union-attr]
            self.assertEqual(fields.get("name"), path.parent.name, path)
            self.assertGreater(len(fields.get("description", "")), 40, f"{path}: say when to use it")

    def test_every_in_page_link_has_its_heading(self) -> None:
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        anchors = {
            re.sub(r"[^a-z0-9 -]", "", h.strip().lower()).replace(" ", "-")
            for h in re.findall(r"^#+ (.+)$", text, flags=re.M)
        }
        for link in re.findall(r"\]\(#([^)]+)\)", text):
            self.assertIn(link, anchors, f"README links to #{link}")
