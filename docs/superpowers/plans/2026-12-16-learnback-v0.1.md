# Learnback v0.1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship v0.1 of Learnback: opt-in capture of an AI session's decisions, concepts, and actions; a redacted, committed learning packet per branch; and an interactive `/learn walk` that grades the walker and tracks private learning debt.

**Architecture:** A dependency-free Python CLI (`learn`) does all deterministic work: hook handling, capture, redaction, fragments, packet validation and rendering, the private SQLite progress store, and walk planning. A thin Claude Code plugin wires hooks to `learn hook <event>` and ships two slash commands, where Claude Code itself writes `packet.json` and conducts and grades the walkthrough. The CLI never calls an LLM.

**Tech Stack:** Python 3.11+, stdlib only (`argparse`, `json`, `sqlite3`, `re`, `subprocess`, `hashlib`, `math`); `pytest` for tests; installed with `pipx install .`; Claude Code plugin (`.claude-plugin/plugin.json`, `hooks/hooks.json`, `commands/*.md`).

**Spec:** `docs/superpowers/specs/2026-12-16-learning-packets-design.md` (sections 6.1–6.6 and 8 / v0.1 row).

## Global Constraints

- Capture is opt-in per repo: hooks do nothing unless `<repo>/.learn/` exists.
- Hooks must never break or slow a Claude Code session: always exit 0, do no LLM work, and keep a time budget of well under 1s.
- Raw capture lives only in `~/.learn/sessions/` (override with env `LEARN_HOME`) and is never committed. It is deleted after its fragment is written.
- Nothing is written into `<repo>/.learn/` without passing `redact_obj` first.
- Committed packets are person-neutral: `meta` must not contain `novelty`, `est_minutes`, `author`, or any score.
- Novelty, estimated time, and question selection are computed at walk time against the walker's private store.
- The tool never runs `git commit` and never blocks anything.
- The private store is `~/.learn/progress.db` (SQLite). Nothing in it is ever sent anywhere.
- Slash commands: `/learn` (build packet) and `/learn-walk` (walkthrough).

## Review Focus

1. **Malformed or empty hook stdin, or an unexpected exception inside a hook.** It must exit 0 silently and leave the session unaffected. (Task 4 `test_hook_never_raises`)
2. **Repo not under git, detached HEAD, or branch name with slashes or unicode.** Hooks no-op outside git; detached gives slug `detached-<sha7>`; slugs are filesystem-safe. (Task 1 `test_branch_slug_*`, Task 4 `test_hook_outside_git_noop`)
3. **A secret that appears in the LLM-written `packet.json`, not only in raw capture.** `finalize` must redact it before rendering `packet.md`. (Task 7 `test_finalize_redacts_llm_written_secret`)
4. **`learn log` called before any hook has registered a session.** It must still record, under session `manual`, and not error. (Task 3 `test_log_without_active_session`)
5. **A session that continues after `/learn` already wrote its fragment.** The second fragment must not overwrite the first. (Task 6 `test_fragment_name_collision_gets_suffix`)

---

## File map

```
learnback/
  pyproject.toml                     # package metadata, entry point learn = learnback.cli:main
  README.md                          # install (pipx + plugin), quickstart
  src/learnback/
    __init__.py
    paths.py                         # LEARN_HOME locations
    repo.py                          # git helpers, slug, repo id
    redact.py                        # redaction engine + .learn/config loading
    capture.py                       # raw session capture + active-session pointers
    context_text.py                  # DECISION_LOGGING_INSTRUCTIONS string
    hooks.py                         # learn hook <event> handlers
    initcmd.py                       # learn init
    fragments.py                     # learn fragment write, learn context
    packet.py                        # schema validation + finalize
    render.py                        # packet.json -> packet.md
    progress.py                      # SQLite progress store, mastery rule
    walk.py                          # walk plan / record / summary
    cli.py                           # argparse wiring for every subcommand
  plugin/
    .claude-plugin/plugin.json
    hooks/hooks.json
    commands/learn.md
    commands/learn-walk.md
  tests/
    conftest.py                      # tmp git repo + LEARN_HOME fixtures
    test_repo.py  test_redact.py  test_capture.py  test_hooks.py  test_init.py
    test_fragments.py  test_packet.py  test_progress.py  test_walk.py  test_e2e.py
    fixtures/packet_valid.json
```

---

### Task 1: Scaffold, paths, repo helpers

**Files:**
- Create: `pyproject.toml`, `src/learnback/__init__.py`, `src/learnback/paths.py`, `src/learnback/repo.py`, `src/learnback/cli.py` (stub `main()` with argparse subparsers, no commands yet), `tests/conftest.py`, `tests/test_repo.py`

**Interfaces:**
- Produces:
  - `paths.learn_home() -> Path` (env `LEARN_HOME` else `~/.learn`; created lazily), `paths.sessions_dir() -> Path`, `paths.active_dir() -> Path`, `paths.progress_db_path() -> Path`
  - `repo.repo_root(cwd: Path) -> Path | None`
  - `repo.current_branch(root: Path) -> str | None` (None if detached)
  - `repo.head_sha(root: Path) -> str`
  - `repo.branch_slug(branch: str | None, sha: str) -> str`
  - `repo.repo_id(root: Path) -> str` (first 12 hex chars of sha1 of the resolved root path)
  - `repo.is_initialized(root: Path) -> bool` (`root/.learn` is a dir)
  - `repo.base_ref(root: Path, configured: str | None) -> str` (configured, else first of `origin/main`, `origin/master`, `main`, `master` that exists, else `HEAD~1`)
  - fixtures `git_repo` (tmp dir, `git init -b main`, one commit, returns Path) and `learn_home` (sets `LEARN_HOME` to a tmp dir via monkeypatch)

