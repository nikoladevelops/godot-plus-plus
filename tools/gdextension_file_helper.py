"""Edits the .gdextension manifest (targets, reloadable, icons). Run: imported by tools."""

from __future__ import annotations

import sys
from pathlib import Path

# Bootstrap so absolute imports work whether run as `python tools/foo.py` or `python -m tools.foo`
if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import filecmp
import os
import re

from tools.file_utils import atomic_write_text
from tools.paths import get_gdextension_file_path, get_plugin_dir


def sync_gdextension_to_target_project() -> None:
    """
    Copies the master source .gdextension file from the template workspace root
    into the active target Godot project's plugin folder if they differ or if it's missing.
    Also removes any stale Godot import cache (.import) files to force a clean re-import.
    Cross-OS: atomic copy, handles spaces/drives/locks.
    """
    source_path = get_gdextension_file_path()
    if not source_path.exists():
        print(f"Warning: master .gdextension not found at {source_path}, skipping sync.", file=sys.stderr)
        return

    # A CI runner has no target project: config.json may hold a developer's
    # machine path there, and creating it fails the release job (Permission denied).
    if os.environ.get("CI"):
        print("Skipping target project synchronization (CI/Runner environment detected).")
        return

    try:
        plugin_dir = get_plugin_dir()
        project_dir = plugin_dir.parent.parent
        if not project_dir.is_dir():
            print(f"Warning: target Godot project not found at {project_dir}, skipping manifest sync.", file=sys.stderr)
            return
        plugin_dir.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        print(f"Warning: could not create plugin dir: {e}", file=sys.stderr)
        return

    dest_path = plugin_dir / source_path.name
    import_file_path = dest_path.with_name(dest_path.name + ".import")

    try:
        needs_copy = True
        if dest_path.exists():
            try:
                needs_copy = not filecmp.cmp(str(source_path), str(dest_path), shallow=False)
            except OSError:
                needs_copy = True
    except OSError as e:
        print(f"Warning: could not compare manifests: {e}", file=sys.stderr)
        needs_copy = True

    if needs_copy:
        try:
            content = source_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:
            print(f"Warning: could not read master manifest {source_path}: {e}", file=sys.stderr)
            return
        try:
            atomic_write_text(dest_path, content)
        except OSError as e:
            print(f"Warning: could not sync manifest (locked?): {e}", file=sys.stderr)
            return
        print(f"Synced .gdextension manifest to target project: {dest_path}")

        try:
            if import_file_path.exists():
                import_file_path.unlink()
                print(f"Removed stale import cache: {import_file_path}")
        except OSError as e:
            print(f"Warning: Could not remove import file: {e}")


def purge_old_project_gdextension(old_name: str) -> None:
    """
    Safely purges the old plugin's .gdextension and .uid files from the target project directory
    to prevent file-locking conflicts or stale metadata when renaming.
    Guards glob metachars + traversal in old_name.
    """
    # Sanitize: only allow safe plugin names (lowercase alnum + underscore).
    if not re.fullmatch(r"[a-z0-9_]+", old_name):
        print(f"Warning: refusing to purge unsafe old plugin name: {old_name!r}", file=sys.stderr)
        return
    try:
        plugin_dir = get_plugin_dir().parent / old_name  # parent of plugin dir is addons/
    except OSError as e:
        print(f"Warning: could not resolve plugin dir: {e}", file=sys.stderr)
        return
    try:
        if not plugin_dir.exists():
            return
    except OSError:
        return

    for ext_file in plugin_dir.glob(f"{old_name}.gdextension*"):
        try:
            ext_file.unlink()
            print(f"Purged stale manifest file: {ext_file.name}")
        except OSError as e:
            print(f"Warning: Could not remove locked file {ext_file.name}: {e}")


