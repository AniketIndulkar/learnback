"""Turn raw local capture into redacted, committed, per-session fragments; build the /learn context."""
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import capture
from .redact import RedactionReport, load_config, redact_obj
from .repo import _git, base_ref, branch_slug, current_branch, head_sha, repo_id


@dataclass
class FragmentResult:
    written: list[Path] = field(default_factory=list)
    report: RedactionReport = field(default_factory=RedactionReport)


def _slug(root: Path) -> str:
    return branch_slug(current_branch(root), head_sha(root))


def packet_dir(root: Path, slug: str) -> Path:
    return root / ".learn" / slug


def _relative(path: str | None, root: Path) -> str | None:
    """Repo-relative path, or None for files outside the repo: they are not part of this change."""
    if not path:
        return None
    try:
        return str((root / path).resolve().relative_to(root.resolve()))
    except (ValueError, OSError):
        return None


def _strip(ev: dict) -> dict:
    return {k: v for k, v in ev.items() if k not in ("type", "ts")}


def _fragment(session_id: str, meta: dict, events: list[dict], root: Path) -> dict:
    files: list[str] = []
    for e in events:
        if e.get("type") == "file_change":
            rel = _relative(e.get("path"), root)
            if rel and rel not in files:
                files.append(rel)
    return {
        "session_id": session_id,
        "branch": meta.get("branch"),
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "files_changed": files,
        "commands": [e.get("command", "") for e in events if e.get("type") == "command"],
        "docs_read": [e.get("url") or e.get("query") for e in events
                      if e.get("type") == "doc_read" and (e.get("url") or e.get("query"))],
        "decisions": [_strip(e) for e in events if e.get("type") == "decision"],
        "concepts": [_strip(e) for e in events if e.get("type") == "concept"],
        "compactions": sum(1 for e in events if e.get("type") == "compaction"),
    }


def _free_name(directory: Path, stem: str) -> Path:
    candidate, n = directory / f"{stem}.json", 2
    while candidate.exists():
        candidate, n = directory / f"{stem}-{n}.json", n + 1
    return candidate


def write_fragments(root: Path) -> FragmentResult:
    result = FragmentResult()
    rid, slug = repo_id(root), _slug(root)
    cfg = load_config(root)
    out_dir = packet_dir(root, slug) / "sessions"
    date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    for sid in capture.sessions_for(rid, slug):
        frag, report = redact_obj(_fragment(sid, capture.read_meta(sid), capture.read_events(sid), root), cfg)
        out_dir.mkdir(parents=True, exist_ok=True)
        path = _free_name(out_dir, f"{date}-{capture._safe(sid)}")
        path.write_text(json.dumps(frag, indent=2, ensure_ascii=False) + "\n")
        result.written.append(path)
        result.report.merge(report)
        capture.delete_session(sid)
    if result.written:
        capture.clear_active(rid, slug)
    return result


def _local_capture(root: Path, slug: str) -> list[dict]:
    """Prompts and command output for /learn to read. Local only: never written to a fragment."""
    out = []
    for sid in capture.sessions_for(repo_id(root), slug):
        events = capture.read_events(sid)
        out.append({
            "session_id": sid,
            "prompts": [e.get("text", "") for e in events if e.get("type") == "prompt"],
            "commands": [{"command": e.get("command", ""), "output": e.get("output", "")}
                         for e in events if e.get("type") == "command"],
            "decisions": [_strip(e) for e in events if e.get("type") == "decision"],
            "concepts": [_strip(e) for e in events if e.get("type") == "concept"],
            "docs_read": [e.get("url") or e.get("query") for e in events if e.get("type") == "doc_read"],
        })
    return out


def _configured_base(root: Path) -> str | None:
    try:
        return json.loads((root / ".learn" / "config").read_text()).get("base_branch")
    except (OSError, ValueError, AttributeError):
        return None


def build_context(root: Path) -> dict:
    slug = _slug(root)
    pdir = packet_dir(root, slug)
    base = base_ref(root, _configured_base(root))
    fragments = []
    for f in sorted((pdir / "sessions").glob("*.json")) if (pdir / "sessions").is_dir() else []:
        try:
            fragments.append(json.loads(f.read_text()))
        except ValueError:
            continue
    packet_file = pdir / "packet.json"
    try:
        existing = json.loads(packet_file.read_text()) if packet_file.exists() else None
    except ValueError:
        existing = None
    return {
        "slug": slug,
        "branch": current_branch(root),
        "head_sha": head_sha(root),
        "base_ref": base,
        "diff_stat": _git(root, "diff", "--stat", f"{base}...HEAD") or "",
        "local_capture": _local_capture(root, slug),
        "fragments": fragments,
        "existing_packet": existing,
        "packet_path": f".learn/{slug}/.draft.json",
    }
