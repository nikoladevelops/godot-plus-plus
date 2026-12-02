"""Git helpers for the godot-cpp submodule. Run: imported by tools."""

from __future__ import annotations

import sys
from pathlib import Path

# Bootstrap so absolute imports work whether run as `python tools/foo.py` or `python -m tools.foo`
if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import subprocess

from tools.paths import PROJECT_ROOT, SUBMODULE_PATH


def run_git_command(args: list[str], cwd: Path | str | None = None, timeout: int = 60) -> tuple[bool, str]:
    """Run a Git command and return (success, output). Never raises."""
    # Convert Path objects to string if passed to cwd
    cwd_str = str(cwd) if cwd else None

    try:
        result = subprocess.run(
            ["git"] + args,
            cwd=cwd_str,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            check=False,
            timeout=timeout,
        )
        out = (result.stdout or "").strip()
        err = (result.stderr or "").strip()
        return result.returncode == 0, out or err
    except FileNotFoundError as e:
        return False, f"Failed to run git: {e}. Check that Git is installed and the path '{cwd_str}' exists."
    except subprocess.TimeoutExpired:
        return False, f"git {' '.join(args)} timed out after {timeout}s (offline/hung?)."
    except OSError as e:
        return False, f"Failed to run git in '{cwd_str}': {e}"


def check_godot_cpp_submodule_initialized() -> bool:
    """Check whether the godot_cpp submodule is initialized."""
    # In git submodules, .git can be a directory OR a file containing the gitdir pointer
    try:
        git_path = SUBMODULE_PATH / ".git"
        if not git_path.exists():
            return False
        # Verify checkout is non-empty (a .git pointer alone means not checked out).
        try:
            if not any(SUBMODULE_PATH.iterdir()):
                return False
        except OSError:
            return False
        return True
    except OSError:
        return False


def initialize_current_submodule_version() -> None:
    """Attempts to initialize the godot_cpp submodule."""
    print("Attempting to initialize godot-cpp submodule...\n")
    success, output = run_git_command(["submodule", "update", "--init", "--recursive"], cwd=PROJECT_ROOT)

    if not success:
        print("Failed to initialize godot-cpp submodule:")
        print(output)
        sys.exit(1)

    print("Successfully initialized godot-cpp submodule.\n")


def _default_remote_branch() -> str:
    """Detect remote default branch (origin/HEAD -> master/main), fallback master."""
    ok, out = run_git_command(["symbolic-ref", "refs/remotes/origin/HEAD"], cwd=SUBMODULE_PATH)
    if ok and out.strip():
        # e.g. refs/remotes/origin/main -> main
        return out.strip().rsplit("/", 1)[-1]
    # Probe common names without network.
    for cand in ("master", "main", "4.7", "4.x"):
        ok, _ = run_git_command(["show-ref", "--verify", f"refs/remotes/origin/{cand}"], cwd=SUBMODULE_PATH)
        if ok:
            return cand
    return "master"


def check_godot_cpp_has_updates() -> bool | None:
    """
    Fetches remote changes, displays local vs. remote commit hashes.
    Returns True if updates available, False if up-to-date, None if the
    fetch failed (offline/hung). None is distinct from up-to-date so callers don't
    print 'already latest' when they couldn't reach the remote.
    Distinguishes ahead (local newer) from behind (remote newer).
    """
    if not check_godot_cpp_submodule_initialized():
        print("Submodule is not initialized yet.")
        return False

    print("Fetching latest updates for godot-cpp...")

    # Fetch latest changes inside the submodule directory
    success, output = run_git_command(["fetch", "origin", "--prune"], cwd=SUBMODULE_PATH)
    if not success:
        print(f"Failed to fetch updates for submodule: {output}", file=sys.stderr)
        return None

    branch = _default_remote_branch()

    # Get local commit hash (full HEAD). An unborn HEAD (fresh/corrupt
    # submodule) yields an error string, not a hash, so bail out instead of
    # comparing garbage and reporting phantom updates.
    ok_local, local_commit = run_git_command(["rev-parse", "HEAD"], cwd=SUBMODULE_PATH)
    if not ok_local:
        print(f"Could not read local commit: {local_commit}", file=sys.stderr)
        return None

    # Get remote commit hash
    success, remote_commit = run_git_command(["rev-parse", f"origin/{branch}"], cwd=SUBMODULE_PATH)
    if not success:
        print(f"Could not reach remote 'origin/{branch}': {remote_commit}", file=sys.stderr)
        return None

    # Display status
    print(f"Current local commit : {local_commit[:12]}")
    print(f"Latest remote commit: {remote_commit[:12]} (origin/{branch})\n")

    if local_commit.strip() == remote_commit.strip():
        return False
    # Ahead/behind check: if remote is ancestor of local, local is ahead (no update).
    ok, _ = run_git_command(
        ["merge-base", "--is-ancestor", remote_commit.strip(), local_commit.strip()],
        cwd=SUBMODULE_PATH,
    )
    if ok:
        print("Local is ahead of remote (no update needed).")
        return False
    return True


def update_submodule_to_latest_master_commit() -> None:
    """Attempts to update the godot_cpp submodule to the latest remote default-branch commit."""
    branch = _default_remote_branch()
    print(f"Attempting to update godot-cpp submodule to latest origin/{branch} commit...\n")

    # Check for dirty tree first (checkout/pull would fail or merge unexpectedly).
    ok, status = run_git_command(["status", "--porcelain"], cwd=SUBMODULE_PATH)
    if ok and status.strip():
        print("Submodule has local changes; refusing to checkout/pull to avoid data loss.")
        print("Commit/stash them inside godot-cpp, then retry.")
        print(status)
        sys.exit(1)

    # Checkout the default branch inside the submodule
    success, output = run_git_command(["checkout", branch], cwd=SUBMODULE_PATH)
    if not success:
        print(f"Failed to checkout {branch} branch: {output}")
        sys.exit(1)

    # Pull fast-forward only (never create surprise merge commits).
    success, output = run_git_command(["pull", "--ff-only", "origin", branch], cwd=SUBMODULE_PATH)
    if not success:
        print(f"Failed to pull latest {branch} commits (diverged?): {output}")
        print("Resolve inside godot-cpp manually, then retry.")
        sys.exit(1)

    # Update nested submodules if godot-cpp has any
    success, output = run_git_command(["submodule", "update", "--init", "--recursive"], cwd=SUBMODULE_PATH)
    if not success:
        print(f"Warning: nested submodule update failed: {output}")

    print(f"Successfully updated godot-cpp submodule to latest origin/{branch}!\n")