- [ ] **Step 1: Write failing tests** in `tests/test_repo.py`

```python
def test_branch_slug_strips_prefix_and_slashes():
    assert branch_slug("feature/pki-cert-pinning", "abc1234def") == "pki-cert-pinning"
    assert branch_slug("fix/Login Crash#12", "abc1234def") == "login-crash-12"
def test_branch_slug_detached():
    assert branch_slug(None, "abc1234def") == "detached-abc1234"
def test_branch_slug_unicode_and_empty():
    assert branch_slug("feature/ü", "abc1234def") == "branch"
    assert len(branch_slug("feature/" + "a" * 200, "abc1234def")) == 60
def test_repo_root_and_branch(git_repo):
    (git_repo / "sub").mkdir()
    assert repo_root(git_repo / "sub") == git_repo.resolve()
    assert current_branch(git_repo) == "main"
def test_detached_head(git_repo):
    subprocess.run(["git", "-C", str(git_repo), "checkout", "--detach"], check=True)
    assert current_branch(git_repo) is None
def test_repo_root_outside_git(tmp_path):
    assert repo_root(tmp_path) is None
def test_learn_home_env(learn_home):
    assert paths.learn_home() == learn_home
```

- [ ] **Step 2: Run** `pytest tests/test_repo.py -v` → Expected: FAIL (import errors)
- [ ] **Step 3: Implement** `paths.py` and `repo.py` per the Interfaces block. Slug rule: drop the first path segment if it is one of `feature, feat, fix, bugfix, hotfix, chore`; lowercase; replace each run of `[^a-z0-9]+` with `-`; trim `-`; if the result is empty use `branch`; truncate to 60 chars. Git calls go through `subprocess.run([...], capture_output=True, text=True)`; any non-zero exit returns `None` or falls back as specified.
- [ ] **Step 4: Run** `pytest tests/test_repo.py -v` → Expected: PASS
- [ ] **Step 5: Commit** `git add -A && git commit -m "feat: scaffold package, paths and git helpers"`

---

### Task 2: Redaction engine

**Files:**
- Create: `src/learnback/redact.py`, `tests/test_redact.py`

**Interfaces:**
- Consumes: none
- Produces:
  - `@dataclass RedactConfig: allowed_domains: set[str]; extra_patterns: list[str]`
  - `DEFAULT_ALLOWED_DOMAINS: frozenset[str]` = `developer.android.com, source.android.com, datatracker.ietf.org, www.rfc-editor.org, rfc-editor.org, owasp.org, cheatsheetseries.owasp.org, docs.oracle.com, kotlinlang.org, docs.python.org, developer.mozilla.org`
  - `load_config(root: Path) -> RedactConfig` (reads `root/.learn/config` JSON keys `allowed_domains`, `extra_patterns`; merges with defaults; a missing or invalid file gives the defaults)
  - `@dataclass RedactionReport: counts: dict[str, int]` with `merge(other)` and `summary() -> str` (e.g. `"redacted: 2 email, 1 private_key"` or `"redacted: nothing"`)
  - `redact_text(text: str, cfg: RedactConfig) -> tuple[str, RedactionReport]`
  - `redact_obj(obj: Any, cfg: RedactConfig) -> tuple[Any, RedactionReport]` (recurses through dicts and lists; redacts string values only, never keys)
  - Placeholder format: `[REDACTED:<kind>]`, kinds: `private_key, aws_key, jwt, bearer, secret_assignment, email, high_entropy, url, custom`

- [ ] **Step 1: Write failing tests**

```python
CFG = RedactConfig(set(DEFAULT_ALLOWED_DOMAINS), [])
def test_private_key_block():
    t, r = redact_text("x\n-----BEGIN RSA PRIVATE KEY-----\nMIIabc\n-----END RSA PRIVATE KEY-----\ny", CFG)
    assert "[REDACTED:private_key]" in t and "MIIabc" not in t and r.counts["private_key"] == 1
def test_aws_jwt_bearer_email():
    t, _ = redact_text("AKIAABCDEFGHIJKLMNOP eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.abc Bearer abc.def-123 a.b@corp.com", CFG)
    for k in ["aws_key", "jwt", "bearer", "email"]: assert f"[REDACTED:{k}]" in t
def test_secret_assignment_keeps_name():
    t, _ = redact_text('api_key = "s3cr3tvalue123"', CFG)
    assert t.startswith("api_key") and "s3cr3tvalue123" not in t
def test_high_entropy_token():
    t, _ = redact_text("token Zx9Qp2Lm8Rt4Vb7Nc1Kd5Hf3Jg6Ws0Ye", CFG)
    assert "[REDACTED:high_entropy]" in t
def test_urls_allowlist():
    t, _ = redact_text("see https://developer.android.com/x and https://jira.internal.corp/T-1", CFG)
    assert "developer.android.com/x" in t and "internal.corp" not in t
def test_extra_patterns_and_obj():
    cfg = RedactConfig(set(DEFAULT_ALLOWED_DOMAINS), [r"CUST-\d+"])
    o, r = redact_obj({"a": ["id CUST-991"], "n": 3}, cfg)
    assert o == {"a": ["id [REDACTED:custom]"], "n": 3} and r.counts["custom"] == 1
def test_plain_prose_untouched():
    s = "Pin the intermediate CA because leaf certs rotate every 90 days."
    assert redact_text(s, CFG)[0] == s
```

