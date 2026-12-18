# Learnback

AI agents can build a feature in days that you then can't explain. Learnback captures what you
*would* have learned building it by hand (concepts, the end-to-end code path, and every
"why X, not Y" decision), commits it next to the code as a **learning packet**, and walks you
through it with questions before you merge.

## Install

```bash
pipx install git+https://github.com/AniketIndulkar/learnback   # provides the `learn` command
```

Then add the `plugin/` directory of this repo as a Claude Code plugin. It registers the capture
hooks and two commands: `/learn` and `/learn-walk`.

The hooks look for `learn` on your PATH, then in `$PIPX_BIN_DIR`, `~/.local/bin`, `/opt/homebrew/bin`
and `/usr/local/bin`, so they also work when Claude Code is opened from the Dock. If `learn` is
missing, you get a warning at session start in repos that use Learnback.

## Quickstart

```bash
cd your-repo
learn init            # opt this repo in (capture is off everywhere else)
```

1. Work with Claude Code as usual. Hooks quietly record files changed, docs read and commands run,
   and Claude logs design forks and concepts with `learn log`.
2. When the feature is ready, run `/learn`. Claude writes a gitignored draft; Learnback validates,
   redacts and publishes it as `.learn/<branch>/packet.json` and `packet.md`.
3. Review `.learn/` and commit it with your change.
4. Run `/learn-walk`. Answer trace, decision and concept questions, and get graded with pointers
   into the code. Stop any time; it resumes.

Teammates can run `/learn-walk` on a packet you committed. Their progress is their own.

## Privacy

- **Opt-in per repo.** Hooks do nothing in repos without `.learn/`.
- **Raw capture stays local** in `~/.learn/sessions/` (owner-only permissions). It is deleted once its
  redacted fragment is written, and pruned after 30 days otherwise. Prompts and command output are
  never committed.
- **Redaction is mandatory** before anything is written to `.learn/`: keys, tokens, JWTs, hex and
  high-entropy secrets, credential URLs, internal URLs, emails, phone numbers, card numbers (Luhn),
  IBANs, UK NI numbers, passport numbers and dates of birth, plus your own patterns in `.learn/config`.
  Absolute paths are made repo-relative, and home folders become `~`, so your username stays out.
  Still review `.learn/` before committing.
- **Scores are private.** Mastery and learning debt live in `~/.learn/progress.db`, are never
  committed, and are never sent anywhere. Committed packets never describe a person.

## Development

```bash
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/pytest
```

Design: `docs/superpowers/specs/2026-12-16-learning-packets-design.md`. License: MIT.
