"""python setup.py doctor and the SDK discovery `build` relies on: every case says
what it found or exactly what to install, and a found SDK is used without setup."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import build, doctor, link_godot
from tools.tests.helpers import ROOT

NDK = doctor.android_ndk_version()


def make_sdk(home: Path, *ndks: str, where: tuple[str, ...] = ("Android", "Sdk")) -> Path:
    sdk = home.joinpath(*where)
    (sdk / "platform-tools").mkdir(parents=True)
    for v in ndks:
        (sdk / "ndk" / v).mkdir(parents=True)
    return sdk


def make_emsdk(home: Path, version: str) -> Path:
    emsdk = home / "emsdk"
    (emsdk / "upstream" / "emscripten").mkdir(parents=True)
    (emsdk / "upstream" / "emscripten" / "emscripten-version.txt").write_text(f'"{version}"\n', encoding="utf-8")
    return emsdk


class AndroidTest(unittest.TestCase):
    def test_the_ndk_version_is_the_one_of_the_target_godot(self) -> None:
        self.assertRegex(NDK or "", r"^\d+\.\d+\.\d+$")
        self.assertEqual(doctor.android_ndk_version("4.5"), "28.1.13356709")
        self.assertEqual(doctor.android_ndk_version("4.7"), "29.0.14206865")
        self.assertRegex(doctor.godot_cpp_ndk_version(ROOT / "godot-cpp") or "", r"^\d+\.\d+\.\d+$")

    def test_nothing_installed_says_how_to_install(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            c = doctor.check_android({}, Path(tmp), "Linux")
        self.assertFalse(c.ok)
        self.assertIn(f'sdkmanager --install "ndk;{NDK}"', c.fix)
        self.assertIn("ANDROID_HOME", c.fix)

    def test_sdk_without_the_ndk_godot_cpp_uses_names_both(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            make_sdk(Path(tmp), "25.0.1")
            c = doctor.check_android({}, Path(tmp), "Linux")
        self.assertFalse(c.ok)
        self.assertIn(f"NDK {NDK}", c.detail)
        self.assertIn("25.0.1", c.detail)

    def test_default_folders_per_os_are_found_without_the_variable(self) -> None:
        layouts = {"Linux": ("Android", "Sdk"), "Darwin": ("Library", "Android", "sdk")}
        for system, where in layouts.items():
            with tempfile.TemporaryDirectory() as tmp:
                sdk = make_sdk(Path(tmp), NDK or "x", where=where)
                c = doctor.check_android({}, Path(tmp), system)
                self.assertTrue(c.ok, (system, c.detail))
                self.assertIn("ANDROID_HOME is not set", c.detail)
                self.assertEqual(doctor.find_android_sdk({}, Path(tmp), system), sdk)
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp) / "Local"
            make_sdk(local, NDK or "x", where=("Android", "Sdk"))
            self.assertTrue(doctor.check_android({"LOCALAPPDATA": str(local)}, Path(tmp), "Windows").ok)

    def test_the_variable_wins_and_is_not_nagged_about(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sdk = make_sdk(Path(tmp), NDK or "x", where=("custom",))
            c = doctor.check_android({"ANDROID_HOME": str(sdk)}, Path(tmp) / "elsewhere", "Linux")
        self.assertTrue(c.ok)
        self.assertNotIn("not set", c.detail)

    def test_build_sets_android_home_from_the_found_sdk(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sdk = make_sdk(Path(tmp), NDK or "x")
            env: dict[str, str] = {}
            with (
                mock.patch.object(Path, "home", return_value=Path(tmp)),
                mock.patch.object(build.pf, "system", return_value="Linux"),
            ):  # the Linux default folder, on every OS the tests run on
                done = build.use_found_sdks("android", env)
            self.assertEqual(env["ANDROID_HOME"], str(sdk))
            self.assertEqual(len(done), 1)
            env2 = {"ANDROID_HOME": "/mine"}
            with (
                mock.patch.object(Path, "home", return_value=Path(tmp)),
                mock.patch.object(build.pf, "system", return_value="Linux"),
            ):  # the Linux default folder, on every OS the tests run on
                self.assertEqual(build.use_found_sdks("android", env2), [])
            self.assertEqual(env2["ANDROID_HOME"], "/mine", "a set variable is never replaced")


class WebTest(unittest.TestCase):
    def test_emcc_on_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(doctor.check_web("4.7", "4.0.20", {}, Path(tmp), "Linux").ok)
            wrong = doctor.check_web("4.8", "4.0.20", {}, Path(tmp), "Linux")
            self.assertFalse(wrong.ok)
            self.assertIn("6.0.12", wrong.fix)

    def test_an_emsdk_in_the_home_folder_is_found_and_its_version_checked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            make_emsdk(Path(tmp), "4.0.20")
            self.assertTrue(doctor.check_web("4.7", None, {}, Path(tmp), "Linux").ok)
            mismatch = doctor.check_web("4.8", None, {}, Path(tmp), "Linux")
            self.assertFalse(mismatch.ok)
            self.assertIn("activate 6.0.12", mismatch.fix)

    def test_nothing_installed_gives_the_emsdk_commands_for_the_right_version(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            c = doctor.check_web("4.8", None, {}, Path(tmp), "Linux")
        self.assertFalse(c.ok)
        self.assertIn("./emsdk install 6.0.12 && ./emsdk activate 6.0.12", c.fix)

    def test_build_puts_a_found_emsdk_on_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            emsdk = make_emsdk(Path(tmp), "4.0.20")
            env = {"PATH": "/usr/bin"}
            with (
                mock.patch.object(Path, "home", return_value=Path(tmp)),
                mock.patch.object(build, "installed_emscripten", return_value=None),
            ):
                done = build.use_found_sdks("web", env)
            self.assertEqual(env["EMSDK"], str(emsdk))
            self.assertTrue(env["PATH"].startswith(str(emsdk)))
            self.assertTrue(env["PATH"].endswith("/usr/bin"), "the old PATH is kept")
            self.assertIn("4.0.20", done[0])


class ToolchainTest(unittest.TestCase):
    def which_none(self, _name: str) -> str | None:
        return None

    def test_apple_targets_off_a_mac_point_at_the_workflow(self) -> None:
        for target in ("macos", "ios"):
            c = doctor.platform_check(target, "Linux", self.which_none, {}, Path("/nowhere"), "4.7")
            self.assertFalse(c.ok)
            self.assertIn("build-plugin.yml", c.fix)
        osx = doctor.platform_check("macos", "Linux", self.which_none, {"OSXCROSS_ROOT": "/o"}, Path("/n"), "4.7")
        self.assertTrue(osx.ok)

    def test_windows_from_linux_needs_mingw(self) -> None:
        missing = doctor.platform_check("windows", "Linux", self.which_none, {}, Path("/n"), "4.7")
        self.assertFalse(missing.ok)
        self.assertIn("mingw", missing.fix.lower())
        found = doctor.platform_check(
            "windows", "Linux", lambda n: "/usr/bin/" + n if "mingw" in n else None, {}, Path("/n"), "4.7"
        )
        self.assertTrue(found.ok)

    def test_a_missing_toolchain_stops_the_build_before_scons(self) -> None:
        with (
            mock.patch.object(build, "host_platform", return_value="linux"),
            mock.patch.object(build, "toolchain_problem", return_value="Cannot build for macos here"),
            mock.patch.object(build, "run_scons_build") as scons,
            mock.patch("builtins.print"),
        ):
            self.assertEqual(build.main(["--platform", "macos"]), 2)
        scons.assert_not_called()

    def test_skip_toolchain_check_still_builds(self) -> None:
        with (
            mock.patch.object(build, "host_platform", return_value="linux"),
            mock.patch.object(build, "toolchain_problem", return_value="x"),
            mock.patch.object(build, "run_scons_build", return_value=0) as scons,
        ):
            self.assertEqual(build.main(["--platform", "macos", "--skip-toolchain-check"]), 0)
        scons.assert_called_once()

    def test_no_compiler_on_any_os_names_the_install(self) -> None:
        for system in ("Linux", "Darwin"):
            c = doctor.check_compiler(system, self.which_none)
            self.assertFalse(c.ok)
            self.assertTrue(c.fix)


class ReportTest(unittest.TestCase):
    def test_required_and_optional_items_read_differently(self) -> None:
        text = doctor.render(
            [
                doctor.Check("a", True, "found"),
                doctor.Check("b", False, "gone", "install b"),
                doctor.Check("c", False, "gone", "install c", required=False),
            ]
        )
        self.assertIn("[ok ] a: found", text)
        self.assertIn("[MISSING] b", text)
        self.assertIn("[missing (optional)] c", text)
        self.assertEqual(text.count("fix:"), 2)

    def test_every_os_has_install_lines_for_the_basics(self) -> None:
        for package in ("scons", "git", "compiler", "clang-format", "debugger"):
            for system in ("Windows", "Darwin", "Linux"):
                self.assertTrue(doctor.install_hint(package, system), (package, system))


class LinkNamesTest(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "symlinks: Linux and macOS")
    def test_both_names_point_at_godot_so_one_config_fits_every_os(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            godot = Path(tmp, "Godot")
            godot.write_text("binary", encoding="utf-8")
            with mock.patch.object(link_godot, "LINK_DIR", Path(tmp, ".godot-bin")):
                link_godot.link_godot(str(godot))
                for name in ("godot", "godot.exe"):
                    self.assertEqual(Path(tmp, ".godot-bin", name).read_text(encoding="utf-8"), "binary", name)


if __name__ == "__main__":
    unittest.main()