- [ ] **Step 2: Run** `pytest tests/test_redact.py -v` → FAIL
- [ ] **Step 3: Implement** `redact.py`. Apply in this order: private_key (PEM block, DOTALL), aws_key (`AKIA[0-9A-Z]{16}`), jwt (`eyJ[\w-]+\.[\w-]+\.[\w-]+`), bearer (`Bearer\s+\S+`), secret_assignment (`(?i)\b(\w*(?:key|secret|token|password|passwd)\w*)\s*[:=]\s*["']?([^\s"']{6,})` → keep group 1, redact the value), email, url (host not in `allowed_domains` → whole URL), custom (each extra pattern), and high_entropy last (`[A-Za-z0-9+/_=-]{32,}` tokens with Shannon entropy > 4.0 bits/char that are not already a placeholder).
- [ ] **Step 4: Run** → PASS
- [ ] **Step 5: Commit** `git commit -am "feat: redaction engine with allowlist and config"` (add new files first)

---

### Task 3: Capture store and `learn log`

**Files:**
- Create: `src/learnback/capture.py`, `tests/test_capture.py`
- Modify: `src/learnback/cli.py` (add `log decision`, `log concept`)

**Interfaces:**
- Consumes: `paths.*`, `repo.repo_root/current_branch/head_sha/branch_slug/repo_id` (Task 1)
- Produces:
  - Capture file `sessions_dir()/<session_id>.jsonl`. The first line is meta: `{"type":"meta","session_id","repo_id","repo_root","branch","slug"}`. Each later line is an event `{"type": <str>, "ts": <iso8601 utc>, ...}`.
  - `ensure_session(session_id: str, root: Path) -> None` (writes the meta line if the file is absent, then calls `set_active`)
  - `append_event(session_id: str, event: dict) -> None` (adds `ts`)
  - `set_active(repo_id: str, slug: str, session_id: str) -> None` (writes `active_dir()/<repo_id>__<slug>` containing the session id)
  - `get_active(repo_id: str, slug: str) -> str | None`
  - `read_events(session_id: str) -> list[dict]` (meta excluded)
  - `read_meta(session_id: str) -> dict`
  - `sessions_for(repo_id: str, slug: str) -> list[str]` (session ids whose meta matches, sorted by file mtime)
  - `delete_session(session_id: str) -> None`
  - Event types used project-wide: `prompt`, `file_change`, `command`, `doc_read`, `compaction`, `decision`, `concept`
  - CLI: `learn log decision --choice TEXT --alternative TEXT (repeatable) --why TEXT [--file PATH (repeatable)]` → event `{"type":"decision","choice","alternatives":[...],"why","files":[...]}`; `learn log concept --name TEXT --why-needed TEXT [--source URL (repeatable)]` → event `{"type":"concept","name","why_needed","sources":[...]}`. Both resolve the session via `get_active`, else use session id `manual-<repo_id>-<slug>`. Both exit 0 and print nothing when the repo is not initialized.

- [ ] **Step 1: Write failing tests**

```python
def test_ensure_and_append(git_repo, learn_home):
    ensure_session("s1", git_repo); append_event("s1", {"type": "prompt", "text": "add pinning"})
    assert read_meta("s1")["slug"] == "main" and read_events("s1")[0]["text"] == "add pinning"
    assert get_active(repo_id(git_repo), "main") == "s1"
def test_sessions_for_filters_by_branch(git_repo, learn_home):
    ensure_session("s1", git_repo); subprocess.run(["git","-C",git_repo,"checkout","-b","feature/x"])
    ensure_session("s2", git_repo)
    assert sessions_for(repo_id(git_repo), "x") == ["s2"]
def test_log_decision_cli(initialized_repo, learn_home, run_cli):
    ensure_session("s1", initialized_repo)
    run_cli(["log","decision","--choice","pin intermediate","--alternative","pin leaf","--why","rotation"], cwd=initialized_repo)
    ev = read_events("s1")[-1]
    assert ev["type"] == "decision" and ev["alternatives"] == ["pin leaf"]
def test_log_without_active_session(initialized_repo, learn_home, run_cli):
    run_cli(["log","concept","--name","OCSP","--why-needed","revocation"], cwd=initialized_repo)
    sid = f"manual-{repo_id(initialized_repo)}-main"
    assert read_events(sid)[-1]["name"] == "OCSP"
def test_log_noop_when_not_initialized(git_repo, learn_home, run_cli):
    assert run_cli(["log","concept","--name","x","--why-needed","y"], cwd=git_repo).exit_code == 0
    assert list(paths.sessions_dir().glob("*.jsonl")) == []
```

