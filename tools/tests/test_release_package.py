"""Release packaging: the CI manifest rewrite, the target-project sync on a
runner and the package check the release workflow runs before zipping."""

from __future__ import annotations

import os
import plistlib
import re
import shutil
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import apple_helpers, check_release_package, gdextension_file_helper
from tools.tests.helpers import ROOT


class ReleaseManifestTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.manifest = self.tmp / "plugin_name.gdextension"
        shutil.copy2(ROOT / "plugin_name.gdextension", self.manifest)

    def test_release_mode_rewrites_the_multi_line_dependencies_block(self) -> None:
        # A plugin's own [dependencies] (a third-party library it ships next to itself).
        text = self.manifest.read_text(encoding="utf-8").replace(
            "[icons]",
            '[dependencies]\nios.debug = {\n  "./bin/ios/libplugin_name.ios.template_debug.single.xcframework": ""\n}\n'
            'ios.release = {\n  "./bin/ios/libplugin_name.ios.template_release.single.xcframework": ""\n}\n\n[icons]',
        )
        self.manifest.write_text(text, encoding="utf-8")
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


ELF_MACHINE = {"x86_32": 3, "x86_64": 62, "arm32": 40, "arm64": 183}
PE_MACHINE = {"x86_32": 0x14C, "x86_64": 0x8664, "arm64": 0xAA64}
MACHO_CPU = {"x86_64": 0x01000007, "arm64": 0x0100000C}


def elf(arch: str, align: int = 16384) -> bytes:
    """A minimal ELF shared object header with one PT_LOAD of `align`."""
    if arch in ("x86_32", "arm32"):
        head = bytearray(52)
        head[0:6] = b"\x7fELF\x01\x01"
        struct.pack_into("<H", head, 18, ELF_MACHINE[arch])
        struct.pack_into("<I", head, 28, 52)
        struct.pack_into("<HH", head, 42, 32, 1)
        ph = bytearray(32)
        struct.pack_into("<I", ph, 0, 1)
        struct.pack_into("<I", ph, 28, align)
        return bytes(head + ph)
    head = bytearray(64)
    head[0:6] = b"\x7fELF\x02\x01"
    struct.pack_into("<H", head, 18, ELF_MACHINE[arch])
    struct.pack_into("<Q", head, 32, 64)
    struct.pack_into("<HH", head, 54, 56, 1)
    ph = bytearray(56)
    struct.pack_into("<I", ph, 0, 1)
    struct.pack_into("<Q", ph, 48, align)
    return bytes(head + ph)


def pe(arch: str) -> bytes:
    b = bytearray(0x48)
    b[0:2] = b"MZ"
    struct.pack_into("<I", b, 0x3C, 0x40)
    b[0x40:0x44] = b"PE\0\0"
    struct.pack_into("<H", b, 0x44, PE_MACHINE[arch])
    return bytes(b)


def macho(arch: str, platform: int, minos: str, install_name: str, old_style: bool = False) -> bytes:
    """A minimal 64-bit Mach-O dylib: LC_ID_DYLIB + LC_BUILD_VERSION (or, like the linker for
    a macOS target below 10.14, LC_VERSION_MIN_MACOSX)."""
    name = install_name.encode() + b"\0"
    name += b"\0" * (-len(name) % 8)
    id_cmd = struct.pack("<IIIIII", 0xD, 24 + len(name), 24, 0, 0, 0) + name
    major, minor = (int(x) for x in minos.split("."))
    if old_style:
        build = struct.pack("<IIII", 0x24 if platform == 1 else 0x25, 16, (major << 16) | (minor << 8), 0)
    else:
        build = struct.pack("<IIIIII", 0x32, 24, platform, (major << 16) | (minor << 8), 0, 0)
    header = struct.pack("<IIIIIIII", 0xFEEDFACF, MACHO_CPU[arch], 0, 6, 2, len(id_cmd) + len(build), 0, 0)
    return header + id_cmd + build


def fat(slices: list[tuple[str, bytes]]) -> bytes:
    out = bytearray(struct.pack(">II", 0xCAFEBABE, len(slices)))
    offset = 4096
    bodies = b""
    for arch, body in slices:
        out += struct.pack(">IIIII", MACHO_CPU[arch], 0, offset + len(bodies), len(body), 12)
        bodies += body
    return bytes(out + b"\0" * (offset - len(out)) + bodies)


