"""Build helpers: binding regeneration on a target change, web toolchain checks,
Linux binary portability parsing, godot-cpp release choice, API choice."""

from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import build, check_binary, easy_setup, scons_helpers


class BindingsKeyTest(unittest.TestCase):
    def test_web_is_32_bit_and_desktop_64_bit(self) -> None:
        self.assertEqual(scons_helpers.bindings_key("web", None), "32-single")
        self.assertEqual(scons_helpers.bindings_key("linux", None), "64-single")
        self.assertEqual(scons_helpers.bindings_key("windows", "x86_32"), "32-single")
        self.assertEqual(scons_helpers.bindings_key("android", "arm64"), "64-single")

    def test_a_different_or_unknown_key_regenerates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            key_file = Path(tmp) / "key"
            with mock.patch.object(scons_helpers, "BINDINGS_KEY_FILE", key_file):
                self.assertTrue(scons_helpers.bindings_need_regeneration("64-single"), "no key yet")
                key_file.write_text("32-single\n", encoding="utf-8")
                self.assertTrue(scons_helpers.bindings_need_regeneration("64-single"), "web bindings left behind")
                key_file.write_text("64-single\n", encoding="utf-8")
                self.assertFalse(scons_helpers.bindings_need_regeneration("64-single"))


class WebToolchainTest(unittest.TestCase):
    def test_emscripten_per_godot_version(self) -> None:
        # The official export templates' versions (build-containers Dockerfile.web).
        self.assertEqual(build.required_emscripten("4.5"), "4.0.10")
        self.assertEqual(build.required_emscripten("4.6"), "4.0.20")
        self.assertEqual(build.required_emscripten("4.7"), "4.0.20")
        self.assertEqual(build.required_emscripten("4.8"), "6.0.12")
        self.assertIsNone(build.required_emscripten("9.9"))

    def test_missing_wrong_and_matching_emcc(self) -> None:
        with mock.patch.object(build, "installed_emscripten", return_value=None):
            self.assertIn("not on PATH", build.web_toolchain_problem("4.7") or "")
        with mock.patch.object(build, "installed_emscripten", return_value="3.1.62"):
            problem = build.web_toolchain_problem("4.7") or ""
            self.assertIn("3.1.62", problem)
            self.assertIn("emsdk install 4.0.20", problem)
        with mock.patch.object(build, "installed_emscripten", return_value="4.0.20"):
            self.assertIsNone(build.web_toolchain_problem("4.7"))


class CheckBinaryTest(unittest.TestCase):
    READELF_V = "  0x0010: Name: GLIBC_2.34  Flags: none\n  0x0020: Name: GLIBC_2.38\n  Name: GLIBCXX_3.4.32\n  Name: GLIBC_2.2.5"  # noqa: E501
    NOTES = "      Properties: x86 ISA used: x86-64-baseline, x86-64-v3, x86-64-v4\n"

    def test_newest_versions_compare_numerically(self) -> None:
        glibc, glibcxx = check_binary.newest_symbol_versions(self.READELF_V)
        self.assertEqual(glibc, (2, 38))
        self.assertEqual(glibcxx, (3, 4, 32))

    def test_isa_levels(self) -> None:
        self.assertEqual(check_binary.isa_levels(self.NOTES), ["x86-64-baseline", "x86-64-v3", "x86-64-v4"])
        self.assertEqual(check_binary.isa_levels("no note here"), [])