Add fixtures to `conftest.py`: `initialized_repo` (a `git_repo` with an empty `.learn/` dir) and `run_cli(args, cwd, stdin="") -> Result(exit_code, stdout)`, which calls `cli.main(args)` in-process with cwd changed and stdout captured.

- [ ] **Step 2: Run** → FAIL
- [ ] **Step 3: Implement** `capture.py` and the CLI subcommands per Interfaces
- [ ] **Step 4: Run** `pytest tests/test_capture.py -v` → PASS
- [ ] **Step 5: Commit** `git commit -m "feat: raw session capture and learn log"`

---

### Task 4: Hook entrypoint

**Files:**
- Create: `src/learnback/hooks.py`, `src/learnback/context_text.py`, `tests/test_hooks.py`
- Modify: `src/learnback/cli.py` (add `hook <event>`; read stdin; wrap everything in `try/except BaseException` → exit 0)

**Interfaces:**
- Consumes: `capture.ensure_session/append_event` (Task 3), `repo.*` (Task 1)
- Produces:
  - `handle_hook(event: str, payload: dict, cwd: Path) -> str | None`, where event is one of `session-start | user-prompt | post-tool | pre-compact`. Returns text for stdout or `None`.
  - Payload fields read (Claude Code hook JSON): `session_id`, `cwd`, `transcript_path`, `prompt` (user-prompt), `tool_name`, `tool_input`, `tool_response` (post-tool). Use payload `cwd` when present, else the process cwd.
  - Event mapping:
    - `session-start` → `ensure_session`. Returns JSON `{"hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext": DECISION_LOGGING_INSTRUCTIONS}}`
    - `user-prompt` → `ensure_session` + event `prompt {text: prompt[:2000]}`
    - `post-tool` → `Edit|Write|MultiEdit|NotebookEdit` → `file_change {tool, path: tool_input.file_path}`; `Bash` → `command {command: [:500], output: str(tool_response)[:500]}`; `WebFetch` → `doc_read {url: tool_input.url}`; `WebSearch` → `doc_read {query: tool_input.query}`; any other tool is ignored
    - `pre-compact` → event `compaction {transcript_path}`
  - Not under git, or not initialized → return `None` and write nothing.
  - `context_text.DECISION_LOGGING_INSTRUCTIONS: str`: tells the agent that this repo uses Learnback; at every meaningful design fork it should run `learn log decision --choice ... --alternative ... (one per rejected option) --why ... --file ...`; when a change depends on a domain concept the engineer may not know, it should run `learn log concept --name ... --why-needed ... --source <doc url it read>`; it should log quietly, without asking the user, and never put secrets in log text.

- [ ] **Step 1: Write failing tests**

```python
def test_session_start_injects_context(initialized_repo, learn_home):
    out = handle_hook("session-start", {"session_id": "s1", "cwd": str(initialized_repo)}, initialized_repo)
    assert "learn log decision" in json.loads(out)["hookSpecificOutput"]["additionalContext"]
def test_post_tool_records_edit_bash_webfetch(initialized_repo, learn_home):
    for p in [{"tool_name":"Edit","tool_input":{"file_path":"a.kt"}},
              {"tool_name":"Bash","tool_input":{"command":"./gradlew test"},"tool_response":"FAIL x"},
              {"tool_name":"WebFetch","tool_input":{"url":"https://developer.android.com/k"}}]:
        handle_hook("post-tool", {"session_id":"s1","cwd":str(initialized_repo), **p}, initialized_repo)
    assert [e["type"] for e in read_events("s1")] == ["file_change","command","doc_read"]
def test_hook_noop_when_not_initialized(git_repo, learn_home):
    assert handle_hook("session-start", {"session_id":"s1","cwd":str(git_repo)}, git_repo) is None
    assert list(paths.sessions_dir().glob("*")) == []
def test_hook_outside_git_noop(tmp_path, learn_home):
    assert handle_hook("user-prompt", {"session_id":"s1","cwd":str(tmp_path),"prompt":"x"}, tmp_path) is None
def test_hook_never_raises(initialized_repo, learn_home, run_cli, monkeypatch):
    assert run_cli(["hook","post-tool"], cwd=initialized_repo, stdin="not json{").exit_code == 0
    assert run_cli(["hook","post-tool"], cwd=initialized_repo, stdin="").exit_code == 0
    monkeypatch.setattr(hooks, "handle_hook", lambda *a: 1/0)
    assert run_cli(["hook","session-start"], cwd=initialized_repo, stdin="{}").exit_code == 0
```

- [ ] **Step 2: Run** → FAIL
- [ ] **Step 3: Implement** per Interfaces
- [ ] **Step 4: Run** `pytest tests/test_hooks.py -v` → PASS
- [ ] **Step 5: Commit** `git commit -m "feat: hook entrypoint with opt-in gating and failure safety"`

---

### Task 5: `learn init`

**Files:**
- Create: `src/learnback/initcmd.py`, `tests/test_init.py`
- Modify: `src/learnback/cli.py`

