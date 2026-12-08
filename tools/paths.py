"""Single place for every path (project, plugin, manifest, profiles). Run: imported, never directly."""

from __future__ import annotations

import platform as _platform
import sys as _sys
from pathlib import Path

# Absolute path to the directory containing this script
TOOLS_DIR = Path(__file__).resolve().parent

# Absolute path to the project root (one directory up from tools)
PROJECT_ROOT = TOOLS_DIR.parent

# This is where the config json lives
CONFIG_PATH = TOOLS_DIR / "config.json"

# This is where godot-cpp submodule is
SUBMODULE_PATH = PROJECT_ROOT / "godot-cpp"

# This is where all extension_api json files are located
GDEXTENSION_APIS_PATH = SUBMODULE_PATH / "gdextension"

# This is where you put icons for your nodes and they automatically get transferred to your godot project
ICONS_SOURCE_DIR = PROJECT_ROOT / "icons"

# This is where the build profiles are stored
BUILD_PROFILES_DIR = PROJECT_ROOT / "build_profiles"

# This is where the SConstruct file for scons is
SCONSTRUCT_PATH = PROJECT_ROOT / "SConstruct"

# This is where your custom class reference xml files are located for doc tool generation
DOCS_SOURCE_DIR = PROJECT_ROOT / "doc_classes"

# This is where the register_types.cpp is
SRC_DIR = PROJECT_ROOT / "src"


_QUOTE_PAIRS = {'"': '"', "'": "'", "`": "`", "“": "”", "‘": "’", "«": "»", "‹": "›"}


def _strip_outer_quotes(text: str) -> str:
    """Strip matching outer quotes repeatedly, incl. Unicode drag-drop pairs.

    Handles '"path"', "'path'", '"\'path\'"', “...”, ‘...’, plus one-sided
    stray ASCII quotes. Shared by user-input and hand-edited-config paths.
    """
    cleaned = text.strip()
    for _ in range(4):
        if len(cleaned) >= 2 and cleaned[0] in _QUOTE_PAIRS and _QUOTE_PAIRS[cleaned[0]] == cleaned[-1]:
            cleaned = cleaned[1:-1].strip()
        elif len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in ("'", '"', "`"):
            cleaned = cleaned[1:-1].strip()
        else:
            break
    # Strip stray single leading/trailing ASCII quotes (pasted with quotes on one side).
    return cleaned.strip('"').strip("'").strip()


def normalize_user_path(user_input: object) -> Path | None:
    """
    Sanitize raw path input across Windows, macOS and Linux.

    Handles pasted paths with quotes, dragged folders with escaped spaces,
    tilde expansion and symlink resolution. Returns None for empty input.

    Used by Godot path and project selectors so behavior stays consistent.
    """
    if not isinstance(user_input, str):
        return None
    cleaned = _strip_outer_quotes(user_input)
    if not cleaned:
        return None
    # Expand %VAR% (Windows) and $VAR (POSIX) before anything else, so
    # %LOCALAPPDATA%/Godot and $HOME/Godot resolve instead of becoming
    # PROJECT_ROOT-relative garbage.
    import os as _os2
    import re as _re_env

    try:
        cleaned = _os2.path.expandvars(cleaned).strip()
    except (OSError, ValueError):
        pass
    # os.path.expandvars is a no-op for %NAME% on POSIX: expand Windows-style
    # vars manually so shared configs keep working cross-OS. Unknown vars stay
    # literal (foreign-OS entries are preserved, not mangled).
    if "%" in cleaned:

        def _pct_sub(m: _re_env.Match[str]) -> str:
            return _os2.environ.get(m.group(1), m.group(0))

        try:
            cleaned = _re_env.sub(r"%([^%/\s]+)%", _pct_sub, cleaned).strip()
        except (_re_env.error, OSError, ValueError):
            pass
    if not cleaned:
        return None
    # Re-strip: expansion may reveal quotes (e.g. VAR='"C:\x"').
    cleaned = _strip_outer_quotes(cleaned)
    if not cleaned:
        return None

    # UNC \\SERVER\share must survive shell-unescape: temporarily mask the
    # leading double-backslash, unescape the remainder, then restore.
    _unc_prefix = ""
    if cleaned.startswith("\\\\") and not cleaned.startswith("\\\\?\\"):
        _unc_prefix = "\\\\"
        cleaned = cleaned[2:]

    # Windows-looking paths (E:\...) keep their backslashes verbatim:
    # unescaping \; \# etc. would merge separators (E:\#p -> E:#p).
    # UNC remainder (after masking the leading \\) still gets shell escapes
    # collapsed (drag-drop "\ " -> " "), since the mask protects the prefix.
    import re as _re2

    _looks_windows = bool(_re2.match(r"^[a-zA-Z]:[\\/]", cleaned))
    if _platform.system() != "Windows" and not cleaned.startswith("\\\\?\\") and not _looks_windows:
        # Unescape common shell escapes from drag-drop: \ , \(, \), \[, \], \{, \}, \&, \#, \', \", \\
        # Careful: don't mangle legitimate backslashes before normal chars.
        # Skip entirely for \\?\ long-path prefix (unescaping would destroy it).
        cleaned = _re2.sub(r"\\([ \(\)\[\]\{\}&|'\"#;!~\\])", r"\1", cleaned)

    if _unc_prefix:
        cleaned = _unc_prefix + cleaned

    # Windows drives like E:\ look like a filename on Linux, so handle them
    # separately and keep the original form instead of mangling it.
    # Includes \\?\ long-path prefix (must not be resolved against PROJECT_ROOT).
    if is_absolute_cross_platform(cleaned) or cleaned.startswith("\\\\?\\"):
        from pathlib import PureWindowsPath

        if PureWindowsPath(cleaned).is_absolute() or cleaned.startswith("\\\\?\\"):
            try:
                # Never resolve() a \\?\ long-path prefix (resolving can strip it).
                if cleaned.startswith("\\\\?\\"):
                    return Path(cleaned).expanduser()
                if _platform.system() == "Windows":
                    return Path(cleaned).expanduser().resolve(strict=False)
                return Path(cleaned).expanduser()
            except (OSError, ValueError, RuntimeError):
                return Path(cleaned).expanduser()

    try:
        # strict=False lets missing drives like U:\ not raise an error
        return Path(cleaned).expanduser().resolve(strict=False)
    except (OSError, ValueError, RuntimeError):
        # Very odd paths like \\?\ can still fail, try without resolving
        try:
            return Path(cleaned).expanduser()
        except (OSError, ValueError, RuntimeError):
            return None


