"""Spaced review across every packet in this repo. Reads packets; writes only to the private store."""
from datetime import datetime
from pathlib import Path

from .packet import validate_packet
from .progress import ProgressStore
from .repo import repo_id
from .schedule import replay
from .walk import ask_view, is_stale, load_packet

DEFAULT_LIMIT = 5


def _load_packets(root: Path) -> tuple[dict[str, dict], list[str]]:
    """Every usable packet by slug, plus the slugs of malformed ones."""
    packets, skipped = {}, []
    for pfile in sorted((root / ".learn").glob("*/packet.json")):
        slug = pfile.parent.name
        try:
            packet = load_packet(root, slug)
            if validate_packet(packet):
                raise ValueError("invalid packet")
        except (OSError, ValueError, TypeError):  # TypeError: wrong JSON types inside the packet
            skipped.append(slug)
        else:
            packets[slug] = packet
    return packets, skipped


def plan_review(root: Path, store: ProgressStore, now: datetime, limit: int = DEFAULT_LIMIT) -> dict:
    packets, skipped = _load_packets(root)
    attempts = store.attempts_by_question(repo_id(root))
    due, upcoming = [], []
    # Starting from packets, not attempts, drops history for packets and questions that are gone.
    for slug, packet in packets.items():
        for q in packet["questions"]:
            schedule = replay(attempts.get((slug, q["id"]), []))
            if schedule is None or schedule.due is None:
                continue
            if schedule.is_due(now):
                due.append((schedule.due, slug, q))
            else:
                upcoming.append(schedule.due)
    due.sort(key=lambda item: item[0])
    chosen = due[:limit]
    stale = {slug: is_stale(root, packets[slug]) for slug in {slug for _, slug, _ in chosen}}
    return {
        "questions": [{"slug": slug, **ask_view(q), "stale": stale[slug]} for _, slug, q in chosen],
        "total_due": len(due),
        "next_due": min(upcoming).isoformat() if upcoming and not due else None,
        "skipped_packets": skipped,
    }