**Interfaces:**
- Consumes: `repo.repo_root` (Task 1)
- Produces: `init_repo(root: Path) -> list[str]` (human-readable actions taken; empty when already initialized). It creates `.learn/` and `.learn/config` with `{"allowed_domains": [], "extra_patterns": [], "base_branch": null}`, and appends the line `.learn/** linguist-generated=true` to `.gitattributes`, creating the file if needed and skipping the line if it's already present. CLI `learn init` prints the actions and exits 1 with `"not a git repository"` outside git.

- [ ] **Step 1: Write failing tests**

```python
def test_init_creates_and_is_idempotent(git_repo):
    acts = init_repo(git_repo)
    assert (git_repo/".learn"/"config").exists() and json.loads((git_repo/".learn"/"config").read_text())["base_branch"] is None
    assert ".learn/** linguist-generated=true" in (git_repo/".gitattributes").read_text()
    assert acts and init_repo(git_repo) == []
    assert (git_repo/".gitattributes").read_text().count("linguist-generated") == 1
def test_init_outside_git(tmp_path, run_cli):
    r = run_cli(["init"], cwd=tmp_path); assert r.exit_code == 1 and "not a git repository" in r.stdout
```

- [ ] **Step 2: Run** → FAIL · **Step 3: Implement** · **Step 4: Run** → PASS
- [ ] **Step 5: Commit** `git commit -m "feat: learn init (opt-in, gitattributes)"`

---

### Task 6: Fragments and build context

**Files:**
- Create: `src/learnback/fragments.py`, `tests/test_fragments.py`
- Modify: `src/learnback/cli.py` (add `fragment write`, `context`)

**Interfaces:**
- Consumes: `capture.sessions_for/read_events/read_meta/delete_session` (Task 3), `redact.load_config/redact_obj` (Task 2), `repo.*` (Task 1)
- Produces:
  - `@dataclass FragmentResult: written: list[Path]; report: RedactionReport`
  - `write_fragments(root: Path) -> FragmentResult`: for each session in `sessions_for(repo_id, slug)`, build the fragment dict below, `redact_obj` it, write it to `.learn/<slug>/sessions/<YYYY-MM-DD>-<session_id>.json` (on a name clash append `-2`, `-3`, …), then `delete_session` it and clear the active pointer. No sessions → `written == []`.
  - Fragment dict: `{"session_id","branch","created","prompts":[text],"files_changed":[unique paths, relative to the repo when possible],"commands":[{command,output}],"docs_read":[url or query],"decisions":[decision events minus ts/type],"concepts":[concept events minus ts/type],"compactions":int}`. `transcript_path` is never written to a fragment.
  - `build_context(root: Path) -> dict`: `{"slug","branch","head_sha","base_ref","diff_stat": git diff --stat base...HEAD, "fragments":[every fragment JSON under .learn/<slug>/sessions], "existing_packet": parsed packet.json or null, "packet_path": ".learn/<slug>/packet.json"}`. `base_ref` uses `.learn/config` `base_branch`.
  - CLI: `learn fragment write` prints each written path plus `report.summary()`; `learn context` prints `json.dumps(build_context(...), indent=2)`.

- [ ] **Step 1: Write failing tests**

```python
def test_write_fragment_redacts_and_deletes_raw(initialized_repo, learn_home):
    ensure_session("s1", initialized_repo)
    append_event("s1", {"type":"prompt","text":"use key AKIAABCDEFGHIJKLMNOP"})
    append_event("s1", {"type":"decision","choice":"pin intermediate","alternatives":["pin leaf"],"why":"rotation","files":[]})
    res = write_fragments(initialized_repo)
    frag = json.loads(res.written[0].read_text())
    assert "AKIA" not in json.dumps(frag) and frag["decisions"][0]["choice"] == "pin intermediate"
    assert res.report.counts["aws_key"] == 1 and sessions_for(repo_id(initialized_repo), "main") == []
def test_fragment_name_collision_gets_suffix(initialized_repo, learn_home):
    for _ in range(2):
        ensure_session("s1", initialized_repo); append_event("s1", {"type":"prompt","text":"x"})
        last = write_fragments(initialized_repo).written[0]
    assert last.name.endswith("-s1-2.json")
def test_context_includes_fragments(initialized_repo, learn_home):
    ensure_session("s1", initialized_repo); append_event("s1", {"type":"prompt","text":"x"}); write_fragments(initialized_repo)
    ctx = build_context(initialized_repo)
    assert ctx["slug"] == "main" and len(ctx["fragments"]) == 1 and ctx["existing_packet"] is None
def test_no_sessions_noop(initialized_repo, learn_home):
    assert write_fragments(initialized_repo).written == []
```

- [ ] **Step 2: Run** → FAIL · **Step 3: Implement** · **Step 4: Run** → PASS
- [ ] **Step 5: Commit** `git commit -m "feat: redacted session fragments and build context"`

---

### Task 7: Packet schema, finalize, markdown render

**Files:**
- Create: `src/learnback/packet.py`, `src/learnback/render.py`, `tests/test_packet.py`, `tests/fixtures/packet_valid.json` (a small PKI example: 2 concepts, 3 path steps, 1 decision, 3 questions — one of each kind)
- Modify: `src/learnback/cli.py` (add `packet finalize`)

