"""Raw, local, unredacted session capture in ~/.learn/sessions (never committed)."""
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from . import paths
from .repo import branch_slug, current_branch, head_sha, repo_id


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", name) or "_"


def capture_path(session_id: str) -> Path:
    return paths.sessions_dir() / f"{_safe(session_id)}.jsonl"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


RETENTION_DAYS = 30
_PRIVATE_FILE = 0o600


def _write_line(path: Path, obj: dict) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, _PRIVATE_FILE)
    with os.fdopen(fd, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def ensure_session(session_id: str, root: Path) -> str:
    """Make sure a capture file exists for this session on the CURRENT branch; return its id.

    A session that switches branch rolls over to `<session_id>--<slug>`, so work on branch B
    never lands in branch A's packet.
    """
    branch = current_branch(root)
    slug = branch_slug(branch, head_sha(root))
    rid = repo_id(root)
    effective = session_id
    first = read_meta(session_id)
    if first and first.get("slug") != slug:
        effective = f"{session_id}--{slug}"
    if not capture_path(effective).exists():
        _write_line(capture_path(effective), {"type": "meta", "session_id": effective, "repo_id": rid,
                                              "repo_root": str(Path(root).resolve()), "branch": branch,
                                              "slug": slug})
    set_active(rid, slug, effective)
    return effective


def prune_old(days: int = RETENTION_DAYS) -> int:
    cutoff = time.time() - days * 86400
    removed = 0
    for f in paths.sessions_dir().glob("*.jsonl"):
        try:
            if f.stat().st_mtime < cutoff:
                f.unlink()
                removed += 1
        except OSError:
            continue
    return removed


def append_event(session_id: str, event: dict) -> None:
    _write_line(capture_path(session_id), {**event, "ts": _now()})


def _active_file(repo_id_: str, slug: str) -> Path:
    return paths.active_dir() / f"{repo_id_}__{_safe(slug)}"


def set_active(repo_id_: str, slug: str, session_id: str) -> None:
    _active_file(repo_id_, slug).write_text(session_id)


def get_active(repo_id_: str, slug: str) -> str | None:
    f = _active_file(repo_id_, slug)
    return f.read_text().strip() or None if f.exists() else None


def clear_active(repo_id_: str, slug: str) -> None:
    _active_file(repo_id_, slug).unlink(missing_ok=True)


def _lines(session_id: str) -> list[dict]:
    path = capture_path(session_id)
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def read_meta(session_id: str) -> dict:
    return next((l for l in _lines(session_id) if l.get("type") == "meta"), {})


def read_events(session_id: str) -> list[dict]:
    return [l for l in _lines(session_id) if l.get("type") != "meta"]


def sessions_for(repo_id_: str, slug: str) -> list[str]:
    files = sorted(paths.sessions_dir().glob("*.jsonl"), key=lambda p: p.stat().st_mtime)
    result = []
    for f in files:
        meta = read_meta(f.stem)
        if meta.get("repo_id") == repo_id_ and meta.get("slug") == slug:
            result.append(meta.get("session_id", f.stem))
    return result


def delete_session(session_id: str) -> None:
    capture_path(session_id).unlink(missing_ok=True)
