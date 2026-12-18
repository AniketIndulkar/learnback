import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from learnback.progress import ProgressStore
from learnback.review import plan_review
from learnback.walk import load_packet, plan_walk, record_answer, summarize

T0 = datetime(2020, 1, 1, 12, 0, tzinfo=timezone.utc)
TRACE, DECISION, CONCEPT = "q-trace-1", "q-decision-1", "q-concept-1"


def day(n: float) -> datetime:
    return T0 + timedelta(days=n)


@pytest.fixture
def store(learn_home) -> ProgressStore:
    return ProgressStore()


def add_packet(repo: Path, slug: str, **meta) -> Path:
    data = load_packet(repo, "main")
    data["meta"].update(slug=slug, **meta)
    pfile = repo / ".learn" / slug / "packet.json"
    pfile.parent.mkdir()
    pfile.write_text(json.dumps(data))
    return pfile


def asked(plan: dict) -> list[tuple[str, str]]:
    return [(q["slug"], q["id"]) for q in plan["questions"]]


def test_nothing_attempted_means_nothing_scheduled(packet_repo, store):
    assert plan_review(packet_repo, store, now=day(0)) == {
        "questions": [], "total_due": 0, "next_due": None, "skipped_packets": []}


@pytest.mark.parametrize("offset, due", [(-1, 0), (0, 1), (1, 1)])
def test_due_boundary(packet_repo, store, offset, due):
    record_answer(packet_repo, store, "main", TRACE, "correct", now=T0)
    plan = plan_review(packet_repo, store, now=day(2) + timedelta(seconds=offset))
    assert plan["total_due"] == len(plan["questions"]) == due
    assert plan["next_due"] == (None if due else "2020-01-03T12:00:00+00:00")


def test_question_the_walk_skips_still_comes_up(packet_repo, store):
    record_answer(packet_repo, store, "main", TRACE, "correct", now=T0)
    for _ in range(2):
        record_answer(packet_repo, store, "main", CONCEPT, "correct", now=T0)
    assert [q["id"] for q in plan_walk(packet_repo, store, "main")["questions"]] == [DECISION]
    assert asked(plan_review(packet_repo, store, now=day(2))) == [("main", TRACE), ("main", CONCEPT)]


def test_every_packet_most_overdue_first_with_limit(packet_repo, store):
    add_packet(packet_repo, "other")
    record_answer(packet_repo, store, "main", TRACE, "correct", now=day(2))
    record_answer(packet_repo, store, "other", DECISION, "missed", now=day(0))
    record_answer(packet_repo, store, "main", CONCEPT, "partial", now=day(1))
    record_answer(packet_repo, store, "other", TRACE, "correct", now=day(50))
    plan = plan_review(packet_repo, store, now=day(10))
    assert asked(plan) == [("other", DECISION), ("main", CONCEPT), ("main", TRACE)]
    limited = plan_review(packet_repo, store, now=day(10), limit=2)
    assert asked(limited) == [("other", DECISION), ("main", CONCEPT)] and limited["total_due"] == 3


def test_default_limit_is_five(packet_repo, store):
    add_packet(packet_repo, "other")
    for slug in ("main", "other"):
        for qid in (TRACE, DECISION, CONCEPT):
            record_answer(packet_repo, store, slug, qid, "correct", now=T0)
    plan = plan_review(packet_repo, store, now=day(3))
    assert len(plan["questions"]) == 5 and plan["total_due"] == 6


def test_other_repos_attempts_are_ignored(packet_repo, store):
    store.record_attempt("another-repo", "main", TRACE, None, "correct", now=T0)
    assert plan_review(packet_repo, store, now=day(9))["total_due"] == 0


def test_deleted_packets_and_questions_are_skipped(packet_repo, store):
    gone = add_packet(packet_repo, "gone")
    record_answer(packet_repo, store, "gone", TRACE, "correct", now=T0)
    record_answer(packet_repo, store, "main", TRACE, "correct", now=T0)
    record_answer(packet_repo, store, "main", DECISION, "correct", now=T0)
    gone.unlink()
    pfile = packet_repo / ".learn/main/packet.json"
    data = json.loads(pfile.read_text())
    data["questions"] = [q for q in data["questions"] if q["id"] != DECISION]
    pfile.write_text(json.dumps(data))
    plan = plan_review(packet_repo, store, now=day(5))
    assert asked(plan) == [("main", TRACE)] and plan["total_due"] == 1 and plan["skipped_packets"] == []
    assert plan_review(packet_repo, store, now=day(1))["next_due"] == "2020-01-03T12:00:00+00:00"


