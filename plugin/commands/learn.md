---
description: Build this branch's learning packet
allowed-tools: Bash(learn:*), Bash(git:*), Read, Write, Grep, Glob
---

Build the Learnback learning packet for the current branch. The packet captures what the engineer
would have learned by building this change by hand: concepts, the end-to-end codebase path, and
the design decisions with their rejected alternatives.

1. Run `learn context` and read the JSON: `slug`, `base_ref`, `diff_stat`, `local_capture` (this
   branch's prompts, commands and their output, logged decisions and concepts, docs read; local only,
   never committed), `fragments` (earlier committed sessions), `existing_packet`, and `packet_path`
   (a gitignored draft file).
2. Use prompts and command output only to understand intent and dead ends. Never copy them, or any
   personal data, test identities, secrets or internal hostnames they contain, into the packet.
3. Read the diff (`git diff <base_ref>...HEAD`) and enough surrounding code to trace the feature end to end.
4. Write the draft at `packet_path` as JSON with exactly this shape:
   - `meta`: `slug`, `branch`, `commit_sha` (current HEAD), `generated_at` (ISO 8601), `agent` (`"claude-code"`).
     No other meta keys: never `novelty`, `est_minutes`, `author`, `score`, or `debt`.
   - `concepts[]`: `id` (kebab-case), `name`, `aliases[]`, `explanation` (in terms of THIS codebase),
     `why_needed`, `resources[]` of `{title, kind: "session_doc"|"reference"|"code", url?, pointer?}`,
     `code_pointers[]` (`file:line`). Include EVERY concept the change depends on, not only ones that seem
     new: walkthrough depth is personalised later, per reader. List docs read in the session first
     (`kind: "session_doc"`), then trusted references (official platform docs, RFC sections, OWASP),
     then code pointers.
   - `codebase_path[]`: ordered `{step, role, files[]}` from entry point to result.
   - `decisions[]`: `{id, choice, why, alternatives[] of {option, cost}, files[]}`. Start from logged
     decisions in the fragments; add forks visible in the code that were not logged.
   - `questions[]`: `{id, kind, prompt, explanation, pointer?}` plus:
     - `trace`: `options[]` built from REAL class or function names in this change, `answer_index`, `step`
       (must equal a `codebase_path` step).
     - `decision`: `decision_id`, `reference_answer` (the why plus what the alternatives cost).
     - `concept`: `concept_id`, `reference_answer`.
     Aim for one trace question per important path step, one per decision, one per concept.
   Write about the code, never about a person ("the app pins…", not "you didn't know…"). If
   `existing_packet` is present, extend and update it rather than starting over.
5. Run `learn packet finalize`. It validates the draft, redacts it, re-validates, and publishes
   `packet.json` and `packet.md`. If it lists problems, fix the draft and run it again until it succeeds.
6. Run `learn fragment write`. This saves this session's redacted decisions, concepts, files and
   commands as a fragment and deletes the local raw capture.
7. Tell the user the packet path and both redaction summaries, and that they should review `.learn/`
   and commit it with their change. Never run `git commit` yourself. Suggest `/learn-walk` next.