**Interfaces:**
- Consumes: `redact.*` (Task 2), `repo.*` (Task 1)
- Produces:
  - Packet schema (spec 6.4):
    - `meta`: `slug, branch, commit_sha, generated_at, agent` (all str)
    - `concepts[]`: `id, name, explanation, why_needed` (str), `aliases[]` (str), `resources[]` of `{title, kind: "session_doc"|"reference"|"code", url?: str, pointer?: "file:line"}`, `code_pointers[]` (str)
    - `codebase_path[]`: `step, role` (str), `files[]` (str)
    - `decisions[]`: `id, choice, why` (str), `alternatives[]` of `{option, cost}`, `files[]`
    - `questions[]`: `id, kind: "trace"|"decision"|"concept", prompt` (str), `concept_id?`, `decision_id?`, `step?`; trace also needs `options[]` (≥2) and `answer_index` (int in range); decision and concept need `reference_answer` (str); every question also needs `explanation` (str) and `pointer?` (`file:line`)
  - `FORBIDDEN_META_KEYS = {"novelty", "est_minutes", "author", "score", "debt"}`
  - `validate_packet(data: dict) -> list[str]`: messages like `"questions[2]: trace question needs options"`. Also check that `concept_id`/`decision_id` refer to existing ids and that question ids are unique.
  - `@dataclass FinalizeResult: errors: list[str]; report: RedactionReport | None; md_path: Path | None`
  - `finalize_packet(root: Path, slug: str) -> FinalizeResult`: load `.learn/<slug>/packet.json` → validate; on errors return without writing; otherwise `redact_obj`, rewrite the JSON (indent 2, sorted keys), write `packet.md` from `render_markdown`.
  - `render.render_markdown(packet: dict) -> str`, deterministic, with sections in this order: `# <slug>` heading, meta line (`branch · commit <sha7> · generated <date>`), `## Concepts` (name, explanation, why needed, resources as links or pointers), `## End-to-end path` (numbered steps with role and files), `## Decisions` (choice, why, then a table of alternative | cost), `## Walkthrough` (one line: `N questions — run /learn-walk`). Question answers are never rendered.
  - CLI `learn packet finalize [--slug S]` (default: current slug): prints errors (exit 1) or the md path plus `report.summary()` (exit 0).

- [ ] **Step 1: Write failing tests**

```python
def test_valid_fixture_passes(): assert validate_packet(load("packet_valid.json")) == []
def test_rejects_person_fields():
    p = load("packet_valid.json"); p["meta"]["novelty"] = "high"
    assert any("novelty" in e for e in validate_packet(p))
def test_rejects_bad_trace_and_dangling_ref():
    p = load("packet_valid.json"); q = next(q for q in p["questions"] if q["kind"]=="trace")
    q["answer_index"] = 9; p["questions"][0]["concept_id"] = "nope"
    errs = validate_packet(p); assert len(errs) >= 2
def test_finalize_redacts_llm_written_secret(initialized_repo):
    p = load("packet_valid.json"); p["decisions"][0]["why"] += " token=abcdef123456"
    write(initialized_repo/".learn/main/packet.json", p)
    res = finalize_packet(initialized_repo, "main")
    assert res.errors == [] and "abcdef123456" not in (initialized_repo/".learn/main/packet.json").read_text()
    assert "abcdef123456" not in res.md_path.read_text()
def test_render_hides_answers_and_is_deterministic():
    p = load("packet_valid.json"); md = render_markdown(p)
    assert md == render_markdown(p) and "## Decisions" in md
    for q in p["questions"]: assert q.get("reference_answer", "§§") not in md
def test_finalize_invalid_writes_nothing(initialized_repo):
    write(initialized_repo/".learn/main/packet.json", {"meta": {}})
    assert finalize_packet(initialized_repo, "main").errors and not (initialized_repo/".learn/main/packet.md").exists()
```

- [ ] **Step 2: Run** → FAIL · **Step 3: Implement** · **Step 4: Run** → PASS
- [ ] **Step 5: Commit** `git commit -m "feat: packet schema validation, finalize with redaction, markdown render"`

---

### Task 8: Private progress store

**Files:**
- Create: `src/learnback/progress.py`, `tests/test_progress.py`

**Interfaces:**
- Consumes: `paths.progress_db_path` (Task 1)
- Produces:
  - `Result = Literal["correct", "partial", "missed"]`
  - `normalize(name: str) -> str` (lowercase, runs of non-alphanumerics → `-`, trimmed)
  - `update_strength(old: float, result: Result) -> float` and `MASTERED_THRESHOLD: float` (**the mastery rule; see the human-contribution note**)
  - `class ProgressStore(path: Path | None = None)` (default `progress_db_path()`; creates tables on open). Methods:
    - `upsert_concept(concept_id: str, name: str, aliases: list[str]) -> str`: returns the canonical id. If `normalize` of the id, the name, or any alias matches an existing concept or alias, it returns that concept's id and adds the new aliases.
    - `record_attempt(repo_id: str, slug: str, question_id: str, concept_id: str | None, result: Result) -> None`: inserts the attempt; if `concept_id` is set, applies `update_strength` to the mastery row.
    - `is_mastered(concept_id: str) -> bool`
    - `last_result(repo_id: str, slug: str, question_id: str) -> Result | None`
    - `has_attempts(repo_id: str, slug: str) -> bool`
  - Tables: `concepts(id PK, name)`, `aliases(alias PK, concept_id)`, `mastery(concept_id PK, strength REAL)`, `attempts(id INTEGER PK, repo_id, slug, question_id, concept_id, result, ts)`