def split_section_header(stripped: str) -> str | None:
    """Normalize a section header for comparison, or None if not a header.

    Tolerant of trailing `;` comments, inner whitespace (`[ libraries ]`),
    and case (`[LIBRARIES]`). Without this, a hand-commented `[libraries] ;
    note` silently disables all key rewrites in that section.
    """
    if not (stripped.startswith("[") and "]" in stripped):
        return None
    inner = stripped[1 : stripped.index("]")].strip().lower()
    if not inner or any(c in inner for c in "[]"):
        return None
    return f"[{inner}]"


def set_editor_target_mode(mode: str, file_path: Path | None = None, sync: bool = True) -> None:
    """
    Updates all `.debug` target entries in [libraries] and [dependencies] inside the
    .gdextension file to point to either 'template_debug' binaries (mode="debug")
    or 'template_release' binaries (mode="release").
    Only rewrites the key's own line (ignores ;-comments), atomic write.
    """
    if mode not in ("debug", "release"):
        raise ValueError(f"mode must be 'debug' or 'release', got {mode!r}")
    target_path = get_target_gdextension_path(file_path)

    if not target_path.exists():
        raise FileNotFoundError(f"GDExtension file not found at: {target_path}")

    try:
        # Preserve original newline style for read, normalize to LF on write
        # (repo enforces LF via .gitattributes).
        content = target_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise OSError(f"Could not read {target_path}: {e}") from e
    lines = content.splitlines()
    updated_lines = []

    current_section = ""
    # A [dependencies] value is a multi-line { "path": "" } block: its paths
    # belong to the key that opened it.
    in_debug_block = False

    def retarget(text: str) -> str:
        if mode == "release":
            return text.replace("template_debug", "template_release")
        return text.replace("template_release", "template_debug")

    for line in lines:
        stripped = line.strip()

        header = split_section_header(stripped)
        if header is not None:
            current_section = header
            in_debug_block = False
            updated_lines.append(line)
            continue

        if current_section in ("[libraries]", "[dependencies]"):
            # Skip ;-comments entirely (never rewrite commented examples).
            if stripped.startswith(";"):
                pass
            elif in_debug_block:
                line = retarget(line)
                if "}" in stripped:
                    in_debug_block = False
            elif "=" in line:
                key_part, value_part = line.split("=", 1)
                if ".debug" in key_part.strip():
                    line = retarget(line)
                    in_debug_block = "{" in value_part and "}" not in value_part
            elif "}" in stripped:
                in_debug_block = False

        updated_lines.append(line)

    atomic_write_text(target_path, "\n".join(updated_lines) + "\n")

    if sync:
        sync_gdextension_to_target_project()


def force_editor_target_to_release(file_path: Path | None = None) -> None:
    """
    Forces the .gdextension manifest to point all editor target bindings to
    'template_release' WITHOUT triggering synchronization. Safe for CI environments.
    """
    set_editor_target_mode("release", file_path=file_path, sync=False)


def _replace_or_insert_config_key(content: str, key: str, new_line: str, pattern: str) -> str:
    """Replace active (non-comment) key lines, else insert under [configuration] (CRLF-safe)."""
    lines = content.splitlines()
    out: list[str] = []
    replaced = False
    for line in lines:
        stripped = line.strip()
        # Match only active lines, never ;-comments.
        if not stripped.startswith(";") and re.match(pattern, stripped, flags=re.IGNORECASE):
            # Preserve leading whitespace.
            indent = line[: len(line) - len(line.lstrip())]
            out.append(f"{indent}{new_line}")
            replaced = True
        else:
            out.append(line)
    if replaced:
        return "\n".join(out) + "\n"
    # Insert under [configuration] header (tolerant: case, inner whitespace,
    # trailing comments). Falls back to prepending a fresh section.
    for i, line in enumerate(out):
        if split_section_header(line.strip()) == "[configuration]":
            out.insert(i + 1, new_line)
            return "\n".join(out) + "\n"
    return "[configuration]\n" + new_line + "\n\n" + "\n".join(out) + "\n"