@pytest.mark.parametrize("content", [
    b"not json{", b"\xff\xfe\x00", b"[]", b"{}",
    b'{"meta": [], "concepts": null, "questions": [1]}',
    b'{"meta": {}, "concepts": [{"id": ["unhashable"]}], "questions": []}',
])
def test_malformed_packet_does_not_break_the_others(packet_repo, store, content):
    bad = add_packet(packet_repo, "broken")
    for slug in ("broken", "main"):
        record_answer(packet_repo, store, slug, TRACE, "correct", now=T0)
    bad.write_bytes(content)
    plan = plan_review(packet_repo, store, now=day(5))
    assert asked(plan) == [("main", TRACE)] and plan["skipped_packets"] == ["broken"]


def test_stale_flag_is_per_question(packet_repo, store):
    head = subprocess.run(["git", "-C", str(packet_repo), "rev-parse", "HEAD"], capture_output=True, text=True,
                          check=True).stdout.strip()
    add_packet(packet_repo, "fresh", commit_sha=head)
    for slug in ("main", "fresh"):
        record_answer(packet_repo, store, slug, TRACE, "correct", now=T0)
    plan = plan_review(packet_repo, store, now=day(5))
    assert {q["slug"]: q["stale"] for q in plan["questions"]} == {"main": True, "fresh": False}


def test_missed_review_updates_mastery_and_returns_to_debt(packet_repo, store):
    for qid in (TRACE, CONCEPT, CONCEPT):
        record_answer(packet_repo, store, "main", qid, "correct", now=T0)
    assert summarize(packet_repo, store, "main")["learning_debt"] == 1
    record_answer(packet_repo, store, "main", TRACE, "missed", now=day(2))
    record_answer(packet_repo, store, "main", CONCEPT, "missed", now=day(2))
    after = summarize(packet_repo, store, "main")
    assert after["learning_debt"] == 3 and "Certificate pinning" in after["weak"]


# --- CLI. Attempts are dated 2020, so they are due whatever the real clock says. ---

def test_cli_review_flow_without_leaks_or_repo_writes(packet_repo, store, run_cli):
    def snapshot():
        return {p: p.read_bytes() for p in packet_repo.rglob("*") if p.is_file() and ".git" not in p.parts}

    before = snapshot()
    for qid in (TRACE, DECISION, CONCEPT):
        record_answer(packet_repo, store, "main", qid, "correct", now=T0)
    out = run_cli(["review", "plan"], cwd=packet_repo).stdout
    by_kind = {q["kind"]: set(q) for q in json.loads(out)["questions"]}
    base = {"slug", "id", "kind", "prompt", "stale"}
    assert by_kind == {"trace": base | {"options"}, "decision": base, "concept": base}
    for q in load_packet(packet_repo, "main")["questions"]:
        for secret in ("reference_answer", "explanation", "pointer"):
            assert secret not in out and q.get(secret, secret) not in out

    target = ["--slug", "main", "--question", TRACE]
    assert json.loads(run_cli(["review", "reveal", *target], cwd=packet_repo).stdout)["answer_index"] == 1
    assert run_cli(["review", "record", *target, "--result", "correct"], cwd=packet_repo).exit_code == 0
    plan = json.loads(run_cli(["review", "plan", "--limit", "1"], cwd=packet_repo).stdout)
    assert plan["total_due"] == 2 and asked(plan) == [("main", DECISION)]
    assert snapshot() == before


@pytest.mark.parametrize("args, message", [
    (["--slug", "main", "--question", "zz"], "unknown question id 'zz'"),
    (["--slug", "nope", "--question", TRACE], "no packet for nope"),
])
def test_cli_review_clear_errors(packet_repo, store, run_cli, args, message):
    for cmd in (["reveal", *args], ["record", *args, "--result", "correct"]):
        r = run_cli(["review", *cmd], cwd=packet_repo)
        assert r.exit_code == 1 and message in r.stdout


@pytest.mark.parametrize("limit", ["0", "-1", "x"])
def test_cli_review_rejects_bad_limit(packet_repo, store, run_cli, limit):
    assert run_cli(["review", "plan", "--limit", limit], cwd=packet_repo).exit_code == 2


def test_review_command_reveals_only_after_the_answer():
    text = (Path(__file__).resolve().parent.parent / "plugin/commands/learn-review.md").read_text()
    order = [text.index(s) for s in ("learn review plan", "wait for the user's answer",
                                     "learn review reveal --slug", "learn review record --slug")]
    assert order == sorted(order) and text.startswith("---\ndescription:")
    for needed in ("packet.json", "packet.md", "stale", "next_due"):
        assert needed in text