**Human contribution (Learning mode):** when executing this task, leave `update_strength` and `MASTERED_THRESHOLD` as a single `TODO(human)` for the engineer to write. It is the core judgment of "when do I *know* something", and writing it is exactly the kind of understanding this project exists to protect. Default to suggest if they want one: correct +1.0, partial +0.5, missed resets to 0.0, mastered at ≥ 2.0. The tests below assume that default; adjust them if the engineer picks another rule.

- [ ] **Step 1: Write failing tests**

```python
def test_alias_dedupe(tmp_path):
    s = ProgressStore(tmp_path/"p.db")
    a = s.upsert_concept("cert-pinning", "Certificate pinning", ["cert pinning"])
    assert s.upsert_concept("certificate-pinning", "Certificate Pinning", []) == a
def test_mastery_progression(tmp_path):
    s = ProgressStore(tmp_path/"p.db"); s.upsert_concept("ocsp", "OCSP", [])
    s.record_attempt("r", "main", "q1", "ocsp", "correct"); assert not s.is_mastered("ocsp")
    s.record_attempt("r", "main", "q1", "ocsp", "correct"); assert s.is_mastered("ocsp")
    s.record_attempt("r", "main", "q1", "ocsp", "missed"); assert not s.is_mastered("ocsp")
def test_last_result_and_lazy_home(learn_home):
    s = ProgressStore(); assert paths.progress_db_path().exists()
    s.record_attempt("r", "main", "q9", None, "partial")
    assert s.last_result("r", "main", "q9") == "partial" and s.has_attempts("r", "main")
```

- [ ] **Step 2: Run** → FAIL · **Step 3: Implement** (with the `TODO(human)` handoff for the mastery rule) · **Step 4: Run** → PASS
- [ ] **Step 5: Commit** `git commit -m "feat: private SQLite progress store with concept aliases"`

---

### Task 9: Walk planning, recording, summary

**Files:**
- Create: `src/learnback/walk.py`, `tests/test_walk.py`
- Modify: `src/learnback/cli.py` (add `walk plan`, `walk record`, `walk summary`, all printing JSON)

**Interfaces:**
- Consumes: `ProgressStore` (Task 8), `validate_packet` (Task 7), `repo.*` (Task 1)
- Produces:
  - `load_packet(root: Path, slug: str) -> dict` (raises `FileNotFoundError` with message `"no packet for <slug>; run /learn first"`)
  - `plan_walk(root: Path, store: ProgressStore, slug: str) -> dict` → `{"slug","novelty":"low"|"medium"|"high","est_minutes":int,"questions":[question dicts in packet order],"skipped":int,"stale": bool}`
    - First registers every packet concept via `upsert_concept`, mapping packet ids to canonical ids.
    - Concept question: skipped if its concept is mastered. Trace and decision question: skipped if `last_result == "correct"`. This also gives resume-after-stop for free.
    - `novelty` = share of packet concepts that are not mastered: `< 0.34` low, `< 0.67` medium, otherwise high (0 concepts → low).
    - `est_minutes = ceil(len(questions) * 1.5)`
    - `stale` = packet `meta.commit_sha` is not an ancestor of HEAD, or files in `codebase_path` changed since that SHA (`git diff --name-only <sha> HEAD` intersects them). Unknown SHA → `true`.
  - `record_answer(root, store, slug: str, question_id: str, result: Result) -> None` (unknown question id → `ValueError`)
  - `summarize(root, store, slug: str) -> dict` → `{"solid":[concept names mastered],"weak":[concept names not mastered],"learning_debt":int,"walked":bool}`, where `learning_debt = len(plan_walk(...)["questions"])` and `walked = store.has_attempts(...)`
  - CLI: `learn walk plan [--slug]`, `learn walk record --question ID --result correct|partial|missed [--slug]`, `learn walk summary [--slug]`

- [ ] **Step 1: Write failing tests**

```python
def test_plan_full_for_new_walker(packet_repo, tmp_path):
    s = ProgressStore(tmp_path/"p.db"); p = plan_walk(packet_repo, s, "main")
    assert len(p["questions"]) == 3 and p["novelty"] == "high" and p["est_minutes"] == 5
def test_resume_skips_correct_and_mastered(packet_repo, tmp_path):
    s = ProgressStore(tmp_path/"p.db"); pk = load_packet(packet_repo, "main")
    trace = next(q for q in pk["questions"] if q["kind"] == "trace")
    record_answer(packet_repo, s, "main", trace["id"], "correct")
    assert trace["id"] not in [q["id"] for q in plan_walk(packet_repo, s, "main")["questions"]]
def test_summary_debt_and_walked(packet_repo, tmp_path):
    s = ProgressStore(tmp_path/"p.db"); assert summarize(packet_repo, s, "main")["walked"] is False
    q = load_packet(packet_repo, "main")["questions"][0]
    record_answer(packet_repo, s, "main", q["id"], "missed")
    sm = summarize(packet_repo, s, "main"); assert sm["walked"] and sm["learning_debt"] == 3
def test_unknown_question(packet_repo, tmp_path):
    with pytest.raises(ValueError): record_answer(packet_repo, ProgressStore(tmp_path/"p.db"), "main", "zz", "correct")
def test_stale_when_unknown_sha(packet_repo, tmp_path):
    assert plan_walk(packet_repo, ProgressStore(tmp_path/"p.db"), "main")["stale"] is True  # fixture sha is fake
```

