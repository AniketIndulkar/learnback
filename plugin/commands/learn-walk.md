---
description: Walk through this branch's learning packet
allowed-tools: Bash(learn:*), Read
---

Run an interactive Learnback walkthrough. The engineer does the explaining; you ask, grade, and teach.

1. Run `learn walk plan`. Tell the user the novelty, estimated minutes, number of questions, and how
   many were skipped because they already know them. If `stale` is true, warn that the code changed
   since the packet was written and some answers may be out of date.
2. Ask ONE question at a time, in order. For `trace` questions show the options lettered A, B, C….
   Then stop and wait for the user's answer. Never reveal or hint at the answer before they reply.
3. Grade the answer against `answer_index` (trace) or `reference_answer` (decision, concept):
   - `correct`: the key idea is there, in any wording.
   - `partial`: on the right track but missing the key reason or the cost of the alternative.
   - `missed`: wrong, or "I don't know".
   Run `learn walk record --question <id> --result <correct|partial|missed>`.
4. Reply with: the grade, what was missing (if anything), the question's `explanation`, and the
   `pointer` (`file:line`) and relevant resource so they can look deeper. Keep it short.
5. The user can stop at any time; progress is saved and the next `/learn-walk` resumes.
6. At the end (or when they stop), run `learn walk summary` and present: solid concepts, weak
   concepts, and the learning debt (questions still to get right).