def set_reloadable(reloadable: bool, file_path: Path | None = None, sync: bool = True) -> None:
    """
    Updates or inserts the `reloadable` key under [configuration]
    in the .gdextension manifest using strict lowercase booleans (reloadable = true / false).
    Ignores ;-commented examples, handles TRUE/FALSE case-insensitively, atomic write.
    """
    target_path = get_target_gdextension_path(file_path)

    if not target_path.exists():
        raise FileNotFoundError(f"GDExtension file not found at: {target_path}")

    try:
        content = target_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise OSError(f"Could not read {target_path}: {e}") from e
    value_str = "true" if reloadable else "false"

    updated_content = _replace_or_insert_config_key(
        content,
        "reloadable",
        f"reloadable = {value_str}",
        r"reloadable\s*=\s*(true|false)\b",
    )

    atomic_write_text(target_path, updated_content)
    if sync:
        sync_gdextension_to_target_project()


def get_target_gdextension_path(custom_path: Path | None = None) -> Path:
    """Utility to resolve custom_path or default to get_gdextension_file_path()."""
    return custom_path if custom_path is not None else get_gdextension_file_path()


def set_compatibility_minimum(min_version: str, file_path: Path | None = None) -> None:
    """
    Updates or inserts the `compatibility_minimum` key under [configuration]
    in the .gdextension manifest. Defaults to paths.get_gdextension_file_path().
    """
    target_path = get_target_gdextension_path(file_path)

    if not target_path.exists():
        raise FileNotFoundError(f"GDExtension file not found at: {target_path}")

    try:
        content = target_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise OSError(f"Could not read {target_path}: {e}") from e
    # Match active lines only; _replace helper handles comments.
    if re.search(r"(?m)^\s*compatibility_minimum\s*=\s*\"[^\"]*\"", content):
        updated_content = re.sub(
            r'(?m)^(\s*)compatibility_minimum\s*=\s*"[^"]*"',
            f'\\g<1>compatibility_minimum = "{min_version}"',
            content,
            count=1,
        )
        if not updated_content.endswith("\n"):
            updated_content += "\n"
    else:
        updated_content = _replace_or_insert_config_key(
            content,
            "compatibility_minimum",
            f'compatibility_minimum = "{min_version}"',
            r"compatibility_minimum\s*=\s*\"[^\"]*\"",
        )

    atomic_write_text(target_path, updated_content)
    sync_gdextension_to_target_project()


def update_section_in_gdextension(
    section_name: str, key_value_pairs: dict[str, str], file_path: Path | None = None
) -> None:
    """
    Safely replaces or appends a target section (e.g., [icons]) inside a .gdextension file.
    Header match is case/whitespace-insensitive; atomic write.
    """
    target_path = get_target_gdextension_path(file_path)

    if not target_path.exists():
        raise FileNotFoundError(f"GDExtension file not found at: {target_path}")

    try:
        lines = target_path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as e:
        raise OSError(f"Could not read {target_path}: {e}") from e

    new_lines: list[str] = []
    inside_target_section = False
    target_header_norm = f"[{section_name.strip().lower()}]"

    for line in lines:
        stripped = line.strip()
        # Header detection: case-insensitive, whitespace- and comment-tolerant.
        header = split_section_header(stripped)
        if header is not None:
            if header == target_header_norm:
                inside_target_section = True
                continue
            elif inside_target_section:
                inside_target_section = False

        if not inside_target_section:
            new_lines.append(line)

    clean_content = "\n".join(new_lines).rstrip()

    section_entries = [f'{key} = "{value}"' for key, value in sorted(key_value_pairs.items())]
    new_section_block = f"\n\n[{section_name}]\n" + "\n".join(section_entries) + "\n"

    final_content = clean_content + new_section_block
    atomic_write_text(target_path, final_content)
    sync_gdextension_to_target_project()


def update_icons_in_gdextension(icon_mappings: dict[str, str], file_path: Path | None = None) -> None:
    """
    Helper shortcut specifically for updating the [icons] section in a .gdextension file.
    """
    update_section_in_gdextension("icons", icon_mappings, file_path=file_path)
