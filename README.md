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

## Quickstart

```bash
cd your-repo
learn init            # opt this repo in (capture is off everywhere else)
```

1. Work with Claude Code as usual. Hooks quietly record files changed, docs read and commands run,
   and Claude logs design forks and concepts with `learn log`.
2. When the feature is ready, run `/learn`. Claude writes `.learn/<branch>/packet.json` and
   `packet.md`; Learnback validates and redacts them.
3. Review `.learn/` and commit it with your change.
4. Run `/learn-walk`. Answer trace, decision and concept questions, and get graded with pointers
   into the code. Stop any time; it resumes.

Teammates can run `/learn-walk` on a packet you committed. Their progress is their own.

## Privacy

- **Opt-in per repo.** Hooks do nothing in repos without `.learn/`.
- **Raw capture stays local** in `~/.learn/sessions/` and is deleted once its redacted fragment is written.
- **Redaction is mandatory** before anything is written to `.learn/` (keys, tokens, JWTs, emails,
  internal URLs, high-entropy strings, plus your own patterns in `.learn/config`).
- **Scores are private.** Mastery and learning debt live in `~/.learn/progress.db`, are never
  committed, and are never sent anywhere. Committed packets never describe a person.

## Development

```bash
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/pytest
```

Design: `docs/superpowers/specs/2026-12-16-learning-packets-design.md`. License: MIT.
