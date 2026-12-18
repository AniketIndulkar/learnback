"""Walkthrough planning, recording and summary. All person-specific numbers are computed here, at walk time."""
import json
import math
import subprocess
from datetime import datetime
from pathlib import Path

from .progress import ProgressStore, Result
from .repo import repo_id

_MINUTES_PER_QUESTION = 1.5


def load_packet(root: Path, slug: str) -> dict:
    pfile = Path(root) / ".learn" / slug / "packet.json"
    if not pfile.exists():
        raise FileNotFoundError(f"no packet for {slug}; run /learn first")
    return json.loads(pfile.read_text())


def find_question(packet: dict, question_id: str) -> dict:
    q = next((q for q in packet.get("questions", []) if q.get("id") == question_id), None)
    if q is None:
        raise ValueError(f"unknown question id '{question_id}'")
    return q


def ask_view(q: dict) -> dict:
    """Only what is needed to ask the question. An allowlist, so new packet fields cannot leak answers."""
    keys = ("id", "kind", "prompt") + (("options",) if q.get("kind") == "trace" else ())
    return {k: q[k] for k in keys}


def reveal_question(root: Path, slug: str, question_id: str) -> dict:
    """The full question plus its concept's resources, so nobody has to open packet.json mid-walk."""
    packet = load_packet(root, slug)
    q = find_question(packet, question_id)
    concept = next((c for c in packet.get("concepts", []) if c.get("id") == q.get("concept_id")), {})
    return {**q, "resources": concept.get("resources", [])}


def _canonical_ids(store: ProgressStore, packet: dict) -> dict[str, str]:
    return {c["id"]: store.upsert_concept(c["id"], c.get("name", c["id"]), c.get("aliases", []))
            for c in packet.get("concepts", [])}


def is_stale(root: Path, packet: dict) -> bool:
    sha = packet.get("meta", {}).get("commit_sha", "")
    anc = subprocess.run(["git", "-C", str(root), "merge-base", "--is-ancestor", sha, "HEAD"],
                         capture_output=True, text=True)
    if not sha or anc.returncode != 0:
        return True
    diff = subprocess.run(["git", "-C", str(root), "diff", "--name-only", sha, "HEAD"],
                          capture_output=True, text=True)
    changed = set(diff.stdout.split())
    path_files = {f for step in packet.get("codebase_path", []) for f in step.get("files", [])}
    return bool(changed & path_files)


def _novelty(unmastered_share: float) -> str:
    if unmastered_share < 0.34:
        return "low"
    if unmastered_share < 0.67:
        return "medium"
    return "high"


def plan_walk(root: Path, store: ProgressStore, slug: str) -> dict:
    packet = load_packet(root, slug)
    canon = _canonical_ids(store, packet)
    rid = repo_id(root)
    questions, skipped = [], 0
    for q in packet.get("questions", []):
        if q.get("kind") == "concept" and q.get("concept_id") in canon:
            done = store.is_mastered(canon[q["concept_id"]])
        else:
            done = store.last_result(rid, slug, q["id"]) == "correct"
        if done:
            skipped += 1
        else:
            questions.append(ask_view(q))
    concepts = list(canon.values())
    share = (sum(not store.is_mastered(c) for c in concepts) / len(concepts)) if concepts else 0.0
    return {
        "slug": slug,
        "novelty": _novelty(share) if concepts else "low",
        "est_minutes": math.ceil(len(questions) * _MINUTES_PER_QUESTION),
        "questions": questions,
        "skipped": skipped,
        "stale": is_stale(root, packet),
    }


def record_answer(root: Path, store: ProgressStore, slug: str, question_id: str, result: Result,
                  now: datetime | None = None) -> None:
    packet = load_packet(root, slug)
    q = find_question(packet, question_id)
    canon = _canonical_ids(store, packet)
    store.record_attempt(repo_id(root), slug, question_id, canon.get(q.get("concept_id")), result, now)


def summarize(root: Path, store: ProgressStore, slug: str) -> dict:
    packet = load_packet(root, slug)
    canon = _canonical_ids(store, packet)
    solid, weak = [], []
    for c in packet.get("concepts", []):
        (solid if store.is_mastered(canon[c["id"]]) else weak).append(c.get("name", c["id"]))
    return {
        "solid": solid,
        "weak": weak,
        "learning_debt": len(plan_walk(root, store, slug)["questions"]),
        "walked": store.has_attempts(repo_id(root), slug),
    }
