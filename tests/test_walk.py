import json
import subprocess

import pytest

from learnback.progress import ProgressStore
from learnback.walk import load_packet, plan_walk, record_answer, summarize


def test_plan_full_for_new_walker(packet_repo, tmp_path):
    p = plan_walk(packet_repo, ProgressStore(tmp_path / "p.db"), "main")
    assert len(p["questions"]) == 3 and p["novelty"] == "high" and p["est_minutes"] == 5 and p["skipped"] == 0


def test_resume_skips_correct_and_mastered(packet_repo, tmp_path):
    s = ProgressStore(tmp_path / "p.db")
    pk = load_packet(packet_repo, "main")
    trace = next(q for q in pk["questions"] if q["kind"] == "trace")
    record_answer(packet_repo, s, "main", trace["id"], "correct")
    concept_q = next(q for q in pk["questions"] if q["kind"] == "concept")
    record_answer(packet_repo, s, "main", concept_q["id"], "correct")
    record_answer(packet_repo, s, "main", concept_q["id"], "correct")
    plan = plan_walk(packet_repo, s, "main")
    ids = [q["id"] for q in plan["questions"]]
    assert ids == ["q-decision-1"] and plan["skipped"] == 2 and plan["novelty"] == "medium"


def test_mastery_carries_across_repos_via_alias(packet_repo, tmp_path):
    s = ProgressStore(tmp_path / "p.db")
    s.upsert_concept("cert-pinning", "Cert pinning", [])
    s.record_attempt("other-repo", "x", "q", "cert-pinning", "correct")
    s.record_attempt("other-repo", "x", "q", "cert-pinning", "correct")
    ids = [q["id"] for q in plan_walk(packet_repo, s, "main")["questions"]]
    assert "q-concept-1" not in ids


def test_summary_debt_and_walked(packet_repo, tmp_path):
    s = ProgressStore(tmp_path / "p.db")
    assert summarize(packet_repo, s, "main")["walked"] is False
    q = load_packet(packet_repo, "main")["questions"][0]
    record_answer(packet_repo, s, "main", q["id"], "missed")
    sm = summarize(packet_repo, s, "main")
    assert sm["walked"] and sm["learning_debt"] == 3
    assert sm["weak"] == ["Certificate pinning", "Chain of trust"] and sm["solid"] == []


def test_unknown_question(packet_repo, tmp_path):
    with pytest.raises(ValueError):
        record_answer(packet_repo, ProgressStore(tmp_path / "p.db"), "main", "zz", "correct")


def test_missing_packet(initialized_repo, tmp_path):
    with pytest.raises(FileNotFoundError, match="run /learn first"):
        load_packet(initialized_repo, "main")


def test_stale_when_unknown_sha(packet_repo, tmp_path):
    assert plan_walk(packet_repo, ProgressStore(tmp_path / "p.db"), "main")["stale"] is True


def test_not_stale_at_head_then_stale_after_path_file_changes(packet_repo, tmp_path):
    def git(*a):
        return subprocess.run(["git", "-C", str(packet_repo), *a], check=True, capture_output=True, text=True).stdout

    pfile = packet_repo / ".learn/main/packet.json"
    data = json.loads(pfile.read_text())
    data["meta"]["commit_sha"] = git("rev-parse", "HEAD").strip()
    pfile.write_text(json.dumps(data))
    s = ProgressStore(tmp_path / "p.db")
    assert plan_walk(packet_repo, s, "main")["stale"] is False
    (packet_repo / "ssl").mkdir()
    (packet_repo / "ssl/TrustManagerFactoryProvider.kt").write_text("class X")
    git("add", "ssl")
    git("commit", "-m", "change")
    assert plan_walk(packet_repo, s, "main")["stale"] is True


def test_cli_walk_flow(packet_repo, learn_home, run_cli):
    plan = json.loads(run_cli(["walk", "plan"], cwd=packet_repo).stdout)
    assert len(plan["questions"]) == 3
    r = run_cli(["walk", "record", "--question", "q-trace-1", "--result", "correct"], cwd=packet_repo)
    assert r.exit_code == 0
    assert json.loads(run_cli(["walk", "summary"], cwd=packet_repo).stdout)["learning_debt"] == 2
    assert run_cli(["walk", "record", "--question", "zz", "--result", "correct"], cwd=packet_repo).exit_code == 1
