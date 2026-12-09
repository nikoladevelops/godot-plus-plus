"""The load check (tools/load_check.py) and the partial template install
(tools/export_templates.py): what counts as a failure, release zips, presets,
template picking and the ranged download, without a Godot or a network."""

from __future__ import annotations

import importlib
import http.server
import io
import os
import shutil
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path

from tools import export_templates, load_check
from tools.tests.helpers import ROOT

LOADED = "Plugin successfully loaded on Linux (Ubuntu 24.04), x86_64, Godot 4.7.2-stable (official): my_plugin"
CLEAN = f"Godot Engine v4.7.2.stable.official\n{LOADED}\nGODOTPP_CHECK_OK {LOADED}\nGODOTPP_CHECK_DONE\n"


class ProblemsTest(unittest.TestCase):
    def test_a_clean_run_passes(self) -> None:
        self.assertEqual(load_check.problems(CLEAN, 0), [])

    def test_an_editor_load_needs_only_the_loaded_line(self) -> None:
        self.assertEqual(load_check.problems(f"{LOADED}\n", 0, need_game=False), [])
        self.assertTrue(load_check.problems("Godot Engine\n", 0, need_game=False))

    def test_every_failure_is_named(self) -> None:
        cases = {
            "no loaded line": (CLEAN.replace(LOADED + "\n", "", 1).replace(f"GODOTPP_CHECK_OK {LOADED}", "x"), 0),
            "the game's fail line": (CLEAN + "GODOTPP_CHECK_FAIL no singleton\n", 0),
            "no done line": (CLEAN.replace("GODOTPP_CHECK_DONE\n", ""), 0),
            "an error": (CLEAN + "ERROR: Can't open dynamic library\n", 0),
            "a warning": (CLEAN + "WARNING: something odd\n", 0),
            "a script error": (CLEAN + "SCRIPT ERROR: Invalid call\n", 0),
            "a logcat error": (CLEAN + "E/godot   ( 123): ERROR: oops\n", None),
            "a browser error": (CLEAN + "[pageerror] ERROR: RuntimeError: unreachable\n", None),
            "a crash": (CLEAN + "Program crashed with signal 11\n", 0),
            "an Android crash": (CLEAN + "F/libc    ( 123): Fatal signal 11 (SIGSEGV)\n", None),
            "a leak": (CLEAN + "WARNING: ObjectDB instances leaked at exit\n", 0),
            "an exit code": (CLEAN, 1),
            "a timeout": (CLEAN, 124),
        }
        for name, (output, code) in cases.items():
            with self.subTest(name):
                self.assertTrue(load_check.problems(output, code), f"{name} passed the check")

    def test_runner_noise_and_allowed_lines_pass(self) -> None:
        noise = (
            "ALSA lib confmisc.c:855: cannot find card '0'\n"
            "WARNING: Property not found: application/boot_splash/fullsize\n"
        )
        self.assertEqual(load_check.problems(CLEAN + noise, 0), [])
        odd = CLEAN + "WARNING: my known oddity\n"
        self.assertTrue(load_check.problems(odd, 0))
        self.assertEqual(load_check.problems(odd, 0, allow=["my known oddity"]), [])

    def test_the_game_script_prints_what_the_check_reads(self) -> None:
        script = (ROOT / "tools" / "runtime_check" / "main.gd").read_text(encoding="utf-8")
        for marker in (load_check.OK, load_check.FAIL, load_check.DONE, load_check.LOADED.strip()):
            self.assertIn(marker, script)
        cpp = (ROOT / "src" / "register_types.cpp").read_text(encoding="utf-8")
        self.assertIn(load_check.LOADED.strip(), cpp, "the C++ prints the line the check looks for")
        self.assertIn(load_check.FLAG, cpp)


class AddonAndPresetTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def make_zip(self, members: dict[str, str]) -> Path:
        path = self.tmp / "plugin.zip"
        with zipfile.ZipFile(path, "w") as z:
            for name, text in members.items():
                z.writestr(name, text)
        return path

    def test_a_release_zip_gives_its_plugin_folder(self) -> None:
        zipped = self.make_zip(
            {"addons/my_plugin/my_plugin.gdextension": "[configuration]\n", "addons/my_plugin/bin/x": ""}
        )
        addon = load_check.unpack_addon(zipped, self.tmp)
        self.assertEqual(addon.name, "my_plugin")
        project = load_check.prepare(addon, self.tmp / "project")
        self.assertTrue((project / "addons" / "my_plugin" / "my_plugin.gdextension").is_file())
        self.assertTrue((project / "main.gd").is_file())

    def test_a_release_build_folder_becomes_a_plugin_whose_editor_loads_it(self) -> None:
        from tools.config_manager import config

        name = config.getPluginName()
        bin_dir = self.tmp / "bin" / "linux"
        bin_dir.mkdir(parents=True)
        (bin_dir / f"lib{name}.linux.template_release.x86_64.single.so").write_bytes(b"\x7fELF")
        addon = load_check.addon_from_build(self.tmp / "bin", self.tmp / "s")
        self.assertEqual(addon.name, name)
        self.assertTrue((addon / "bin" / "linux" / f"lib{name}.linux.template_release.x86_64.single.so").is_file())
        manifest = (addon / f"{name}.gdextension").read_text(encoding="utf-8")
        self.assertIn(f'linux.debug.x86_64 = "./bin/linux/lib{name}.linux.template_release.x86_64.single.so"', manifest)
        self.assertNotIn("template_debug", manifest, "a release-only build: the editor entries load it")
        self.assertNotIn("macos.release", manifest, "a library this build does not hold is left out")
        self.assertNotIn("windows.release", manifest)
        self.assertIn("template_debug", (ROOT / f"{name}.gdextension").read_text(encoding="utf-8"), "repo untouched")

    def test_a_build_folder_with_a_debug_build_keeps_the_manifest(self) -> None:
        from tools.config_manager import config

        name = config.getPluginName()
        (self.tmp / "bin" / "linux").mkdir(parents=True)
        (self.tmp / "bin" / "linux" / f"lib{name}.linux.template_debug.x86_64.single.so").write_bytes(b"x")
        addon = load_check.addon_from_build(self.tmp / "bin", self.tmp / "s")
        self.assertIn("template_debug", (addon / f"{name}.gdextension").read_text(encoding="utf-8"))
        with self.assertRaises(SystemExit):
            load_check.addon_from_build(self.tmp / "empty", self.tmp / "s2")

    def test_unsafe_or_unusable_zips_are_refused(self) -> None:
        with self.assertRaises(SystemExit):
            load_check.unpack_addon(self.make_zip({"../evil.gdextension": ""}), self.tmp)
        with self.assertRaises(SystemExit):
            load_check.unpack_addon(self.make_zip({"addons/x/readme.txt": ""}), self.tmp / "b")
        with self.assertRaises(SystemExit):
            load_check.unpack_addon(self.make_zip({"a/a.gdextension": "", "b/b.gdextension": ""}), self.tmp / "c")
        with self.assertRaises(SystemExit):
            load_check.unpack_addon(self.tmp / "missing", self.tmp)

    def test_every_preset_ci_uses_exists_with_its_path(self) -> None:
        project = ROOT / "tools" / "runtime_check"
        names = load_check.preset_names(project)
        sys.path.insert(0, str(ROOT / ".github" / "scripts"))
        check_build = importlib.import_module("check_build")

        targets = [("linux", a) for a in ("x86_64", "x86_32", "arm64", "arm32")]
        targets += [("windows", a) for a in ("x86_64", "x86_32", "arm64")]
        targets += [("macos", "universal"), ("web", "wasm32"), ("ios", "arm64")]
        targets += [("android", a) for a in load_check.ANDROID_ABIS]
        used = set()
        for platform, arch in targets:
            for threads in ("no", "yes") if platform == "web" else ("",):
                args = check_build.plan(platform, arch, threads)[1]
                used.add(args[args.index("--export") + 1])
        self.assertEqual(len(used), 12, "one preset per desktop architecture, two web, Android, iOS")
        for name in used:
            self.assertIn(name, names, f"CI exports the {name} preset")
            self.assertTrue(str(load_check.export_path(project, name)).startswith(str(project / "out")))
        with self.assertRaises(SystemExit):
            load_check.export_path(project, "Nintendo")
        presets = (project / "export_presets.cfg").read_text(encoding="utf-8")
        self.assertEqual(presets.count("variant/extensions_support=true"), 2, "both web presets load GDExtensions")

    def test_an_android_check_exports_only_its_abi(self) -> None:
        project = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, project)
        shutil.copy(ROOT / "tools" / "runtime_check" / "export_presets.cfg", project)
        load_check.restrict_android_abi(project, "x86")
        text = (project / "export_presets.cfg").read_text(encoding="utf-8")
        self.assertIn("architectures/x86=true", text)
        for other in ("armeabi-v7a", "arm64-v8a", "x86_64"):
            self.assertIn(f"architectures/{other}=false", text)

    def test_a_software_gpu_uniform_limit_is_runner_noise_only_on_swiftshader(self) -> None:
        chain = (
            "E/godot: ERROR: SceneShaderGLES3: Program linking failed:\n"
            "E/godot: Fragment shader active uniforms exceed GL_MAX_FRAGMENT_UNIFORM_VECTORS (261)\n"
            "E/godot: ERROR: Method/function failed.\n"
            "E/godot: WARNING: shader failed to compile, unable to bind shader.\n"
        )
        swiftshader = "I/godot: OpenGL API OpenGL ES 3.0 (OpenGL ES 3.0 SwiftShader 4.0.0.1) - Compatibility\n"
        self.assertEqual(load_check.problems(CLEAN + swiftshader + chain, None), [])
        self.assertTrue(load_check.problems(CLEAN + chain, None), "a real GPU with this error fails")
        other = "E/godot: ERROR: Something else broke.\n"
        self.assertTrue(load_check.problems(CLEAN + swiftshader + chain + other, None))