Add fixture `packet_repo` to `conftest.py`: an `initialized_repo` with `tests/fixtures/packet_valid.json` copied to `.learn/main/packet.json`.

- [ ] **Step 2: Run** → FAIL · **Step 3: Implement** · **Step 4: Run** → PASS
- [ ] **Step 5: Commit** `git commit -m "feat: walk planning with walk-time novelty, recording, summary"`

---

### Task 10: Claude Code plugin, commands, end-to-end test, README

**Files:**
- Create: `plugin/.claude-plugin/plugin.json`, `plugin/hooks/hooks.json`, `plugin/commands/learn.md`, `plugin/commands/learn-walk.md`, `tests/test_e2e.py`, `README.md`

**Interfaces:**
- Consumes: every CLI subcommand above
- Produces:
  - `plugin.json`: `{"name": "learnback", "version": "0.1.0", "description": "Learning packets for AI-built code: capture decisions and concepts, walk through them before you merge."}`
  - `hooks.json`: `SessionStart` → `learn hook session-start`; `UserPromptSubmit` → `learn hook user-prompt`; `PostToolUse` with matcher `Edit|Write|MultiEdit|NotebookEdit|Bash|WebFetch|WebSearch` → `learn hook post-tool`; `PreCompact` → `learn hook pre-compact`. All `type: "command"`, `timeout: 5`.
  - `commands/learn.md` (frontmatter `description: Build this branch's learning packet`, `allowed-tools: Bash(learn:*), Bash(git:*), Read, Write, Grep, Glob`). Procedure for the agent:
    1. `learn fragment write` and show the redaction summary.
    2. `learn context` and read the output.
    3. Read the diff and the surrounding code.
    4. Write `.learn/<slug>/packet.json` matching the schema (described inline in the command file). Include every concept the change depends on, not only new ones. Put session-read docs first in resources. Build trace options from real class names. Write from the code's point of view and never mention a person's knowledge. If `existing_packet` is present, extend it.
    5. `learn packet finalize`; fix and repeat until there are no errors.
    6. Tell the user the packet path and redaction summary, and remind them to review and commit `.learn/`. Never run `git commit`.
  - `commands/learn-walk.md` (frontmatter `description: Walk through this branch's learning packet`, `allowed-tools: Bash(learn:*), Read`). Procedure:
    1. `learn walk plan`; show novelty, est_minutes, and the stale warning if any.
    2. Ask **one question at a time**. For trace questions show the lettered options. Wait for the user's answer and never reveal it first.
    3. Grade against `answer_index` or `reference_answer` as `correct | partial | missed`, then run `learn walk record`.
    4. Show the gap, the `explanation`, the relevant resource, and the `pointer`.
    5. The user may stop at any time; progress persists.
    6. Finish with `learn walk summary`, presented as solid, weak, and learning debt.
  - `README.md`: what it is (2 lines), install (`pipx install .` then add the `plugin/` directory as a Claude Code plugin), quickstart (`learn init` → work with Claude → `/learn` → review and commit `.learn/` → `/learn-walk`), and a privacy section (opt-in per repo; raw capture stays local and is deleted after packet build; scores live in `~/.learn/progress.db` and are never shared).

- [ ] **Step 1: Write failing e2e test** `tests/test_e2e.py::test_full_flow`. It drives the CLI in-process on a tmp git repo:
  1. `init`
  2. `hook session-start` (stdin `{"session_id":"e2e","cwd":<repo>}`), then assert stdout contains `learn log decision`
  3. `hook post-tool` with an Edit payload
  4. `log decision ...`
  5. `fragment write`, then assert one fragment exists and the raw capture is gone
  6. copy `packet_valid.json` with `meta.slug` set to `main` and a planted `password=hunter22xyz`
  7. `packet finalize`, then assert `hunter22xyz` appears in neither file
  8. `walk plan`, then assert 3 questions
  9. `walk record` correct on the trace question
  10. `walk summary`, then assert `learning_debt == 2` and `walked`

  Also `test_plugin_manifests_valid`: both JSON files parse; every command named in `hooks.json` is `learn hook <event>` with event in `{session-start,user-prompt,post-tool,pre-compact}`.
- [ ] **Step 2: Run** `pytest tests/test_e2e.py -v` → FAIL (plugin files missing)
- [ ] **Step 3: Create** the plugin files, the command files, and the README per Interfaces
- [ ] **Step 4: Run** the full suite `pytest -v` → all PASS
- [ ] **Step 5: Manual smoke** (record the result in the PR description): `pipx install .`, install the plugin in Claude Code, `learn init` in a scratch repo, ask Claude for a small change, confirm `~/.learn/sessions/*.jsonl` grows, run `/learn`, inspect `.learn/main/packet.md`, run `/learn-walk` for 2 questions
- [ ] **Step 6: Commit** `git commit -m "feat: Claude Code plugin, /learn and /learn-walk commands, e2e test, README"`
