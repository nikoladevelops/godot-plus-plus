"""Web serving headers, the web export preset, config keys, the .gdextension
reloadable switch, icon import cleanup, extra project folders, the Godot link."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

from tools import export_web, link_godot, serve_web, sync_project_folders, update_icons
from tools.config_manager import _PluginConfig  # pyright: ignore[reportPrivateUsage]  # a config on a temp path
from tools.gdextension_file_helper import set_reloadable


class ServeWebTest(unittest.TestCase):
    def test_every_response_is_cross_origin_isolated_and_wasm_typed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "index.html").write_text("<html></html>", encoding="utf-8")
            Path(tmp, "index.wasm").write_bytes(b"\0asm")
            server = serve_web.make_server(Path(tmp), port=0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_address[1]}/"
                for name, mime in (("index.html", "text/html"), ("index.wasm", "application/wasm")):
                    with urllib.request.urlopen(base + name) as r:
                        self.assertEqual(r.headers["Cross-Origin-Opener-Policy"], "same-origin")
                        self.assertEqual(r.headers["Cross-Origin-Embedder-Policy"], "require-corp")
                        self.assertEqual(r.headers["Cache-Control"], "no-store")
                        self.assertTrue(r.headers["Content-Type"].startswith(mime), r.headers["Content-Type"])
            finally:
                server.shutdown()
                server.server_close()

    def test_missing_export_is_explained(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(serve_web.main([tmp, "--no-open"]), 2)


class ExportPresetTest(unittest.TestCase):
    def test_a_new_preset_turns_gdextension_support_on(self) -> None:
        block = export_web.preset_block(0, threads=False)
        found = export_web.find_web_preset(block)
        assert found is not None
        name, index, options = found
        self.assertEqual((name, index), (export_web.PRESET_NAME, 0))
        self.assertIn("variant/extensions_support=true", options)
        self.assertIn("variant/thread_support=false", options)

    def test_finds_the_web_preset_among_others(self) -> None:
        text = '[preset.0]\n\nname="Linux"\nplatform="Linux"\n\n[preset.0.options]\n\n' + export_web.preset_block(
            1, True
        )
        found = export_web.find_web_preset(text)
        assert found is not None
        self.assertEqual(found[1], 1)
        self.assertIn("variant/thread_support=true", found[2])
        self.assertIsNone(export_web.find_web_preset('[preset.0]\nname="Linux"\nplatform="Linux"\n'))


class ConfigTest(unittest.TestCase):
    def test_defaults_are_the_safe_ones(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = _PluginConfig(Path(tmp) / "config.json")
            self.assertFalse(cfg.getReloadable(), "hot reload is off by default")
            self.assertEqual(cfg.getSelectedBuildProfile(), "none", "the whole Godot API by default")
            self.assertEqual(cfg.getExtraProjectFolders(), [])

    def test_extra_folders_drop_blanks_and_duplicates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            cfg = _PluginConfig(path)
            cfg.setExtraProjectFolders(["../game", " ", "../game", "/abs/demo"])
            self.assertEqual(_PluginConfig(path).getExtraProjectFolders(), ["../game", "/abs/demo"])
            path.write_text(json.dumps({"extraProjectFolders": "not a list"}), encoding="utf-8")
            self.assertEqual(_PluginConfig(path).getExtraProjectFolders(), [])

    def test_shipped_config_matches_the_defaults(self) -> None:
        shipped = json.loads((Path(__file__).resolve().parents[1] / "config.json").read_text(encoding="utf-8"))
        self.assertIs(shipped["reloadable"], False)
        self.assertEqual(shipped["selectedBuildProfile"], "none")
        for key in ("godotActivePath", "savedGodotPaths"):
            self.assertNotIn(key, shipped, "this machine's Godot lives in config.local.json, never the committed file")

    def test_this_machines_godot_stays_out_of_the_committed_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            cfg = _PluginConfig(path)
            cfg.addSavedGodotPath("/home/ada/godot", "4.7")
            cfg.setGodotActivePath("/home/ada/godot")
            cfg.setGodotVersion("4.6")
            shared = json.loads(path.read_text(encoding="utf-8"))
            self.assertNotIn("/home/ada/godot", path.read_text(encoding="utf-8"))
            self.assertEqual(shared["godotVersion"], "4.6", "shared settings stay in config.json")
            local = json.loads((Path(tmp) / "config.local.json").read_text(encoding="utf-8"))
            self.assertEqual(local["godotActivePath"], "/home/ada/godot")
            again = _PluginConfig(path)
            self.assertEqual(again.getGodotActivePath(), "/home/ada/godot")
            self.assertEqual(again.getSavedGodotPaths(), [{"path": "/home/ada/godot", "version": "4.7"}])

    def test_an_old_config_with_paths_moves_them_out_on_the_next_save(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text(
                json.dumps({"godotActivePath": "/usr/bin/godot", "savedGodotPaths": [], "godotVersion": "4.5"}),
                encoding="utf-8",
            )
            cfg = _PluginConfig(path)
            self.assertEqual(cfg.getGodotActivePath(), "/usr/bin/godot", "an old config still finds its Godot")
            cfg.setGodotVersion("4.5")
            self.assertNotIn("godotActivePath", json.loads(path.read_text(encoding="utf-8")))
            self.assertEqual(_PluginConfig(path).getGodotActivePath(), "/usr/bin/godot")


class ReloadableTest(unittest.TestCase):
    def test_set_reloadable_rewrites_only_the_configuration_key(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "x.gdextension"
            manifest.write_text(
                '[configuration]\nentry_symbol = "x_init"\n; reloadable = true\nreloadable = true\n\n[libraries]\n',
                encoding="utf-8",
            )
            set_reloadable(False, manifest)
            text = manifest.read_text(encoding="utf-8")
            self.assertIn("\nreloadable = false\n", text)
            self.assertIn("; reloadable = true", text, "commented examples are left alone")
            self.assertEqual(text.count("reloadable = false"), 1)

    def test_the_template_manifest_ships_without_hot_reload(self) -> None:
        root = Path(__file__).resolve().parents[2]
        for manifest in root.glob("*.gdextension"):
            self.assertIn("reloadable = false", manifest.read_text(encoding="utf-8"), manifest.name)


class IconCleanupTest(unittest.TestCase):
    def test_only_the_plugins_icon_imports_are_dropped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dest, imported = Path(tmp, "icons"), Path(tmp, "imported")
            dest.mkdir()
            imported.mkdir()
            (dest / "OldIcon.svg").write_text("<svg/>", encoding="utf-8")
            for name in (
                "OldIcon.svg-1a2b.ctex",
                "MyIcon.svg-3c4d.ctex",
                "MyIcon.svg-3c4d.md5",
                "player.svg-9f9f.ctex",
            ):
                (imported / name).write_text("x", encoding="utf-8")
            update_icons.clean_destination_directory(dest, imported, {"MyIcon.svg"})
            self.assertEqual(
                sorted(p.name for p in imported.iterdir()), ["player.svg-9f9f.ctex"], "the game's SVG stays"
            )
            self.assertEqual(list(dest.iterdir()), [], "the icons folder is fresh")


class SyncFoldersTest(unittest.TestCase):
    def test_statuses(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp, "main", "addons", "myplugin")
            (source / "bin").mkdir(parents=True)
            (source / "bin" / "lib.so").write_text("lib", encoding="utf-8")
            game = Path(tmp, "game")
            game.mkdir()
            (game / "project.godot").write_text("", encoding="utf-8")
            not_godot = Path(tmp, "docs")
            not_godot.mkdir()
            folders = [str(game), str(not_godot), str(Path(tmp, "missing"))]
            with (
                mock.patch.object(sync_project_folders, "get_plugin_dir", return_value=source),
                mock.patch.object(sync_project_folders.config, "getExtraProjectFolders", return_value=folders),
            ):
                results = dict(sync_project_folders.sync_extra_project_folders(quiet=True))
            self.assertEqual(results[str(game)], "synced")
            self.assertTrue((game / "addons" / "myplugin" / "bin" / "lib.so").exists())
            self.assertEqual(results[str(not_godot)], "not a Godot project")
            self.assertEqual(results[str(Path(tmp, "missing"))], "missing")


class LinkGodotTest(unittest.TestCase):
    def test_link_points_at_the_selected_godot_and_is_replaced(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            godot = Path(tmp, "Godot_v4.7")
            godot.write_text("binary", encoding="utf-8")
            with mock.patch.object(link_godot, "LINK_DIR", Path(tmp, ".godot-bin")):
                target, how = link_godot.link_godot(str(godot))
                assert target is not None
                self.assertEqual(target.read_text(encoding="utf-8"), "binary", how)
                target2, _ = link_godot.link_godot(str(godot))  # twice: replaced, never an error
                self.assertEqual(target2, target)
                missing, why = link_godot.link_godot(str(Path(tmp, "nope")))
                self.assertIsNone(missing)
                self.assertIn("not found", why)


if __name__ == "__main__":
    unittest.main()


class ConfiguredProjectTest(unittest.TestCase):
    """editor, run and export-web open the configured Godot project folder, and say what
    to do when it holds no project (moved, deleted, mistyped)."""

    def test_a_moved_project_is_opened_and_a_missing_one_named(self) -> None:
        import shutil
        import tempfile
        from pathlib import Path
        from unittest import mock

        from tools import export_web, run_godot

        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        game = tmp / "game"
        game.mkdir()
        (game / "project.godot").write_text("config_version=5\n", encoding="utf-8")
        calls: list[list[str]] = []

        class Proc:
            pid = 1

            def __init__(self, cmd: list[str]) -> None:
                calls.append(cmd)

            def wait(self) -> int:
                return 0

        with (
            mock.patch("tools.paths.get_godot_project_dir", return_value=game),
            mock.patch.object(run_godot, "get_godot_project_dir", return_value=game),
            mock.patch.object(run_godot.subprocess, "Popen", Proc),
            mock.patch("builtins.print"),
        ):
            self.assertEqual(run_godot.main(["--editor"]), 0)
            self.assertEqual(export_web.project(), game)
        self.assertEqual(calls[0][1:4], ["--path", str(game), "--editor"])
        gone = tmp / "deleted"
        out: list[str] = []
        with (
            mock.patch.object(run_godot, "get_godot_project_dir", return_value=gone),
            mock.patch("builtins.print", side_effect=lambda *a, **k: out.append(" ".join(map(str, a)))),  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]
        ):
            self.assertEqual(run_godot.main([]), 2)
        self.assertIn("No Godot project at", out[0])
        self.assertEqual(len(calls), 1, "Godot is never started on a folder without a project")