def is_absolute_cross_platform(path_str: str) -> bool:
    """Check if a path is absolute on any OS, including Windows drives on Linux."""
    import os as _os
    import re as _re

    from pathlib import PureWindowsPath

    if not path_str:
        return False
    # Windows long-path prefix \\?\C:\... and UNC \\?\UNC\... are absolute.
    if path_str.startswith("\\\\?\\") or path_str.startswith("//?/"):
        return True
    return (
        _os.path.isabs(path_str)
        or PureWindowsPath(path_str).is_absolute()
        or bool(_re.match(r"^[a-zA-Z]:[\\/]", path_str))
        or path_str.startswith("\\\\")
    )


def get_godot_project_dir() -> Path:
    """
    Returns the absolute Path to the active target Godot project directory
    (supports both absolute paths for external projects and relative workspace paths).
    """
    from tools.config_manager import config

    project_str = config.getGodotProjectFolder()

    if not project_str:
        return PROJECT_ROOT / "test_project"

    # Normalize hand-edited config: strip quotes/whitespace, expand ~/ and %VAR%/$VAR.
    import os as _os3

    project_str = _strip_outer_quotes(str(project_str))
    try:
        project_str = _os3.path.expandvars(_os3.path.expanduser(project_str))
    except (OSError, ValueError):
        pass
    if "%" in project_str:
        import re as _re_proj

        try:
            project_str = _re_proj.sub(
                r"%([^%/\s]+)%",
                lambda m: _os3.environ.get(m.group(1), m.group(0)),
                project_str,
            ).strip()
        except (_re_proj.error, OSError, ValueError):
            pass
    project_str = _strip_outer_quotes(project_str)
    if not project_str:
        return PROJECT_ROOT / "test_project"

    if is_absolute_cross_platform(project_str):
        from pathlib import PureWindowsPath

        # Don't let a Windows path like E:\ get mangled when this runs on Linux
        if PureWindowsPath(project_str).is_absolute() and _platform.system() != "Windows":
            try:
                return Path(project_str).expanduser()
            except (OSError, ValueError, RuntimeError):
                return Path(project_str)

        try:
            return Path(project_str).expanduser().resolve(strict=False)
        except (OSError, ValueError, RuntimeError):
            return Path(project_str).expanduser()

    # Relative paths are always based on the template folder, not where you ran python from.
    # Sibling-style relatives (../OtherProject) are legitimate for external projects:
    # resolve them against PROJECT_ROOT instead of silently falling back to test_project.
    # Absolute external projects stay allowed by design (handled above).
    try:
        workspace_resolved = (PROJECT_ROOT / Path(project_str)).resolve(strict=False)
    except (OSError, ValueError, RuntimeError):
        workspace_resolved = PROJECT_ROOT / Path(project_str)

    try:
        if workspace_resolved.exists():
            return workspace_resolved
    except OSError:
        pass

    return workspace_resolved


