"""Cross-OS file helpers: atomic writes, robust rmtree, safe prompts.

All tools/ scripts must use these so behaviour is identical on
Windows / macOS / Linux regardless of spaces, drives, or locks.
"""
from __future__ import annotations

import os
import shlex
import shutil
import stat
import sys
from pathlib import Path


def atomic_write_text(path: Path | str, content: str, encoding: str = "utf-8") -> None:
    """Write text atomically (tmp + os.replace) so crashes never leave half files.

    Works on Windows (os.replace overwrites), handles spaces in paths,
    creates parent dirs automatically.
    """
    if not str(path).strip():
        raise ValueError("atomic_write_text: refusing empty path (would target CWD).")
    p = Path(path)
    if p.is_dir():
        raise ValueError(f"atomic_write_text: path is a directory, refusing: {p}")
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + f".{os.getpid()}.tmp")
    try:
        tmp.write_text(content, encoding=encoding)
        os.replace(str(tmp), str(p))
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass


def _on_rm_error(func, path, exc_info) -> None:  # noqa: ANN001, ANN202
    """onerror handler: chmod + retry the failed op (fixes Windows read-only files)."""
    try:
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
    except OSError:
        pass
    try:
        # Retry exactly the operation that failed. Calling rmtree() again here
        # would re-walk the whole subtree and can loop; func(path) is the
        # documented shutil onerror contract.
        func(path)
    except OSError:
        pass


def robust_rmtree(path: Path | str) -> None:
    """rmtree that handles read-only files (Windows), symlinks, missing dirs."""
    if not str(path).strip():
        raise ValueError("robust_rmtree: refusing empty path (would delete CWD).")
    p = Path(path)
    try:
        if p.is_symlink():
            # Never follow symlinked bin/: just unlink the link.
            p.unlink()
            return
        if not p.exists():
            return
        if p.is_file():
            try:
                p.unlink()
            except OSError:
                _on_rm_error(os.unlink, str(p), None)
            return
        shutil.rmtree(str(p), onerror=_on_rm_error)
    except OSError as e:
        raise OSError(f"Could not remove {p}: {e}") from e


def robust_copytree(src: Path | str, dst: Path | str) -> None:
    """copytree that works with spaces/drives.

    Note: symlinks=False (default) copies link *contents* (i.e. follows them).
    Sources with absolute symlinks (e.g. bin/ linking /home/u/.ssh) will bloat
    or leak into the copy, so callers packaging untrusted trees should pre-scan.
    Dangling links raise OSError.
    """
    if not str(src).strip() or not str(dst).strip():
        raise ValueError("robust_copytree: refusing empty src/dst path.")
    s = Path(src)
    d = Path(dst)
    # dirs_exist_ok=True (py3.8+) so re-runs don't crash; symlinks=False copies content.
    shutil.copytree(str(s), str(d), dirs_exist_ok=True, symlinks=False)


def quote_cmd(args: list[str]) -> str:
    """Shell-safe log string (handles spaces) without using shell=True."""
    try:
        return " ".join(shlex.quote(a) for a in args)
    except (ValueError, TypeError, AttributeError):
        return " ".join(f'"{a}"' if " " in str(a) else str(a) for a in args)


def safe_input(prompt: str = "") -> str | None:
    """input() that returns None on EOF/Ctrl+C instead of crashing (CI-safe)."""
    try:
        return input(prompt)
    except (EOFError, KeyboardInterrupt, OSError, RuntimeError):
        # OSError: closed stdin (e.g. <&-). RuntimeError: lost sys.stdin.
        # Never traceback on prompt.
        print("", file=sys.stderr)
        return None
