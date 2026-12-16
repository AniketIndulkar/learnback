# Learning Packets for AI-Built Code — Design

*Working name: **Learnback** (placeholder — Claude's call, rename freely). CLI command: `learn`.*
*Date: 2026-12-16 · Status: draft for approval*

---

## 1. Intent and why

Engineers now ship features built mostly by AI agents. The code works end to end, but the
engineer never builds the understanding that hand-building would have produced.

Trigger story: a senior Android engineer implemented a PKI / certificate feature in a few days
with Claude. When a junior asked simple "why do we do it this way and not that way?" questions
about the end-to-end flow, the senior could not answer. The feature worked; the understanding
was missing.

**What hand-building used to teach, and AI now skips, has three layers:**

1. **Concepts** — domain knowledge (e.g. chain of trust, CSR, Android KeyStore, pinning, revocation).
2. **Codebase** — how the feature fits *this* app: modules touched, end-to-end data flow, dependencies.
3. **Decisions** — every "why X, not Y": options considered, why one won, what the others cost.

**The project:** an open-source tool that captures all three layers *while the AI works*, turns
them into a **learning packet** committed alongside the code, and gets the engineer (and later
teammates) to **actively recall** that knowledge in a short interactive walkthrough before the
PR merges.

**Why active recall, not reading:** the obvious fix ("read about the concepts while AI codes,
review all the code") already failed: no time, since engineers run several workstreams in
parallel. And passive reading leaves the weakest memory trace anyway. Understanding comes from
*producing* answers (generation effect, testing effect). So the tool asks questions and keeps
explanations behind them, opened only when the engineer is stuck.

**Success looks like:** a junior asks "why X and not Y?" and the engineer can walk through the
flow and defend each choice, including what Y would have cost, as if they had built it by hand.

## 2. Users

- **v1:** software engineers using Claude Code to build features. The first user is an Android
  engineer at a KYC / identity company (security-sensitive domain).
- **Secondary (v1, via shared packets):** teammates and juniors learning a feature someone
  else built with AI.
- **Later:** engineers on other agents (Cursor, Copilot, Gemini CLI), then researchers and
  other knowledge workers.

## 3. Goals, non-goals, anti-goals

**Goals**
- Capture concepts, codebase path, and decisions automatically during an AI session, with zero
  extra effort from the engineer.
- Produce a committed, shareable learning packet per feature/branch.
- Provide an interactive walkthrough (predict → check) whose depth scales with how new the
  material is to *this* engineer.
- Track personal understanding privately: learning debt, weak concepts, spaced review.
- Work across many repos and parallel features.

**Non-goals (v1)**
- Agents other than Claude Code (the packet format is designed to allow them later).
- IDE plugins, web dashboard, team analytics.
- Teaching general CS from scratch: the tool teaches what *this change* depends on.

**Anti-goals (failure even if it technically works)**
- **A reading list nobody opens.** If the main output is a document to read, the project failed.
- **A compliance / surveillance gate.** Personal scores must never be visible to managers or
  committed to the repo. The tool must never block a merge.
- **Slowing the AI down by default.** Capture must be invisible; the walkthrough is minutes,
  not hours.
- **Blaming the person.** Shared packets describe the code, never an individual's gaps.

## 4. Constraints

- Time: engineers will spend minutes per small PR and maybe 20–60 minutes on a large novel
  feature. Depth scales by **novelty to the engineer**, not just lines of code.
- No separate API key / cost for v1: generation and grading use the engineer's existing
  Claude Code session.
- Security: transcripts may contain secrets, internal URLs, test PII. Nothing unredacted may be
  committed. Raw capture stays on the local machine.
- Open source, easy to install as a Claude Code plugin.

## 5. Approaches considered

The options fall into layers rather than competing whole products:

| Layer | Option | Trade-off |
|---|---|---|
| Capture | **A. Claude Code plugin + hooks** | Reliable capture at the source, including rejected alternatives; Claude Code only |
| Capture | D. MCP server | Works with any MCP agent; depends on the agent choosing to call tools |
| Capture | E. Instruction pack only | Zero infra; unreliable, no tracking |
| Delivery | B. GitHub PR bot | Tool-agnostic, team-visible; sees diff only (decisions guessed), feels like compliance |
| Delivery | **C. Terminal walkthrough** | Lives where the engineer already works; one more command to remember |
| Delivery | F. Android Studio / IntelliJ plugin | Learning next to the code; heavy build, one IDE family |
| Delivery | G. Web dashboard | Long-term map and review; separate app, later layer |
| Agent mode | **H. Teach mode** (`TODO(human)` gaps) | Strongest learning; slower, so optional |
| Non-software | I. PR template + teach-back ritual | Free; depends on discipline, which breaks under deadlines |

**Chosen:** A (capture) + C (walkthrough) + H as an optional toggle later, with a **portable
packet format** so D, B, F, G can be added later as adapters, not rewrites.

**Why:** the most valuable data (rejected alternatives, dead ends, docs consulted) only exists
*inside the session* and is gone when it ends. Capturing at the source beats reconstructing it
from a diff. Personal-first delivery avoids the compliance-theatre trap.

**Decided by the user:** packets are **committed to the repo and shared** with the team.

## 6. Design

### 6.1 Overview

```
AI session (Claude Code)
  │  hooks + decision-logging instruction
  ▼
Raw capture ─ ~/.learn/sessions/<session-id>.jsonl      (local, unredacted, never committed)
  │  at session end / `/learn` / pre-push
  ▼
Packet build + redaction
  ▼
<repo>/.learn/<feature-slug>/packet.md + packet.json     (committed, shared)
  │  `/learn walk`
  ▼
Walkthrough (predict → check)
  ▼
~/.learn/progress.db  — scores, learning debt, review schedule   (private, global across repos)
  │
  ▼
Spaced review (`learn review`, nudged at session start)
```

Two kinds of storage, deliberately split (like a repo vs `~/.gitconfig`):
- **Knowledge about the code** → repo (`.learn/`), shared.
- **Knowledge about the person** → home folder (`~/.learn/`), private.

### 6.2 Capture (during the session)

Claude Code hooks run small scripts at lifecycle events. Each appends structured events to the
session's raw capture file.

| Hook | Fires when | Captures |
|---|---|---|
| `SessionStart` | Session begins | repo, branch, session id; show "N reviews due" nudge |
| `UserPromptSubmit` | Engineer sends a request | intent ("add cert pinning") |
| `PostToolUse` | After edit / write / bash / web fetch | files changed, commands and errors, docs and URLs read |
| `PreCompact` | Before the conversation is summarized | snapshot of reasoning about to be lost |
| `Stop` / `SessionEnd` | Agent finishes | triggers packet build (6.3) |

**Hooks see actions, not reasoning.** To capture decisions, the plugin ships a skill /
instruction telling the agent: *at every meaningful design fork, log it* via a tiny command:

```
learn log decision --choice "pin intermediate CA" \
  --alternatives "pin leaf; public-key pin leaf + backup" \
  --why "leaf rotates ~90 days → forced app updates" --files ssl/TrustManagerFactoryProvider.kt
learn log concept --name "certificate pinning" --why-needed "..." --source <url>
```

The session transcript (available to hooks) is a fallback source: at build time it is mined for
forks and concepts the agent forgot to log.

Raw capture maps session → repo + branch, so parallel sessions in different repos/worktrees
never mix.

**Capture is opt-in per repo (decided by the user).** Hooks fire in every Claude Code session,
but they do nothing unless the repo contains `.learn/` (created by `learn init`). Repos without
it produce no raw capture at all, so personal or client work never piles up unredacted in
`~/.learn/sessions/`. Raw capture for a branch is deleted once its packet is built and its
fragments are written (retention details left to the builder).

### 6.3 Packet build

**Trigger and frequency (Claude's call, after review):** `Stop` fires at the end of *every*
agent turn, so hooks only do cheap, LLM-free work: appending raw capture events. The LLM packet
build runs only when the engineer runs `/learn` (typically once a feature is ready for a PR).
`SessionEnd` and the `pre-push` hook print a one-line reminder if the branch has new capture but
no up-to-date packet. This keeps the agent fast and avoids spending Claude usage on every turn.

**Committing (Claude's call, after review):** the tool writes packet files and shows the
redaction summary; the **engineer reviews and commits** them like any other file. The tool never
auto-commits. The `pre-push` reminder covers the "packet never lands" risk.

**Who writes it:** Claude Code itself, via the plugin's skill, reading the raw capture, the
transcript, the diff, and surrounding code. No separate API key.

**Person-neutral packets (Claude's call, after review):** the committed packet is the same for
everyone. It contains concepts, path, decisions, and questions for **every** concept the change
depends on, not only the ones its author found new. Novelty, estimated time, and which
questions to ask are computed **at walk time** against the walker's own private store, so the
packet never reveals the author's gaps and teammates get full coverage.

**Redaction (mandatory before writing to the repo):** strip secrets/tokens/keys (pattern-based
plus entropy check), internal hostnames/URLs (configurable allowlist for public docs), emails,
and anything that looks like personal data. Show the engineer a summary of what was redacted.
Configurable via `.learn/config` (extra patterns, allowed domains).

### 6.4 Packet format

One folder per feature, keyed by branch-derived slug:

```
.learn/
  config                       # redaction rules, allowed doc domains (optional)
  pki-cert-pinning/
    sessions/                  # redacted, append-only fragments, one file per session
      2026-12-14-<session-id>.json
    packet.md                  # human-readable, regenerated
    packet.json                # machine-readable, regenerated; drives the walkthrough
```

**Multiple writers (Claude's call, after review):** each session (any engineer, any worktree)
contributes one redacted, append-only fragment under `sessions/` (decisions, concepts, docs
read). `packet.json` / `packet.md` are **regenerated, never hand-merged**, from all fragments
plus the current diff. On a git conflict in the generated files, take either side and re-run
`/learn`. Fragments never conflict because each session writes its own file.

`packet.json` outline (exact schema left to builder):

- `meta`: slug, branch, commit SHA described, generated_at, agent (no person-specific fields)
- `concepts[]`: id (normalized, global), name, short explanation *in terms of this codebase*,
  why this change needs it, `resources[]`, code pointers (`file:line`)
- `codebase_path[]`: ordered steps of the end-to-end flow (e.g. server response →
  `TrustManagerFactoryProvider` → `CertPinningInterceptor` → `PkiRepository`), each with file
  pointers and a one-line role
- `decisions[]`: choice, alternatives considered, why chosen, cost of each alternative, files
- `questions[]`: generated questions (see 6.5), each linked to a concept / step / decision
- `resources` per concept, in priority order:
  1. docs the agent actually read in the session (the exact sources the code was based on)
  2. trusted references (official platform docs, relevant RFC sections, OWASP cheat sheets)
  3. pointers into this codebase

`packet.md` renders the same content for reading in GitHub. Packets describe the code, never a
person.

### 6.5 Walkthrough

A guided Q&A tour of what was built, where the engineer does the explaining.

**Where it runs (v1):** inside Claude Code as `/learn walk [slug]`. The agent conducts the
walkthrough conversationally and grades free-text answers. This is Claude's call: it gives LLM
grading with no API key. A standalone `learn` CLI handles status, review, and logging (6.7).

**Flow:**
1. Summary, computed for the walker: novelty, estimated time, counts of new concepts / path
   steps / decisions. Questions on concepts the walker already masters are skipped.
2. Questions in flow order, mixing three kinds:
   - **Trace**: "The server returns the cert chain. Which of your classes sees it first?"
     (multiple choice built from real class names in the diff)
   - **Decision**: "Why was the intermediate CA pinned, not the leaf? What would leaf pinning
     cost?" (free text, graded against the logged decision and rejected alternatives)
   - **Concept explain-back**: "In one or two sentences, what does OCSP check?"
3. After each answer: correct / partly / missed, the gap explained, plus the relevant resource and
   `file:line`. Explanations are shown only after an attempt.
4. Result: solid vs weak concepts, **learning debt** count, weak items queued for review.

Depth: low novelty ≈ 3–5 questions; high novelty ≈ 10–20, chunked so the engineer can stop and
resume.

The walkthrough never blocks anything. The engineer can skip it; the packet then shows as
"not walked" in `learn status`.

### 6.6 Private progress store

`~/.learn/progress.db` (SQLite), global across all repos:

- **concepts**: global normalized id, name, aliases (so "cert pinning" == "certificate pinning")
- **attempts**: concept/question, packet, result, timestamp
- **mastery** per concept: strength score, next review date (spaced-repetition schedule,
  SM-2-style or similar)
- **packets**: repo + slug, walked / not walked, learning debt (count of weak or unanswered items)

Learning debt for a packet = number of its new concepts/decisions not yet answered correctly.
Nothing in this store is ever committed or sent anywhere.

### 6.7 CLI and spaced review

```
learn status            # debt across all repos/features, reviews due, packets not walked
learn review            # 5-minute spaced review of due items (good for build / CI waits)
learn log ...           # used by the agent during capture
learn check             # flag stale packets (code they reference changed a lot since SHA)
```

Nudges: the `SessionStart` hook prints "3 reviews due · PKI packet not walked". Nothing pops up
uninvited beyond that.

`learn review` works without an LLM for multiple-choice and recall-with-self-grading items.
Free-text grading happens when review runs inside Claude Code (`/learn review`).

### 6.8 Multiple projects and features

- Packets are keyed by repo + branch slug. Parallel sessions write separate raw capture files.
- The global concept store means knowledge transfers: a concept mastered in project A is
  marked known in project B's packet, so B's walkthrough is shorter.
- `learn status` aggregates: "PKI: 2 weak · Payments refactor: 0 · Camera SDK: 5 weak".

### 6.9 Sharing and team use

- Packets are committed in `.learn/`. The plugin adds `.learn/** linguist-generated=true` to
  `.gitattributes` so GitHub collapses them in PR diffs.
- A teammate runs `/learn walk pki-cert-pinning` and gets the same walkthrough. Their scores go
  to *their own* `~/.learn/`, with novelty computed against their own knowledge.
- Staleness: each packet records the SHA it describes; `learn check` (and the walkthrough
  itself) warns when referenced files changed substantially since then.

### 6.10 Pre-PR touchpoint

An optional git `pre-push` hook: if the branch has an unwalked packet, print a one-line
reminder with the estimated time. Never blocks the push.

## 7. Distribution

- Open source; published as a Claude Code plugin (hooks + skill + slash commands) plus the
  `learn` CLI.
- Installs with one plugin install, then `learn init` in a repo (creates `.learn/`, updates
  `.gitattributes`, optionally installs the pre-push hook).

## 8. Release plan (decided by the user)

The smallest version that would have saved the PKI moment ships first.

| Release | Contents |
|---|---|
| **v0.1** | `learn init` (opt-in capture) · capture hooks + `learn log` decision/concept logging · `/learn` packet build with redaction and session fragments · `/learn walk` (trace, decision, explain-back questions, walk-time novelty) · basic private store: per-concept mastery and per-packet learning debt |
| **v0.2** | `learn review` / `/learn review` with spaced repetition · `learn status` across repos · `SessionStart` nudge |
| **v0.3** | Transcript-mining fallback for unlogged forks · `learn check` staleness · `pre-push` reminder · `.gitattributes` setup polish |

## 9. Later (beyond v0.3)

1. **MCP server** exposing `record_decision`, `record_concept`, `get_walkthrough`, so Cursor,
   Copilot, Gemini CLI, and others can capture into the same packet format.
2. **Teach mode** toggle: the agent leaves small `TODO(human)` gaps at key logic.
3. **Android Studio / IntelliJ plugin**: "why?" gutter markers on AI-written lines, code tour.
4. **Web dashboard**: knowledge map across packets, review, team "learning debt" view
   (aggregate only, opt-in).
5. **Knowledge workers beyond code**: research and writing sessions produce packets of sources,
   claims, and reasoning forks.

## 10. How we'll know it works

- The first user can walk a junior through the PKI-style flow after a walkthrough, without
  opening the code.
- Walkthroughs on high-novelty packets get completed (not skipped) most of the time.
- Packets get shorter over time for the same engineer (the global store is working).
- Teammates run walkthroughs on packets they didn't write.

## 11. Left to the builder

- Implementation language for the CLI and hook scripts.
- Exact `packet.json` schema and `packet.md` layout (within 6.4).
- Spaced-repetition algorithm details.
- Redaction pattern library and entropy thresholds (must meet 6.3).
- Concept normalization / alias strategy.
- How the `Stop` hook triggers packet build (blocking message to the agent vs. running a
  headless Claude Code call), as long as it needs no separate API key.
- Packet slug naming and handling of renamed or rebased branches.
- Plugin packaging and marketplace details; license (MIT suggested).