WASM = b"\0asm\x01\0\0\0\x00\x0f\x08dylink.0\x01\x02\x00\x00\x00"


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
        text = manifest.read_text(encoding="utf-8")
        m = re.search(r'compatibility_minimum\s*=\s*"([^"]+)"', text)
        self.macos_min, self.ios_min = apple_helpers.apple_min_versions(m.group(1) if m else "")
        for section, rel in check_release_package.manifest_paths(text):
            path = self.addon / rel[2:]
            path.parent.mkdir(parents=True, exist_ok=True)
            arch = check_release_package.arch_in_name(path.name)
            if section == "icons":
                path.write_text("<svg/>", encoding="utf-8")
            elif rel.endswith(".so"):
                path.write_bytes(elf(arch or ""))
            elif rel.endswith(".dll"):
                path.write_bytes(pe(arch or ""))
            elif rel.endswith(".wasm"):
                path.write_bytes(WASM)
            elif rel.endswith(".xcframework"):
                self.write_framework(path / "ios-arm64", path.name.removesuffix(".xcframework"), "ios")
            elif rel.endswith(".framework"):
                self.write_framework(path.parent, path.name.removesuffix(".framework"), "macos")

    def write_framework(self, parent: Path, binary: str, platform: str) -> Path:
        fw = parent / f"{binary}.framework"
        fw.mkdir(parents=True, exist_ok=True)
        name = apple_helpers.framework_install_name(binary)
        if platform == "macos":
            data = fat(
                [
                    ("x86_64", macho("x86_64", 1, self.macos_min, name, old_style=True)),
                    ("arm64", macho("arm64", 1, "11.0", name)),
                ]
            )
            min_version = self.macos_min
        else:
            data = macho("arm64", 2, self.ios_min, name)
            min_version = self.ios_min
        (fw / binary).write_bytes(data)
        plist = apple_helpers.generate_info_plist(
            "plugin_name", platform, "template_release", "single", "com.t", min_version
        )
        plist_path = fw / apple_helpers.framework_plist_path(platform)
        plist_path.parent.mkdir(parents=True, exist_ok=True)
        plist_path.write_text(plist, encoding="utf-8")
        return fw / binary

    def bin_file(self, pattern: str) -> Path:
        return next((self.addon / "bin").rglob(pattern))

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

    def test_a_library_built_for_another_architecture_fails(self) -> None:
        self.bin_file("*linux*arm32*.so").write_bytes(elf("arm64"))  # the arm64 compiler of an arm runner
        self.bin_file("*windows*x86_32*.dll").write_bytes(pe("x86_64"))
        problems = "\n".join(check_release_package.check(self.addon))
        self.assertIn("built for arm64 (64-bit), named arm32", problems)
        self.assertIn("built for x86_64, named x86_32", problems)

    def test_64_bit_android_needs_16_kb_pages(self) -> None:
        self.bin_file("*android*arm64*.so").write_bytes(elf("arm64", align=4096))
        self.bin_file("*android*arm32*.so").write_bytes(elf("arm32", align=4096))  # 32-bit: 4 KB is fine
        problems = check_release_package.check(self.addon)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("Android 15 needs 16 KB", problems[0])

    def test_apple_binaries_follow_the_godot_minimums(self) -> None:
        mac = self.bin_file("*macos*.framework") / self.bin_file("*macos*.framework").name.removesuffix(".framework")
        mac.write_bytes(fat([("x86_64", macho("x86_64", 1, "26.0", "bin/macos/lib.dylib"))]))
        ios = self.bin_file("*ios*.framework")
        (ios / "Info.plist").write_text(
            (ios / "Info.plist").read_text(encoding="utf-8").replace("MinimumOSVersion", "LSMinimumSystemVersion"),
            encoding="utf-8",
        )
        problems = "\n".join(check_release_package.check(self.addon))
        self.assertIn("architectures ['x86_64'], expected ['arm64', 'x86_64']", problems)
        self.assertIn(f"needs macos 26.0, but the manifest's Godot runs on {self.macos_min}", problems)
        self.assertIn("install name 'bin/macos/lib.dylib'", problems)
        self.assertIn("Info.plist MinimumOSVersion is None", problems)

    def test_the_template_readme_and_licenses_warn_but_never_fail(self) -> None:
        shutil.copy2(ROOT / "README.md", self.addon / "README.md")
        shutil.copy2(ROOT / "LICENSE", self.addon / "LICENSE")
        self.assertEqual(check_release_package.check(self.addon), [], "a leftover never fails the package")
        notes = check_release_package.template_leftovers(self.addon)
        self.assertEqual(
            notes,
            [
                "LICENSE is still the Godot++ template's license (the Unlicense): replace it with your "
                "plugin's license",
                "README.md is still the Godot++ template's README: write your plugin's own",
            ],
        )
        (self.addon / "LICENSE").write_bytes((ROOT / "test_project" / "LICENSE").read_bytes())
        self.assertIn('LICENSE still says "Your Name"', "\n".join(check_release_package.template_leftovers(self.addon)))
        with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}), mock.patch("builtins.print") as out:
            self.assertEqual(check_release_package.main(["x", str(self.addon)]), 0)
        printed = [str(c.args[0]) for c in out.call_args_list]
        self.assertTrue(any(line.startswith("::warning title=Release package::") for line in printed), printed)

    def test_an_invalid_bundle_identifier_fails(self) -> None:
        # Xcode refuses an app whose framework identifier holds anything but A-Z a-z 0-9 - .
        # ("invalid CFBundleIdentifier ... com.gdextension.e2e_turret", Xcode 26.6).
        plist = self.addon / "bin/ios/libplugin_name.ios.template_release.single.xcframework/ios-arm64"
        plist = plist / "libplugin_name.ios.template_release.single.framework/Info.plist"
        text = plist.read_text(encoding="utf-8")
        text = re.sub(r"(<key>CFBundleIdentifier</key>\s*<string>)[^<]*", r"\g<1>com.gdextension.plugin_name", text)
        plist.write_text(text, encoding="utf-8")
        problems = "\n".join(check_release_package.check(self.addon))
        self.assertIn("CFBundleIdentifier 'com.gdextension.plugin_name'", problems)

    def test_a_macos_plist_outside_resources_fails(self) -> None:
        # Godot's macOS export reads <framework>/Resources/Info.plist only; any other one is
        # replaced by a generated plist ("Info.plist missing or invalid, new Info.plist generated").
        fw = self.addon / "bin/macos/libplugin_name.macos.template_release.single.framework"
        (fw / "Resources" / "Info.plist").rename(fw / "Info.plist")
        problems = "\n".join(check_release_package.check(self.addon))
        self.assertIn("no Resources/Info.plist in the framework", problems)

    def test_a_library_listed_as_its_own_dependency_warns(self) -> None:
        # Godot exports every [libraries] path and then every [dependencies] path again
        # (gdextension_export_plugin.h since 4.3): the iOS app got the framework twice.
        manifest = self.addon / "plugin_name.gdextension"
        self.assertEqual(check_release_package.manifest_warnings(manifest), [])
        text = manifest.read_text(encoding="utf-8").replace(
            "[icons]",
            "[dependencies]\nios.release = {\n"
            '  "./bin/ios/libplugin_name.ios.template_release.single.xcframework": ""\n}\n\n[icons]',
        )
        manifest.write_text(text, encoding="utf-8")
        self.assertEqual(check_release_package.check(self.addon), [], "a warning, never a failure")
        notes = check_release_package.manifest_warnings(manifest)
        self.assertEqual(len(notes), 1, notes)
        self.assertIn("./bin/ios/libplugin_name.ios.template_release.single.xcframework", notes[0])
        self.assertIn("[dependencies]", notes[0])

    def test_a_built_library_the_manifest_never_names_warns(self) -> None:
        # A newer workflow builds a platform (Android x86_32 in 2026-12) an older manifest does
        # not name: the library ships, and Godot never loads it.
        self.assertEqual(check_release_package.unnamed_binaries(self.addon), [])
        extra = self.addon / "bin/linux/libplugin_name.linux.template_release.rv64.single.so"
        extra.write_bytes(b"\x7fELF")
        notes = check_release_package.unnamed_binaries(self.addon)
        self.assertEqual(len(notes), 1, notes)
        self.assertIn(
            'linux.release.rv64 = "./bin/linux/libplugin_name.linux.template_release.rv64.single.so"', notes[0]
        )

    def test_a_plugins_own_files_are_silent(self) -> None:
        (self.addon / "README.md").write_text("# My Plugin\n", encoding="utf-8")
        (self.addon / "LICENSE.md").write_text("MIT License\n\nCopyright (c) 2026 Ada\n", encoding="utf-8")
        self.assertEqual(check_release_package.template_leftovers(self.addon), [])


