"""Private progress store (~/.learn/progress.db). Never committed, never sent anywhere."""
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from . import paths

Result = Literal["correct", "partial", "missed"]

# Mastery rule (chosen by the project owner): strict on misses, partial credit for half-knowing.
MASTERED_THRESHOLD: float = 2.0
_GAIN: dict[str, float] = {"correct": 1.0, "partial": 0.5}


def update_strength(old: float, result: Result) -> float:
    """A miss resets to zero (relearn it); correct and partial answers build strength."""
    if result == "missed":
        return 0.0
    return old + _GAIN[result]


def normalize(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


_SCHEMA = """
CREATE TABLE IF NOT EXISTS concepts (id TEXT PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS aliases (alias TEXT PRIMARY KEY, concept_id TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS mastery (concept_id TEXT PRIMARY KEY, strength REAL NOT NULL);
CREATE TABLE IF NOT EXISTS attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, repo_id TEXT NOT NULL, slug TEXT NOT NULL,
    question_id TEXT NOT NULL, concept_id TEXT, result TEXT NOT NULL, ts TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS attempts_q ON attempts (repo_id, slug, question_id);
"""


class ProgressStore:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else paths.progress_db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path)
        self.db.executescript(_SCHEMA)

    def _find(self, keys: list[str]) -> str | None:
        for k in keys:
            row = self.db.execute("SELECT concept_id FROM aliases WHERE alias = ?", (k,)).fetchone()
            if row:
                return row[0]
        return None

    def upsert_concept(self, concept_id: str, name: str, aliases: list[str]) -> str:
        keys = [k for k in dict.fromkeys(normalize(x) for x in [concept_id, name, *aliases]) if k]
        canonical = self._find(keys) or (normalize(concept_id) or concept_id)
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO concepts (id, name) VALUES (?, ?)", (canonical, name))
            self.db.executemany("INSERT OR IGNORE INTO aliases (alias, concept_id) VALUES (?, ?)",
                                [(k, canonical) for k in keys])
        return canonical

    def _strength(self, concept_id: str) -> float:
        row = self.db.execute("SELECT strength FROM mastery WHERE concept_id = ?", (concept_id,)).fetchone()
        return row[0] if row else 0.0

    def record_attempt(self, repo_id: str, slug: str, question_id: str, concept_id: str | None,
                       result: Result, now: datetime | None = None) -> None:
        ts = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(timespec="seconds")
        with self.db:
            self.db.execute(
                "INSERT INTO attempts (repo_id, slug, question_id, concept_id, result, ts) VALUES (?,?,?,?,?,?)",
                (repo_id, slug, question_id, concept_id, result, ts))
            if concept_id:
                new = update_strength(self._strength(concept_id), result)
                self.db.execute("INSERT INTO mastery (concept_id, strength) VALUES (?, ?) "
                                "ON CONFLICT(concept_id) DO UPDATE SET strength = excluded.strength",
                                (concept_id, new))

    def is_mastered(self, concept_id: str) -> bool:
        row = self.db.execute("SELECT strength FROM mastery WHERE concept_id = ?", (concept_id,)).fetchone()
        return bool(row) and row[0] >= MASTERED_THRESHOLD

    def last_result(self, repo_id: str, slug: str, question_id: str) -> Result | None:
        row = self.db.execute(
            "SELECT result FROM attempts WHERE repo_id = ? AND slug = ? AND question_id = ? "
            "ORDER BY id DESC LIMIT 1", (repo_id, slug, question_id)).fetchone()
        return row[0] if row else None

    def attempts_by_question(self, repo_id: str) -> dict[tuple[str, str], list[tuple[datetime, Result]]]:
        """This repo's attempts, oldest first, keyed by (slug, question id)."""
        history: dict[tuple[str, str], list[tuple[datetime, Result]]] = {}
        for slug, question_id, ts, result in self.db.execute(
                "SELECT slug, question_id, ts, result FROM attempts WHERE repo_id = ? ORDER BY id", (repo_id,)):
            history.setdefault((slug, question_id), []).append((datetime.fromisoformat(ts), result))
        return history

    def has_attempts(self, repo_id: str, slug: str) -> bool:
        return self.db.execute("SELECT 1 FROM attempts WHERE repo_id = ? AND slug = ? LIMIT 1",
                               (repo_id, slug)).fetchone() is not None