class EasySetupTest(unittest.TestCase):
    def test_newest_stable_godot_cpp_tag(self) -> None:
        tags = ["10.0.0-rc1", "9.9.9-stable", "10.0.0-stable", "godot-4.3-stable", "10.1.0-rc2"]
        self.assertEqual(easy_setup.newest_stable_tag(tags), "10.0.0-stable")
        self.assertIsNone(easy_setup.newest_stable_tag(["10.0.0-rc1"]))

    def test_api_is_the_newest_the_detected_godot_can_load(self) -> None:
        apis = {(4, 5): "a", (4, 6): "b", (4, 7): "c"}
        self.assertEqual(easy_setup.choose_api((4, 7), apis), (4, 7))
        self.assertEqual(easy_setup.choose_api((4, 8), apis), (4, 7), "a newer Godot loads the 4.7 API")
        self.assertEqual(easy_setup.choose_api((4, 6), apis), (4, 6), "never newer than the Godot")
        self.assertEqual(easy_setup.choose_api(None, apis), (4, 7))
        self.assertIsNone(easy_setup.choose_api((4, 7), {}))

    def test_an_existing_plugin_keeps_the_target_its_repository_commits(self) -> None:
        # A teammate's clone of a plugin made for 4.5 must not be retargeted to their Godot.
        apis = {(4, 5): "a", (4, 6): "b", (4, 7): "c"}
        api, note, ok = easy_setup.target_for_existing((4, 5), (4, 7), apis)
        self.assertEqual((api, ok), ((4, 5), True))
        self.assertIn("4.5", note)
        api, note, ok = easy_setup.target_for_existing((4, 7), (4, 6), apis)
        self.assertEqual((api, ok), ((4, 7), False), "a Godot older than the target cannot load the plugin")
        self.assertIn("Godot 4.7 or newer", note)
        api, note, ok = easy_setup.target_for_existing((4, 7), None, apis)
        self.assertEqual((api, ok), ((4, 7), True))
        api, note, ok = easy_setup.target_for_existing((4, 9), (4, 7), apis)
        self.assertEqual((api, ok), ((4, 7), True), "a target godot-cpp does not know falls back to the newest usable")
        self.assertIn("4.9", note)

    def test_easy_setup_keeps_an_existing_plugins_settings(self) -> None:
        from unittest import mock

        calls: list[str] = []
        with (
            mock.patch.object(easy_setup, "missing_tools", return_value=[]),
            mock.patch.object(easy_setup, "pin_godot_cpp", side_effect=lambda: calls.append("pin") or "pinned"),
            mock.patch.object(
                easy_setup, "use_committed_godot_cpp", side_effect=lambda: calls.append("keep") or "kept"
            ),
            mock.patch.object(easy_setup, "choose_godot", return_value=None),
            mock.patch.object(easy_setup, "available_apis", return_value={(4, 5): "a.json", (4, 7): "c.json"}),
            mock.patch.object(easy_setup, "apply_api", side_effect=lambda v, f: calls.append(f"api {v}")),
            mock.patch.object(easy_setup.config, "getPluginName", return_value="my_plugin"),
            mock.patch.object(easy_setup.config, "getGodotVersion", return_value="4.5"),
            mock.patch.object(
                easy_setup.config, "setSelectedBuildProfile", side_effect=lambda v: calls.append("profile")
            ),
            mock.patch("builtins.print"),
        ):
            self.assertEqual(easy_setup.main(["--no-build"]), 0)
        self.assertEqual(calls, ["keep", "api (4, 5)"], "same godot-cpp, same target, same build profile")
        calls.clear()
        with (
            mock.patch.object(easy_setup, "missing_tools", return_value=[]),
            mock.patch.object(easy_setup, "pin_godot_cpp", side_effect=lambda: calls.append("pin") or "pinned"),
            mock.patch.object(easy_setup, "choose_godot", return_value=None),
            mock.patch.object(easy_setup, "available_apis", return_value={(4, 5): "a.json", (4, 7): "c.json"}),
            mock.patch.object(easy_setup, "apply_api", side_effect=lambda v, f: calls.append(f"api {v}")),
            mock.patch.object(easy_setup.config, "getPluginName", return_value="my_plugin"),
            mock.patch.object(easy_setup.config, "getGodotVersion", return_value="4.5"),
            mock.patch.object(
                easy_setup.config, "setSelectedBuildProfile", side_effect=lambda v: calls.append("profile")
            ),
            mock.patch.object(easy_setup.config, "setGodotProjectFolder"),
            mock.patch("builtins.print"),
        ):
            self.assertEqual(easy_setup.main(["--no-build", "--newest"]), 0)
        self.assertEqual(calls, ["pin", "api (4, 7)", "profile"], "--newest retargets on purpose")


if __name__ == "__main__":
    unittest.main()


