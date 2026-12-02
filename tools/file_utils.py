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
from collections.abc import Callable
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


def _on_rm_error(func: Callable[[str], object], path: str, _exc: object) -> None:
    """rmtree error handler: chmod + retry the failed op (fixes Windows read-only files)."""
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
        if sys.version_info >= (3, 12):
            shutil.rmtree(str(p), onexc=_on_rm_error)
        else:  # onexc is new in 3.12; onerror is deprecated there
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


def _flag(name: str) -> bool:
    import os

    return os.environ.get(name, "").strip().lower() not in ("", "0", "false", "no")


def is_scripted() -> bool:
    """GODOTPP_INTERACTIVE=1: the menus read their answers from a pipe, one line
    per prompt (`printf '3\\n1\\n' | GODOTPP_INTERACTIVE=1 python setup.py`)."""
    return _flag("GODOTPP_INTERACTIVE")


def is_non_interactive() -> bool:
    """True for CI, scripts and AI agents: GODOTPP_NONINTERACTIVE=1, CI=true, or
    no terminal on stdin (unless GODOTPP_INTERACTIVE=1 scripts the answers).
    Prompts are skipped and the screen is never cleared."""
    import os

    if is_scripted():
        return False
    flag = os.environ.get("GODOTPP_NONINTERACTIVE", "").strip().lower()
    if flag not in ("", "0", "false", "no"):
        return True
    if os.environ.get("CI", "").strip().lower() in ("1", "true", "yes"):
        return True
    try:
        return not sys.stdin.isatty()
    except (AttributeError, ValueError, OSError):
        return True


def safe_input(prompt: str = "") -> str | None:
    """input() that returns None on EOF/Ctrl+C instead of crashing (CI-safe).
    Non-interactive (is_non_interactive()): returns None at once, like EOF, so
    a tool never blocks on a pipe that stays open (an agent's or CI's stdin)."""
    if is_non_interactive():
        return None
    if is_scripted():
        return _read_scripted_line(prompt)
    try:
        return input(prompt)
    except (EOFError, KeyboardInterrupt, OSError, RuntimeError):
        # OSError: closed stdin (e.g. <&-). RuntimeError: lost sys.stdin.
        # Never traceback on prompt.
        print("", file=sys.stderr)
        return None


def _read_scripted_line(prompt: str) -> str | None:
    """One answer line from fd 0, read byte by byte: buffered input() would swallow
    the answers meant for the tool a menu starts next (it shares the pipe)."""
    import os

    print(prompt, end="", flush=True)
    raw = bytearray()
    try:
        while True:
            ch = os.read(0, 1)
            if not ch:
                if not raw:
                    print()
                    return None
                break
            if ch == b"\n":
                break
            raw += ch
    except OSError:
        return None
    line = raw.decode("utf-8", errors="replace").rstrip("\r")
    print(line)
    return line
