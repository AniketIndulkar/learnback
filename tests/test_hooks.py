import json

from learnback import hooks, paths
from learnback.capture import read_events


def test_session_start_injects_context(initialized_repo, learn_home):
    out = hooks.handle_hook("session-start", {"session_id": "s1", "cwd": str(initialized_repo)}, initialized_repo)
    parsed = json.loads(out)["hookSpecificOutput"]
    assert parsed["hookEventName"] == "SessionStart" and "learn log decision" in parsed["additionalContext"]


def test_user_prompt_records(initialized_repo, learn_home):
    hooks.handle_hook("user-prompt", {"session_id": "s1", "cwd": str(initialized_repo), "prompt": "add pinning"},
                      initialized_repo)
    assert read_events("s1") == [{"type": "prompt", "text": "add pinning", "ts": read_events("s1")[0]["ts"]}]


def test_post_tool_records_edit_bash_webfetch(initialized_repo, learn_home):
    for p in [{"tool_name": "Edit", "tool_input": {"file_path": "a.kt"}},
              {"tool_name": "Bash", "tool_input": {"command": "./gradlew test"}, "tool_response": "FAIL x"},
              {"tool_name": "WebFetch", "tool_input": {"url": "https://developer.android.com/k"}},
              {"tool_name": "Read", "tool_input": {"file_path": "ignored.kt"}}]:
        hooks.handle_hook("post-tool", {"session_id": "s1", "cwd": str(initialized_repo), **p}, initialized_repo)
    assert [e["type"] for e in read_events("s1")] == ["file_change", "command", "doc_read"]


def test_pre_compact_records(initialized_repo, learn_home):
    hooks.handle_hook("pre-compact", {"session_id": "s1", "cwd": str(initialized_repo), "transcript_path": "/t.jsonl"},
                      initialized_repo)
    assert read_events("s1")[0]["type"] == "compaction"


def test_hook_noop_when_not_initialized(git_repo, learn_home):
    assert hooks.handle_hook("session-start", {"session_id": "s1", "cwd": str(git_repo)}, git_repo) is None
    assert list(paths.sessions_dir().glob("*")) == []


def test_hook_outside_git_noop(tmp_path, learn_home):
    assert hooks.handle_hook("user-prompt", {"session_id": "s1", "cwd": str(tmp_path), "prompt": "x"}, tmp_path) is None


def test_hook_never_raises(initialized_repo, learn_home, run_cli, monkeypatch):
    assert run_cli(["hook", "post-tool"], cwd=initialized_repo, stdin="not json{").exit_code == 0
    assert run_cli(["hook", "post-tool"], cwd=initialized_repo, stdin="").exit_code == 0
    assert run_cli(["hook", "bogus-event"], cwd=initialized_repo, stdin="{}").exit_code == 0
    monkeypatch.setattr(hooks, "handle_hook", lambda *a: 1 / 0)
    assert run_cli(["hook", "session-start"], cwd=initialized_repo, stdin="{}").exit_code == 0


def test_hook_cli_prints_session_start_json(initialized_repo, learn_home, run_cli):
    r = run_cli(["hook", "session-start"], cwd=initialized_repo,
                stdin=json.dumps({"session_id": "s1", "cwd": str(initialized_repo)}))
    assert "additionalContext" in r.stdout
