"""Git helpers: repo root, branch, slug, stable repo id."""
import hashlib
import re
import subprocess
from pathlib import Path

_BRANCH_PREFIXES = {"feature", "feat", "fix", "bugfix", "hotfix", "chore"}
_SLUG_MAX = 60


def _git(cwd: Path, *args: str) -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True)
    except (OSError, ValueError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def repo_root(cwd: Path) -> Path | None:
    if not Path(cwd).is_dir():
        return None
    out = _git(Path(cwd), "rev-parse", "--show-toplevel")
    return Path(out).resolve() if out else None


def current_branch(root: Path) -> str | None:
    out = _git(root, "symbolic-ref", "--quiet", "--short", "HEAD")
    return out or None


def head_sha(root: Path) -> str:
    return _git(root, "rev-parse", "HEAD") or "0" * 40


def branch_slug(branch: str | None, sha: str) -> str:
    if branch is None:
        return f"detached-{sha[:7]}"
    parts = branch.split("/", 1)
    if len(parts) == 2 and parts[0].lower() in _BRANCH_PREFIXES:
        branch = parts[1]
    slug = re.sub(r"[^a-z0-9]+", "-", branch.lower()).strip("-")
    return (slug or "branch")[:_SLUG_MAX].strip("-") or "branch"


def repo_id(root: Path) -> str:
    return hashlib.sha1(str(Path(root).resolve()).encode()).hexdigest()[:12]


def is_initialized(root: Path) -> bool:
    return (Path(root) / ".learn").is_dir()


def _ref_exists(root: Path, ref: str) -> bool:
    return _git(root, "rev-parse", "--verify", "--quiet", ref) is not None


def base_ref(root: Path, configured: str | None) -> str:
    if configured:
        return configured
    for ref in ("origin/main", "origin/master", "main", "master"):
        if _ref_exists(root, ref):
            return ref
    return "HEAD~1"
