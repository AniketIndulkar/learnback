"""M1: committed files must not reveal the username or home folder layout."""
import json
from pathlib import Path

import pytest

from learnback.capture import append_event, ensure_session
from learnback.fragments import write_fragments
from learnback.packet import finalize_packet
from learnback.redact import DEFAULT_ALLOWED_DOMAINS, RedactConfig, load_config, redact_text

CFG = RedactConfig(set(DEFAULT_ALLOWED_DOMAINS), [])
FIXTURE = Path(__file__).parent / "fixtures" / "packet_valid.json"


@pytest.mark.parametrize("raw, expected", [
    ("cat /Users/alice/notes/x.txt", "cat ~/notes/x.txt"),
    ("cat '/home/alice/x.txt'", "cat '~/x.txt'"),
    ("cd /Users/alice", "cd ~"),
    (r"type C:\Users\alice\x.txt", r"type ~\x.txt"),
])
def test_home_paths_become_tilde(raw, expected):
    out, report = redact_text(raw, CFG)
    assert out == expected and report.counts == {"home_path": 1}


def test_own_home_is_replaced_even_in_unusual_places(monkeypatch):
    monkeypatch.setenv("HOME", "/data/people/Alice Smith")
    assert redact_text("cc -I/data/people/Alice Smith/include", CFG)[0] == "cc -I~/include"
    assert redact_text("/data/people/Alice Smithson/x", CFG)[0] == "/data/people/Alice Smithson/x"


@pytest.mark.parametrize("s", [
    "app/ui/home/feed/HomeScreen.kt",
    "https://developer.android.com/home/guide/topics",
    "GET /home",
    "src/Users/list.kt",
])
def test_ordinary_home_and_users_paths_untouched(s):
    assert redact_text(s, CFG)[0] == s


def test_repo_root_becomes_relative(git_repo):
    cfg = load_config(git_repo)
    assert redact_text(f"cat {git_repo}/ssl/Pin.kt", cfg)[0] == "cat ssl/Pin.kt"
    assert redact_text(f"cd {git_repo} && ls", cfg)[0] == "cd . && ls"
    assert redact_text(f"cd {git_repo}/ && ls", cfg)[0] == "cd ./ && ls"
    assert redact_text(f"cat {git_repo}-other/x", cfg)[0] == f"cat {git_repo}-other/x"


def test_fragment_has_no_absolute_paths(initialized_repo, learn_home):
    repo = initialized_repo
    sid = ensure_session("s1", repo)
    for p in (str(repo / "a.kt"), "b.kt", "/Users/alice/.claude/plan.md"):
        append_event(sid, {"type": "file_change", "tool": "Edit", "path": p})
    append_event(sid, {"type": "command", "command": f"cd {repo} && cat /Users/alice/x", "output": ""})
    append_event(sid, {"type": "decision", "choice": "c", "alternatives": [], "why": "w",
                       "files": [str(repo / "ssl/Pin.kt")]})
    text = write_fragments(repo).written[0].read_text()
    frag = json.loads(text)
    assert frag["files_changed"] == ["a.kt", "b.kt"]
    assert frag["commands"] == ["cd . && cat ~/x"]
    assert frag["decisions"][0]["files"] == ["ssl/Pin.kt"]
    assert "alice" not in text and str(repo) not in text


def test_finalized_packet_has_no_absolute_paths(initialized_repo):
    p = json.loads(FIXTURE.read_text())
    p["concepts"][0]["code_pointers"] = [f"{initialized_repo}/ssl/Pin.kt:42"]
    p["decisions"][0]["why"] += " See /Users/alice/notes.md"
    d = initialized_repo / ".learn/main"
    d.mkdir(parents=True)
    (d / ".draft.json").write_text(json.dumps(p))
    assert finalize_packet(initialized_repo, "main").errors == []
    assert json.loads((d / "packet.json").read_text())["concepts"][0]["code_pointers"] == ["ssl/Pin.kt:42"]
    for name in ("packet.json", "packet.md"):
        text = (d / name).read_text()
        assert "alice" not in text and str(initialized_repo) not in text
