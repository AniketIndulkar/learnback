import json
import shutil
from pathlib import Path

from learnback import paths

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = Path(__file__).parent / "fixtures" / "packet_valid.json"
EVENTS = {"session-start", "user-prompt", "post-tool", "pre-compact"}


def test_full_flow(git_repo, learn_home, run_cli):
    repo = git_repo
    assert run_cli(["init"], cwd=repo).exit_code == 0
    r = run_cli(["hook", "session-start"], cwd=repo, stdin=json.dumps({"session_id": "e2e", "cwd": str(repo)}))
    assert "learn log decision" in r.stdout
    run_cli(["hook", "post-tool"], cwd=repo, stdin=json.dumps(
        {"session_id": "e2e", "cwd": str(repo), "tool_name": "Edit", "tool_input": {"file_path": str(repo / "a.kt")}}))
    run_cli(["log", "decision", "--choice", "pin intermediate", "--alternative", "pin leaf", "--why", "rotation"],
            cwd=repo)

    assert run_cli(["fragment", "write"], cwd=repo).exit_code == 0
    assert len(list((repo / ".learn/main/sessions").glob("*.json"))) == 1
    assert list(paths.sessions_dir().glob("*.jsonl")) == []

    packet = json.loads(FIXTURE.read_text())
    packet["meta"]["slug"] = "main"
    packet["decisions"][0]["why"] += " password=hunter22xyz"
    (repo / ".learn/main/packet.json").write_text(json.dumps(packet))
    assert run_cli(["packet", "finalize"], cwd=repo).exit_code == 0
    for name in ("packet.json", "packet.md"):
        assert "hunter22xyz" not in (repo / ".learn/main" / name).read_text()

    assert len(json.loads(run_cli(["walk", "plan"], cwd=repo).stdout)["questions"]) == 3
    run_cli(["walk", "record", "--question", "q-trace-1", "--result", "correct"], cwd=repo)
    summary = json.loads(run_cli(["walk", "summary"], cwd=repo).stdout)
    assert summary["learning_debt"] == 2 and summary["walked"] is True


def test_plugin_manifests_valid():
    manifest = json.loads((ROOT / "plugin/.claude-plugin/plugin.json").read_text())
    assert manifest["name"] == "learnback" and manifest["version"] == "0.1.0"
    market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())
    assert [(p["name"], p["source"]) for p in market["plugins"]] == [(manifest["name"], "./plugin")]
    hooks = json.loads((ROOT / "plugin/hooks/hooks.json").read_text())["hooks"]
    assert set(hooks) == {"SessionStart", "UserPromptSubmit", "PostToolUse", "PreCompact"}
    for groups in hooks.values():
        for group in groups:
            for h in group["hooks"]:
                wrapper, event = h["command"].rsplit(" ", 1)
                assert h["type"] == "command" and event in EVENTS
                assert wrapper == 'sh "${CLAUDE_PLUGIN_ROOT}/hooks/run-learn.sh"'
    for cmd in ("learn.md", "learn-walk.md", "learn-review.md"):
        text = (ROOT / "plugin/commands" / cmd).read_text()
        assert text.startswith("---\n") and "description:" in text
