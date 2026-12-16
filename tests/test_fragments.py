import json

from learnback.capture import append_event, ensure_session, get_active, sessions_for
from learnback.fragments import build_context, write_fragments
from learnback.repo import repo_id


def test_write_fragment_redacts_and_deletes_raw(initialized_repo, learn_home):
    ensure_session("s1", initialized_repo)
    append_event("s1", {"type": "prompt", "text": "private prompt text"})
    append_event("s1", {"type": "decision", "choice": "pin intermediate", "alternatives": ["pin leaf"],
                        "why": "rotation, see AKIAABCDEFGHIJKLMNOP", "files": []})
    append_event("s1", {"type": "file_change", "tool": "Edit", "path": str(initialized_repo / "a.kt")})
    append_event("s1", {"type": "file_change", "tool": "Edit", "path": str(initialized_repo / "a.kt")})
    append_event("s1", {"type": "compaction", "transcript_path": "/secret/t.jsonl"})
    res = write_fragments(initialized_repo)
    frag = json.loads(res.written[0].read_text())
    assert "AKIA" not in json.dumps(frag) and "private prompt text" not in json.dumps(frag)
    assert frag["decisions"][0] == {"choice": "pin intermediate", "alternatives": ["pin leaf"],
                                    "why": "rotation, see [REDACTED:aws_key]", "files": []}
    assert frag["files_changed"] == ["a.kt"] and frag["compactions"] == 1
    assert "transcript_path" not in json.dumps(frag)
    assert res.report.counts["aws_key"] == 1
    assert sessions_for(repo_id(initialized_repo), "main") == []
    assert get_active(repo_id(initialized_repo), "main") is None
    assert res.written[0].parent == initialized_repo / ".learn" / "main" / "sessions"


def test_fragment_name_collision_gets_suffix(initialized_repo, learn_home):
    for _ in range(2):
        ensure_session("s1", initialized_repo)
        append_event("s1", {"type": "prompt", "text": "x"})
        last = write_fragments(initialized_repo).written[0]
    assert last.name.endswith("-s1-2.json")


def test_context_includes_fragments(initialized_repo, learn_home):
    ensure_session("s1", initialized_repo)
    append_event("s1", {"type": "prompt", "text": "x"})
    write_fragments(initialized_repo)
    ctx = build_context(initialized_repo)
    assert ctx["slug"] == "main" and len(ctx["fragments"]) == 1 and ctx["existing_packet"] is None
    assert ctx["packet_path"] == ".learn/main/.draft.json" and len(ctx["head_sha"]) == 40


def test_no_sessions_noop(initialized_repo, learn_home):
    assert write_fragments(initialized_repo).written == []


def test_cli_fragment_write_and_context(initialized_repo, learn_home, run_cli):
    ensure_session("s1", initialized_repo)
    append_event("s1", {"type": "concept", "name": "x", "why_needed": "mail a.b@corp.com", "sources": []})
    r = run_cli(["fragment", "write"], cwd=initialized_repo)
    assert r.exit_code == 0 and "redacted: 1 email" in r.stdout
    assert json.loads(run_cli(["context"], cwd=initialized_repo).stdout)["slug"] == "main"
