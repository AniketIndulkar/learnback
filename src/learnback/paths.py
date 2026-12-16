"""Locations of Learnback's private, per-user data (never committed). Directories are 0700."""
import os
from pathlib import Path

_PRIVATE_DIR = 0o700


def _private_dir(d: Path) -> Path:
    d.mkdir(parents=True, exist_ok=True, mode=_PRIVATE_DIR)
    os.chmod(d, _PRIVATE_DIR)
    return d


def learn_home() -> Path:
    return _private_dir(Path(os.environ.get("LEARN_HOME") or Path.home() / ".learn"))


def sessions_dir() -> Path:
    return _private_dir(learn_home() / "sessions")


def active_dir() -> Path:
    return _private_dir(learn_home() / "active")


def progress_db_path() -> Path:
    return learn_home() / "progress.db"