class AppleActionsTest(unittest.TestCase):
    """SCons calls every action function with the keywords target=, source= and env=
    (a parameter named otherwise broke every macOS build in CI)."""

    def test_every_scons_action_accepts_scons_keywords(self) -> None:
        import inspect
        from functools import partial

        from tools import apple_helpers

        source = inspect.getsource(apple_helpers)
        used = re.findall(r"env\.Command\(\s*[^,]+,\s*[^,]+,\s*(_\w+)", source)
        used += re.findall(r"partial\((_\w+)", source)
        self.assertEqual(
            sorted(set(used)),
            [
                "_assemble_ios_framework_binary",
                "_assemble_macos_framework",
                "_create_xcframework",
                "_write_plist_with_content",
            ],
        )
        for name in sorted(set(used)):
            action = getattr(apple_helpers, name)
            if name == "_write_plist_with_content":
                action = partial(action, content="x")
            inspect.signature(action).bind(target=[], source=[], env=None)


class BuildProfileTest(unittest.TestCase):
    """Profile generation (edit_build_profile's detection) and the build's hint when a
    profile leaves out a class the code started using."""

    def test_a_detected_profile_keeps_every_class_the_code_uses(self) -> None:
        import importlib.util
        import json
        import shutil
        import tempfile
        from pathlib import Path
        from unittest import mock

        from tools import edit_build_profile as e
        from tools.tests.helpers import ROOT

        api = sorted((ROOT / "godot-cpp" / "gdextension").glob("extension_api-4-*.json"))
        if not api:
            self.skipTest("godot-cpp is not checked out")
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        (tmp / "src").mkdir()
        (tmp / "src" / "enemy.cpp").write_text(
            "#include <godot_cpp/classes/sprite2d.hpp>\n#include <godot_cpp/classes/timer.hpp>\n"
            "void f() { godot::AudioStreamPlayer2D *p = nullptr; (void)p; }\n",
            encoding="utf-8",
        )
        out = tmp / "auto.json"
        with mock.patch.object(e, "PROJECT_ROOT", tmp), mock.patch.object(e, "_safe_prompt_yes_no", return_value=True):
            with mock.patch("builtins.print"):
                e.edit_custom_profile(out, api[-1])
        profile = json.loads(out.read_text(encoding="utf-8"))
        for cls in ("Sprite2D", "Timer", "AudioStreamPlayer2D", "Node2D", "CanvasItem", "Node", "Object"):
            self.assertIn(cls, profile["enabled_classes"], f"{cls} (used, or a parent of one used)")
        # godot-cpp's own parser reads it the same way (the build uses it).
        spec = importlib.util.spec_from_file_location("gpp_build_profile", ROOT / "godot-cpp" / "build_profile.py")
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        parsed = module.parse_build_profile(str(out), json.loads(api[-1].read_text(encoding="utf-8")))
        self.assertIn("Sprite2D", parsed["enabled_classes"])
        self.assertNotIn("Node3D", parsed["enabled_classes"], "a class nobody uses stays out")

    def test_the_build_names_the_profile_when_a_class_header_is_missing(self) -> None:
        from tools.scons_helpers import build_profile_hint

        outputs = {
            "gcc": "src/a.cpp:1:10: fatal error: godot_cpp/classes/sprite2d.hpp: No such file or directory",
            "clang": "src/a.cpp:1:10: fatal error: 'godot_cpp/classes/sprite2d.hpp' file not found",
            "msvc": "src\\a.cpp(1): fatal error C1083: Cannot open include file: 'godot_cpp/classes/sprite2d.hpp': "
            "No such file or directory",
        }
        for compiler, output in outputs.items():
            with self.subTest(compiler):
                hint = build_profile_hint(output, "lean.json")
                self.assertIsNotNone(hint)
                assert hint is not None
                self.assertIn("godot_cpp/classes/sprite2d.hpp", hint)
                self.assertIn("lean.json", hint)
        self.assertIsNone(build_profile_hint(outputs["gcc"], "none"), "no profile: a real missing header")
        self.assertIsNone(build_profile_hint("src/a.cpp:3: error: expected ';'", "lean.json"))
