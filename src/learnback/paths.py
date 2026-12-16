"""Locations of Learnback's private, per-user data (never committed)."""
import os
from pathlib import Path


def learn_home() -> Path:
    home = Path(os.environ.get("LEARN_HOME") or Path.home() / ".learn")
    home.mkdir(parents=True, exist_ok=True)
    return home


def sessions_dir() -> Path:
    d = learn_home() / "sessions"
    d.mkdir(parents=True, exist_ok=True)
    return d


def active_dir() -> Path:
    d = learn_home() / "active"
    d.mkdir(parents=True, exist_ok=True)
    return d


def progress_db_path() -> Path:
    return learn_home() / "progress.db"
