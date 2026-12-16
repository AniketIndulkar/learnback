import subprocess

from learnback import paths
from learnback.capture import append_event, ensure_session, get_active, read_events, read_meta, sessions_for
from learnback.repo import repo_id


def test_ensure_and_append(git_repo, learn_home):
    ensure_session("s1", git_repo)
    append_event("s1", {"type": "prompt", "text": "add pinning"})
    assert read_meta("s1")["slug"] == "main" and read_events("s1")[0]["text"] == "add pinning"
    assert "ts" in read_events("s1")[0]
    assert get_active(repo_id(git_repo), "main") == "s1"


def test_sessions_for_filters_by_branch(git_repo, learn_home):
    ensure_session("s1", git_repo)
    subprocess.run(["git", "-C", str(git_repo), "checkout", "-b", "feature/x"], check=True, capture_output=True)
    ensure_session("s2", git_repo)
    assert sessions_for(repo_id(git_repo), "x") == ["s2"]


def test_log_decision_cli(initialized_repo, learn_home, run_cli):
    ensure_session("s1", initialized_repo)
    r = run_cli(["log", "decision", "--choice", "pin intermediate", "--alternative", "pin leaf", "--why", "rotation"],
                cwd=initialized_repo)
    assert r.exit_code == 0
    ev = read_events("s1")[-1]
    assert ev["type"] == "decision" and ev["alternatives"] == ["pin leaf"] and ev["files"] == []


def test_log_without_active_session(initialized_repo, learn_home, run_cli):
    run_cli(["log", "concept", "--name", "OCSP", "--why-needed", "revocation"], cwd=initialized_repo)
    sid = f"manual-{repo_id(initialized_repo)}-main"
    assert read_events(sid)[-1]["name"] == "OCSP"


def test_log_noop_when_not_initialized(git_repo, learn_home, run_cli):
    assert run_cli(["log", "concept", "--name", "x", "--why-needed", "y"], cwd=git_repo).exit_code == 0
    assert list(paths.sessions_dir().glob("*.jsonl")) == []