class AppleMinimumsTest(unittest.TestCase):
    def test_bundle_identifiers_keep_to_apples_characters(self) -> None:
        for prefix, name, want in [
            ("com.gdextension", "plugin_name", "com.gdextension.plugin-name"),
            ("com.gdextension", "blastbullets2d", "com.gdextension.blastbullets2d"),
            ("com.my_studio", "my plugin", "com.my-studio.my-plugin"),
        ]:
            self.assertEqual(apple_helpers.apple_bundle_identifier(prefix, name), want)
            for platform in ("macos", "ios"):
                plist = plistlib.loads(
                    apple_helpers.generate_info_plist(name, platform, "template_release", "single", prefix).encode()
                )
                self.assertEqual(plist["CFBundleIdentifier"], want)

    def test_each_godot_version_and_newer_ones(self) -> None:
        self.assertEqual(apple_helpers.apple_min_versions("4.5"), ("10.13", "12.0"))
        self.assertEqual(apple_helpers.apple_min_versions("4.7.2"), ("10.13", "14.0"))
        self.assertEqual(apple_helpers.apple_min_versions("4.8"), ("11.0", "15.0"))
        self.assertEqual(apple_helpers.apple_min_versions("4.9"), ("11.0", "15.0"), "newer: the newest row")

    def test_plists_state_the_minimum_with_the_platform_key(self) -> None:
        mac = plistlib.loads(
            apple_helpers.generate_info_plist("p", "macos", "template_release", "single", "c", "10.13").encode()
        )
        ios = plistlib.loads(
            apple_helpers.generate_info_plist("p", "ios", "template_release", "single", "c", "14.0").encode()
        )
        self.assertEqual(mac["LSMinimumSystemVersion"], "10.13")
        self.assertEqual(ios["MinimumOSVersion"], "14.0")
        self.assertNotIn("LSMinimumSystemVersion", ios)


if __name__ == "__main__":
    unittest.main()
