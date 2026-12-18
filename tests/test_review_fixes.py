"""Regression tests for the final-review findings (C1, I1-I6)."""
import json
import os
import stat
import subprocess
import time
from pathlib import Path

from learnback import capture, paths
from learnback.capture import append_event, ensure_session, read_events
from learnback.fragments import build_context, write_fragments
from learnback.packet import finalize_packet
from learnback.redact import DEFAULT_ALLOWED_DOMAINS, RedactConfig, redact_text

CFG = RedactConfig(set(DEFAULT_ALLOWED_DOMAINS), [])
FIXTURE = Path(__file__).parent / "fixtures" / "packet_valid.json"


def red(s: str) -> str:
    return redact_text(s, CFG)[0]


# C1: prompts and command output never committed; PII detectors
def test_c1_fragment_has_no_prompts_or_command_output(initialized_repo, learn_home):
    sid = ensure_session("s1", initialized_repo)
    append_event(sid, {"type": "prompt", "text": "I don't get pinning, explain it"})
    append_event(sid, {"type": "command", "command": "psql -c 'select 1'", "output": "John Smith 1984-02-11"})
    frag = json.loads(write_fragments(initialized_repo).written[0].read_text())
    dumped = json.dumps(frag)
    assert "prompts" not in frag and "explain it" not in dumped and "John Smith" not in dumped
    assert frag["commands"] == ["psql -c 'select 1'"]


def test_c1_context_exposes_local_capture_before_fragments(initialized_repo, learn_home):
    sid = ensure_session("s1", initialized_repo)
    append_event(sid, {"type": "prompt", "text": "add pinning"})
    ctx = build_context(initialized_repo)
    assert ctx["local_capture"][0]["prompts"] == ["add pinning"]


def test_c1_pii_detectors():
    out = red("DOB 1984-02-11 passport 533401234 phone +44 7700 900123 NI QQ123456C "
              "card 4111 1111 1111 1111 iban GB82WEST12345698765432")
    for leaked in ["1984-02-11", "533401234", "7700 900123", "QQ123456C", "4111 1111", "GB82WEST"]:
        assert leaked not in out, leaked


def test_c1_non_luhn_digits_and_timestamps_untouched():
    s = "build 1234 5678 9012 3456 generated 2026-12-16T10:00:00+00:00"
    assert red(s) == s


def test_c1_bash_output_uses_stdout_not_dict_repr(initialized_repo, learn_home):
    from learnback.hooks import handle_hook
    handle_hook("post-tool", {"session_id": "s1", "cwd": str(initialized_repo), "tool_name": "Bash",
                              "tool_input": {"command": "ls"}, "tool_response": {"stdout": "a.kt", "stderr": ""}},
                initialized_repo)
    assert read_events("s1")[-1]["output"] == "a.kt"


# I1: paths and long identifiers survive; ids stay valid after redaction
def test_i1_paths_and_identifiers_survive():
    for s in ["src/main/kotlin/com/acme/identity/passport/NfcChipReader.kt:42",
              "verifyDocumentAuthenticityWithMrzChecksum",
              "feature/identity/src/main/java/com/example/Foo.kt"]:
        assert red(s) == s, s
    assert "[REDACTED:high_entropy]" in red("Zx9Qp2Lm8Rt4Vb7Nc1Kd5Hf3Jg6Ws0Ye")


def test_i1_finalize_revalidates_after_redaction(initialized_repo):
    p = json.loads(FIXTURE.read_text())
    p["concepts"][1]["id"] = "Zx9Qp2Lm8Rt4Vb7Nc1Kd5Hf3Jg6Ws0Ye"
    p["concepts"][0]["id"] = "Ab9Qp2Lm8Rt4Vb7Nc1Kd5Hf3Jg6Ws0Yz"
    p["questions"][2]["concept_id"] = p["concepts"][0]["id"]
    d = initialized_repo / ".learn/main"
    d.mkdir(parents=True)
    (d / ".draft.json").write_text(json.dumps(p))
    res = finalize_packet(initialized_repo, "main")
    assert res.errors and not (d / "packet.json").exists()


# I2: prose false positives
def test_i2_prose_untouched():
    for s in ["Bearer tokens expire after an hour.", "The primary key: customer_id is indexed.",
              "The API key: rotated monthly", 'val keyAlias = "learnback_signing_key"', "okhttp@4.12.0"]:
        assert red(s) == s, s


# I3: leaks
def test_i3_hex_secret_redacted_but_commit_sha_kept():
    hex64 = "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"
    sha40 = "8f0a4283e4566d4550717d43f2e32cb7150cd75b"
    out = red(f"Authorization: Token {hex64} commit {sha40}")
    assert hex64 not in out and sha40 in out


def test_i3_credential_urls_and_passwords():
    out = red("postgres://admin:S3cretPw@db.internal:5432/kyc mysql -uroot -pHunter2Secret password Hunter2")
    for leaked in ["admin", "S3cretPw", "db.internal", "Hunter2Secret", "Hunter2"]:
        assert leaked not in out, leaked


# I4: branch switch mid-session
def test_i4_branch_switch_rolls_over_capture(initialized_repo, learn_home, run_cli):
    def git(*a):
        subprocess.run(["git", "-C", str(initialized_repo), *a], check=True, capture_output=True)

    git("checkout", "-b", "feat/a")
    ensure_session("s3", initialized_repo)
    git("checkout", "-b", "feat/b")
    sid_b = ensure_session("s3", initialized_repo)
    append_event(sid_b, {"type": "decision", "choice": "B choice", "alternatives": [], "why": "w", "files": []})
    res_b = write_fragments(initialized_repo)
    assert res_b.written and "B choice" in res_b.written[0].read_text()
    git("checkout", "feat/a")
    for f in write_fragments(initialized_repo).written:
        assert "B choice" not in f.read_text()


# I5: permissions and retention
def test_i5_private_permissions(initialized_repo, learn_home):
    ensure_session("s1", initialized_repo)
    assert stat.S_IMODE(os.stat(paths.learn_home()).st_mode) == 0o700
    assert stat.S_IMODE(os.stat(paths.sessions_dir()).st_mode) == 0o700
    assert stat.S_IMODE(os.stat(capture.capture_path("s1")).st_mode) == 0o600


def test_i5_old_captures_pruned_on_session_start(initialized_repo, learn_home):
    from learnback.hooks import handle_hook
    ensure_session("old", initialized_repo)
    old = capture.capture_path("old")
    past = time.time() - 31 * 86400
    os.utime(old, (past, past))
    handle_hook("session-start", {"session_id": "new", "cwd": str(initialized_repo)}, initialized_repo)
    assert not old.exists() and capture.capture_path("new").exists()


# I6: draft outside committed files until finalize
def test_i6_draft_is_gitignored_and_moved_on_finalize(initialized_repo):
    from learnback.initcmd import init_repo
    init_repo(initialized_repo)
    d = initialized_repo / ".learn/main"
    d.mkdir(parents=True)
    (d / ".draft.json").write_text(FIXTURE.read_text())
    ignored = subprocess.run(["git", "-C", str(initialized_repo), "check-ignore", "-q", ".learn/main/.draft.json"])
    assert ignored.returncode == 0
    res = finalize_packet(initialized_repo, "main")
    assert res.errors == [] and (d / "packet.json").exists() and not (d / ".draft.json").exists()


def test_i6_context_points_agent_at_draft(initialized_repo, learn_home):
    assert build_context(initialized_repo)["packet_path"] == ".learn/main/.draft.json"