def sanitize_plugin_name(raw_name: object) -> str:
    """Enforce ^[a-z0-9_]+$ (same as setPluginName); fall back to plugin_name.

    Hand-edited config.json bypasses the setter, so 'My Plugin!', 'foo-bar',
    traversal, or empty values must not create 'addons/my plugin!' dirs.
    Falls back loudly (stderr) so typos are visible instead of silent.
    """
    import re as _re4

    raw = str(raw_name or "").strip()
    name = raw.lower()
    fallback = "plugin_name"
    if not name or name in (".", ".."):
        print(
            f"Warning: invalid pluginName {raw!r}, using fallback {fallback!r}.",
            file=_sys.stderr,
        )
        return fallback
    if not _re4.fullmatch(r"[a-z0-9_]+", name):
        print(
            f"Warning: invalid pluginName {raw!r} (use lowercase alnum+underscore), using fallback {fallback!r}.",
            file=_sys.stderr,
        )
        return fallback
    if name[0].isdigit():
        print(
            f"Warning: invalid pluginName {raw!r} (must not start with a digit), using fallback {fallback!r}.",
            file=_sys.stderr,
        )
        return fallback
    return name


def get_plugin_dir_for(plugin_name: object) -> Path:
    """Plugin folder for an explicit name (rename/new-name path).

    Single source of truth alongside get_plugin_dir(): same
    get_godot_project_dir()/addons/_sanitize rules, so callers never
    hand-build `addons/<name>` strings that drift across OSes.
    """
    return get_godot_project_dir() / "addons" / sanitize_plugin_name(plugin_name)


def get_plugin_dir() -> Path:
    """Returns the absolute Path to the plugin folder inside the selected active Godot project."""
    from tools.config_manager import config

    return get_plugin_dir_for(config.getPluginName())


def get_gdextension_file_path_for(plugin_name: object) -> Path:
    """Master manifest path for an explicit name (rename/new-name path).

    Same PROJECT_ROOT/_sanitize rules as get_gdextension_file_path().
    """
    return PROJECT_ROOT / f"{sanitize_plugin_name(plugin_name)}.gdextension"


def get_gdextension_file_path() -> Path:
    """Returns the absolute Path to the master source .gdextension manifest file in the workspace root template."""
    from tools.config_manager import config

    return get_gdextension_file_path_for(config.getPluginName())


def get_selected_extension_api_path() -> Path:
    """
    Returns the absolute Path to the active extension_api JSON file by combining
    PROJECT_ROOT with the relative path stored in config.
    """
    from tools.config_manager import config

    rel_path_str = config.getExtensionApiPath()
    if rel_path_str:
        import os as _os4

        # Normalize like get_godot_project_dir: strip quotes, expand ~/ and %VAR%/$VAR.
        rel_path_str = _strip_outer_quotes(str(rel_path_str))
        try:
            rel_path_str = _os4.path.expandvars(_os4.path.expanduser(rel_path_str))
        except (OSError, ValueError):
            pass
        if "%" in rel_path_str:
            import re as _re_api

            try:
                rel_path_str = _re_api.sub(
                    r"%([^%/\s]+)%",
                    lambda m: _os4.environ.get(m.group(1), m.group(0)),
                    rel_path_str,
                ).strip()
            except (_re_api.error, OSError, ValueError):
                pass
        rel_path_str = _strip_outer_quotes(rel_path_str)
        if not rel_path_str:
            return GDEXTENSION_APIS_PATH / "extension_api.json"
        # Guard traversal: extension API must stay inside workspace/godot-cpp.
        normalized = rel_path_str.replace("\\", "/")
        if ".." in normalized.split("/"):
            return GDEXTENSION_APIS_PATH / "extension_api.json"
        if is_absolute_cross_platform(rel_path_str):
            # Absolute-outside paths are rejected (unlike project dirs, which may
            # legitimately live anywhere): a stray absolute here would silently
            # point the build at foreign headers.
            try:
                _rel_check = Path(rel_path_str).resolve(strict=False)
                _root_check = GDEXTENSION_APIS_PATH.resolve(strict=False)
                _inside = _rel_check == _root_check or _root_check in _rel_check.parents
            except (OSError, ValueError, RuntimeError):
                _inside = False
            if not _inside:
                print(
                    f"Warning: extensionApiPath outside workspace ignored: {rel_path_str}",
                    file=_sys.stderr,
                )
                return GDEXTENSION_APIS_PATH / "extension_api.json"
            from pathlib import PureWindowsPath

            if PureWindowsPath(rel_path_str).is_absolute() and _platform.system() != "Windows":
                try:
                    return Path(rel_path_str).expanduser()
                except (OSError, ValueError, RuntimeError):
                    return Path(rel_path_str)
            try:
                return Path(rel_path_str).expanduser().resolve(strict=False)
            except (OSError, ValueError, RuntimeError):
                return Path(rel_path_str).expanduser()
        return PROJECT_ROOT / Path(rel_path_str)

    return GDEXTENSION_APIS_PATH / "extension_api.json"


def godot_project_problem(project: Path) -> str | None:
    """Why `project` (the configured Godot project folder) cannot be opened, or None."""
    if (project / "project.godot").is_file():
        return None
    where = project.relative_to(PROJECT_ROOT).as_posix() if project.is_relative_to(PROJECT_ROOT) else str(project)
    return (
        f"No Godot project at {where} (no project.godot). Point the Godot project folder at yours "
        "(python setup.py > Godot project folder), or restore the template's: git checkout -- test_project"
    )
