"""Reads/writes tools/config.json. Run: imported by every tool, never directly.

tools/config.json is committed: what every clone of the plugin shares (name, target
version, build settings). This machine's Godot (`godotActivePath`, `savedGodotPaths`)
goes to tools/config.local.json, which git ignores: a teammate's setup never changes
the committed file, and nobody's paths reach the repository. An old config.json that
still holds them is read as before and loses them on the next save.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import TypedDict, cast

# Bootstrap so absolute imports work whether run as `python tools/foo.py` or `python -m tools.foo`
if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))


class SavedPathEntry(TypedDict):
    """Typed entry for a saved Godot path."""

    path: str
    version: str


class PluginConfigData(TypedDict, total=False):
    """Typed structure for config.json contents."""

    pluginName: str
    godotVersion: str
    godotActivePath: str
    savedGodotPaths: list[SavedPathEntry]
    godotProjectFolder: str
    ltoMode: str
    selectedBuildProfile: str
    extensionApiPath: str
    reloadable: bool
    editorTargetMode: str
    debugSymbols: str
    extraProjectFolders: list[str]


LOCAL_KEYS = ("godotActivePath", "savedGodotPaths")
LOCAL_FILE_NAME = "config.local.json"


def _get_config_path() -> Path:
    """Return CONFIG_PATH without creating an import cycle."""
    # Keep tools.paths as the single source of truth for paths
    from tools.paths import CONFIG_PATH  # noqa: WPS433 - lazy to break cycle

    return CONFIG_PATH


class _PluginConfig:
    def __init__(self, config_path: Path | None = None) -> None:
        self.config_path: Path = config_path if config_path is not None else _get_config_path()
        self.local_path: Path = self.config_path.with_name(LOCAL_FILE_NAME)

        # Use cast for empty list so Pyright knows it is list[SavedPathEntry] not list[Unknown]
        # NOTE: defaults match shipped tools/config.json (no build profile = the
        # whole Godot API, so no class is ever "missing"; hot reload off: a
        # GDExtension hot reload at a fresh project's first editor launch
        # corrupted the heap; empty project folder = test_project).
        self.data: PluginConfigData = {
            "pluginName": "plugin_name",
            "godotVersion": "4.7",
            "godotActivePath": "",
            "savedGodotPaths": cast(list[SavedPathEntry], []),
            "godotProjectFolder": "",
            "ltoMode": "none",
            "selectedBuildProfile": "none",
            "extensionApiPath": "godot-cpp/gdextension/extension_api-4-7.json",
            "reloadable": False,
            "editorTargetMode": "debug",
            "debugSymbols": "no",
            "extraProjectFolders": cast(list[str], []),
        }

        if self.config_path.exists():
            try:
                self._read_config()
            except (json.JSONDecodeError, OSError, UnicodeDecodeError) as e:
                print(f"Warning: config.json exists but unreadable ({e}), recreating.", file=sys.stderr)
                self._save_config()
        else:
            self._save_config()

    def _read_config(self) -> None:
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if not isinstance(loaded, dict):
                    raise json.JSONDecodeError("config root must be an object", "", 0)
                # Merge over defaults so missing keys (old configs) never KeyError.
                merged: PluginConfigData = cast(PluginConfigData, {**self.data, **loaded})
                self.data = merged
            self._read_local()
        except (json.JSONDecodeError, OSError, UnicodeDecodeError) as e:
            print(f"Warning: config.json corrupt ({e}), recreating defaults.", file=sys.stderr)
            self._save_config()

    def _read_local(self) -> None:
        """This machine's keys from config.local.json (they win over an old config.json)."""
        try:
            local = json.loads(self.local_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            return
        if isinstance(local, dict):
            for key in LOCAL_KEYS:
                if key in local:
                    self.data[key] = local[key]  # type: ignore[literal-required]

    @staticmethod
    def _write_json(path: Path, data: dict[str, object]) -> None:
        # Tmp file per process, so menu + SCons never share one.
        tmp_path = path.with_name(path.name + f".{os.getpid()}.tmp")
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
                f.write("\n")
            tmp_path.replace(path)
        finally:
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except OSError:
                pass

    def _save_config(self) -> None:
        """Saves config through a tmp file + replace, so a crash never leaves half JSON."""
        # Refuse backslash-named files on POSIX (a pasted Windows path gone wrong).
        if "\\" in str(self.config_path) and not self.config_path.is_absolute():
            print(f"Warning: refusing to write config to weird path: {self.config_path!r}", file=sys.stderr)
            return
        data: dict[str, object] = dict(self.data)
        shared = {k: v for k, v in data.items() if k not in LOCAL_KEYS}
        local = {k: data[k] for k in LOCAL_KEYS if k in data}
        try:
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            self._write_json(self.config_path, shared)
            if self.local_path.exists() or any(local.values()):
                self._write_json(self.local_path, local)
        except OSError as e:
            print(f"Error: could not save config.json: {e}", file=sys.stderr)

    def reload(self) -> None:
        """Reload configuration from disk into memory."""
        if self.config_path.exists():
            try:
                self._read_config()
            except (json.JSONDecodeError, OSError, UnicodeDecodeError):
                pass

    def getGodotVersion(self) -> str:
        """Target Godot version, e.g. '4.3'."""
        self.reload()
        val: object = self.data.get("godotVersion", "4.7")
        return str(val).strip() if isinstance(val, str) and val.strip() else "4.7"

    def setGodotVersion(self, new_version: str) -> None:
        """Saves the target version. Raises ValueError on 'abc'."""
        import re as _re

        cleaned = str(new_version).strip()
        if not _re.fullmatch(r"\d+\.\d+(\.\d+)?", cleaned):
            raise ValueError(f"godotVersion must look like '4.7', got {new_version!r}")
        self.data["godotVersion"] = cleaned
        self._save_config()

    def getPluginName(self) -> str:
        """Plugin folder name, e.g. 'my_plugin'."""
        self.reload()
        val: object = self.data.get("pluginName", "plugin_name")
        return str(val) if isinstance(val, str) and val else "plugin_name"

    def setPluginName(self, new_name: object) -> None:
        """Saves the plugin name. Must be lowercase letters, digits, underscore."""
        import re as _re

        if not isinstance(new_name, str):
            raise ValueError(f"pluginName must be a string, got {type(new_name).__name__}")
        cleaned = new_name.strip().lower()
        if not _re.fullmatch(r"[a-z0-9_]+", cleaned) or (cleaned and cleaned[0].isdigit()):
            raise ValueError(f"pluginName must be lowercase alnum+underscore, got {new_name!r}")
        self.data["pluginName"] = cleaned
        self._save_config()

    def getGodotProjectFolder(self) -> str:
        """Raw project folder string from config (empty means test_project)."""
        self.reload()
        val: object = self.data.get("godotProjectFolder", "")
        return str(val) if isinstance(val, str) else ""

    def setGodotProjectFolder(self, new_folder: str) -> None:
        """Saves the project folder string as-is (paths.py resolves it)."""
        self.data["godotProjectFolder"] = str(new_folder)
        self._save_config()

    def getLtoMode(self) -> str:
        """LTO mode: none, auto, thin or full."""
        self.reload()
        val: object = self.data.get("ltoMode", "none")
        mode = str(val).strip().lower() if isinstance(val, str) else "none"
        return mode if mode in ("none", "auto", "thin", "full") else "none"

    def setLtoMode(self, new_lto: str) -> None:
        """Saves the LTO mode. Raises ValueError on unknown values."""
        cleaned = str(new_lto).strip().lower()
        if cleaned not in ("none", "auto", "thin", "full"):
            raise ValueError(f"ltoMode must be one of none/auto/thin/full, got {new_lto!r}")
        self.data["ltoMode"] = cleaned
        self._save_config()

    def getSelectedBuildProfile(self) -> str:
        """Active build profile filename, or 'none' for all classes."""
        self.reload()
        val: object = self.data.get("selectedBuildProfile", "")
        return str(val) if isinstance(val, str) else ""

    def setSelectedBuildProfile(self, new_profile: str) -> None:
        """Saves the profile filename. Plain names only, no slashes."""
        cleaned = str(new_profile).strip()
        if cleaned != "none":
            # Guard traversal: only plain filenames allowed.
            if "/" in cleaned or "\\" in cleaned or ".." in cleaned:
                raise ValueError(f"Invalid build profile name: {new_profile!r}")
        self.data["selectedBuildProfile"] = cleaned
        self._save_config()

    def getExtensionApiPath(self) -> str:
        """Relative API file, e.g. 'godot-cpp/gdextension/extension_api-4-7.json'."""
        self.reload()
        val: object = self.data.get("extensionApiPath", "")
        return str(val) if isinstance(val, str) else ""

    def setExtensionApiPath(self, new_api_path: str) -> None:
        """Saves the API path string (paths.py validates it on read)."""
        self.data["extensionApiPath"] = str(new_api_path)
        self._save_config()

    def getReloadable(self) -> bool:
        """True when Godot hot-reloads the binary without an editor restart."""
        self.reload()
        val: object = self.data.get("reloadable", False)
        # Explicit parse: string "false" must NOT be truthy (bool("false") is True).
        if isinstance(val, bool):
            return val
        if isinstance(val, str):
            return val.strip().lower() in ("1", "true", "yes", "on")
        if isinstance(val, (int, float)):
            return val != 0
        return bool(val)

    def setReloadable(self, is_reloadable: bool) -> None:
        """Saves hot reload on/off."""
        self.data["reloadable"] = bool(is_reloadable)
        self._save_config()

    def getEditorTargetMode(self) -> str:
        """Editor binary flavor: 'debug' or 'release'."""
        self.reload()
        val: object = self.data.get("editorTargetMode", "debug")
        mode = str(val).strip().lower() if isinstance(val, str) else "debug"
        return mode if mode in ("debug", "release") else "debug"

    def setEditorTargetMode(self, mode: str) -> None:
        """Saves 'debug' or 'release'. Raises ValueError otherwise."""
        cleaned = str(mode).strip().lower()
        if cleaned not in ("debug", "release"):
            raise ValueError(f"editorTargetMode must be 'debug' or 'release', got {mode!r}")
        self.data["editorTargetMode"] = cleaned
        self._save_config()

    def getGodotActivePath(self) -> str:
        """Returns the active Godot engine executable path."""
        self.reload()
        return str(self.data.get("godotActivePath", ""))

    def setGodotActivePath(self, new_path: str) -> None:
        """Sets the active godotActivePath in configuration."""
        self.data["godotActivePath"] = str(new_path).strip()
        self._save_config()

    def getSavedGodotPaths(self) -> list[SavedPathEntry]:
        """Returns the saved Godot path dictionaries: [{'path': '...', 'version': '...'}, ...]"""
        self.reload()
        return self._coerce_saved_paths(self.data.get("savedGodotPaths", []))

    @staticmethod
    def _coerce_saved_paths(raw: object) -> list[SavedPathEntry]:
        """Coerce raw JSON into typed saved-path entries, dropping malformed ones."""
        result: list[SavedPathEntry] = []
        if not isinstance(raw, list):
            return result
        for entry in raw:
            if not isinstance(entry, dict):
                continue
            # Cast to dict[str, object] so get is typed as str -> object
            typed_entry = cast(dict[str, object], entry)
            path_val = typed_entry.get("path")
            ver_val = typed_entry.get("version")
            if isinstance(path_val, str) and isinstance(ver_val, str):
                result.append({"path": path_val, "version": ver_val})
            elif isinstance(path_val, str):
                ver_str = str(ver_val) if ver_val is not None else "Unknown"
                result.append({"path": path_val, "version": ver_str})
        return result

    @staticmethod
    def _normalize_saved_path(raw_path: object) -> str:
        """Normalize a saved Godot path for dedup/compare.

        Strips surrounding quotes/whitespace, expands ~/ and %VAR%/$VAR,
        drops trailing slashes. Returns "" for empty input.
        Case is preserved here (compare uses normcase); keep verbatim otherwise
        so stored strings stay human-readable.
        """
        import os as _os5

        if not isinstance(raw_path, str):
            return ""
        cleaned = raw_path.strip().strip('"').strip("'").strip()
        try:
            cleaned = _os5.path.expandvars(_os5.path.expanduser(cleaned)).strip()
        except (OSError, ValueError):
            pass
        # Drop trailing slashes and "/." dots, but keep roots (/, C:/, C:\, \\).
        while True:
            if len(cleaned) > 1 and (cleaned.endswith("/.") or cleaned.endswith("\\.")):
                cleaned = cleaned[:-2]
                continue
            if len(cleaned) > 1 and cleaned[-1] in ("/", "\\") and not cleaned.endswith(":/") and cleaned != "\\\\":
                cleaned = cleaned[:-1]
                continue
            break
        if not cleaned:
            return ""
        import re as _re_root

        if _re_root.fullmatch(r"[a-zA-Z]:", cleaned):
            return cleaned + "/"
        return cleaned

    @staticmethod
    def _paths_equal(a: str, b: str) -> bool:
        """Compare saved paths tolerant of case (Windows) and separators."""
        import os as _os6
        import re as _re6

        norm_a, norm_b = _os6.path.normcase(a), _os6.path.normcase(b)
        if norm_a == norm_b:
            return True

        # Windows-absolute paths compared on a POSIX host: normcase is identity
        # there, but C:\\Godot and c:\\godot are the same file on Windows.
        def _is_win(p: str) -> bool:
            return bool(_re6.match(r"^[a-zA-Z]:[\\/]", p)) or p.startswith("\\\\")

        if _is_win(a) and _is_win(b):

            def _norm(p: str) -> str:
                return p.replace("\\", "/").casefold()

            return _norm(a) == _norm(b)
        return False

    def addSavedGodotPath(self, new_path: str, version: str = "Unknown") -> None:
        """Adds or updates a path entry inside savedGodotPaths."""
        self.reload()
        typed_paths = self._coerce_saved_paths(self.data.get("savedGodotPaths", []))

        cleaned_path = self._normalize_saved_path(new_path)

        if not cleaned_path:
            return

        for entry in typed_paths:
            if self._paths_equal(entry["path"], cleaned_path):
                entry["path"] = cleaned_path
                entry["version"] = version
                self.data["savedGodotPaths"] = typed_paths
                self._save_config()
                return

        typed_paths.append({"path": cleaned_path, "version": version})
        self.data["savedGodotPaths"] = typed_paths
        self._save_config()

    def removeSavedGodotPath(self, path_to_remove: str) -> None:
        """
        Removes a path entry from savedGodotPaths.
        If the path being removed is currently active, clears godotActivePath to "".
        """
        self.reload()
        cleaned_remove = self._normalize_saved_path(path_to_remove)

        new_paths: list[SavedPathEntry] = []
        for item in self._coerce_saved_paths(self.data.get("savedGodotPaths", [])):
            if self._paths_equal(item["path"], cleaned_remove):
                continue
            new_paths.append(item)
        self.data["savedGodotPaths"] = new_paths

        active = self.data.get("godotActivePath")
        if isinstance(active, str) and self._paths_equal(active, cleaned_remove):
            self.data["godotActivePath"] = ""

        self._save_config()

    def getExtraProjectFolders(self) -> list[str]:
        """Extra Godot projects (a game, a demo) that get the built addon copied
        after every successful build (tools/sync_project_folders.py)."""
        self.reload()
        raw: object = self.data.get("extraProjectFolders", [])
        if not isinstance(raw, list):
            return []
        return [str(f).strip() for f in cast(list[object], raw) if str(f).strip()]

    def setExtraProjectFolders(self, folders: list[str]) -> None:
        """Saves the extra project folders (order kept, duplicates dropped)."""
        unique: list[str] = []
        for folder in folders:
            cleaned = str(folder).strip()
            if cleaned and cleaned not in unique:
                unique.append(cleaned)
        self.data["extraProjectFolders"] = unique
        self._save_config()

    def getDebugSymbols(self) -> str:
        """'yes' keeps debugger info in the binary, 'no' strips it."""
        self.reload()
        val: object = self.data.get("debugSymbols", "no")
        mode = str(val).strip().lower() if isinstance(val, str) else "no"
        return mode if mode in ("yes", "no") else "no"

    def setDebugSymbols(self, mode: object) -> None:
        """Saves yes/no. Accepts y/n/true/false/1/0 as well."""
        cleaned = str(mode).strip().lower() if isinstance(mode, str) else "no"
        # Accept y/n/true/false/1/0 aliases, store canonical yes/no.
        if cleaned in ("y", "yes", "true", "1", "on"):
            cleaned = "yes"
        elif cleaned in ("n", "no", "false", "0", "off"):
            cleaned = "no"
        else:
            raise ValueError(f"debugSymbols must be 'yes' or 'no', got {mode!r}")
        self.data["debugSymbols"] = cleaned
        self._save_config()


config = _PluginConfig()