class TemplatesTest(unittest.TestCase):
    def test_release_tags_from_godot_versions(self) -> None:
        self.assertEqual(export_templates.release_tag("4.7.2.stable.official.ed1daf0bf"), "4.7.2-stable")
        self.assertEqual(export_templates.release_tag("4.8.rc3.official.abc"), "4.8-rc3")
        self.assertEqual(export_templates.release_tag("4.7.2.stable.arch_linux.ed1daf0bf"), "4.7.2-stable")
        with self.assertRaises(SystemExit):
            export_templates.release_tag("garbage")

    def test_only_the_platforms_files_are_picked(self) -> None:
        self.assertTrue(export_templates.wanted("templates/web_nothreads_release.zip", ["web"]))
        self.assertTrue(export_templates.wanted("templates/version.txt", ["linux"]))
        self.assertFalse(export_templates.wanted("templates/web_release.zip", ["linux"]))
        self.assertTrue(export_templates.wanted("templates/windows_release_arm64_console.exe", ["windows"]))
        self.assertFalse(export_templates.wanted("templates/ios.zip", ["macos"]))

    def test_a_ranged_read_gives_the_same_files(self) -> None:
        payload = io.BytesIO()
        with zipfile.ZipFile(payload, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("templates/version.txt", "4.7.2.stable")
            z.writestr("templates/linux_release.x86_64", b"\x7fELF" + bytes(range(256)) * 9000)
            z.writestr("templates/web_release.zip", os.urandom(6_000_000))  # incompressible, six blocks
        data = payload.getvalue()
        served: list[str] = []

        class Ranged(http.server.BaseHTTPRequestHandler):
            def do_HEAD(self) -> None:  # noqa: N802 (the base's name)
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()

            def do_GET(self) -> None:  # noqa: N802
                start, end = (int(x) for x in self.headers["Range"].removeprefix("bytes=").split("-"))
                served.append(self.headers["Range"])
                self.send_response(206)
                self.send_header("Content-Length", str(end - start + 1))
                self.end_headers()
                self.wfile.write(data[start : end + 1])

            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Ranged)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        remote = export_templates.RangeFile(f"http://127.0.0.1:{server.server_port}/t.tpz")
        with zipfile.ZipFile(io.BufferedReader(remote, buffer_size=export_templates.RangeFile.BLOCK)) as z:
            self.assertEqual(z.read("templates/linux_release.x86_64")[:4], b"\x7fELF")
            self.assertEqual(z.read("templates/version.txt"), b"4.7.2.stable")
        self.assertLess(remote.fetched, len(data), "the web template was never downloaded")
        self.assertTrue(served)


if __name__ == "__main__":
    unittest.main()
