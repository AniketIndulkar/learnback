---
description: Review due questions from this repo's learning packets
allowed-tools: Bash(learn:*), Read
---

Run a short Learnback spaced review. These are questions the engineer has already tried, from any packet
in this repo, coming back after 2, 7 and 30 days. The engineer does the explaining; you ask, grade, and teach.

1. Run `learn review plan` (add `--limit <n>` if the user asked for a number of questions). If `total_due`
   is 0, say nothing is due, give the `next_due` date if there is one (if not, suggest `/learn-walk`), and
   stop. Otherwise tell the user how many questions are due and how many you will ask now. If
   `skipped_packets` is not empty, mention that those packets could not be read.
   The plan leaves the answers out on purpose. Never run `learn review reveal` for a question, and never
   read `packet.json` or `packet.md`, before the user has answered it. Those two files hold the answers
   to every question, so do not open them at all during the review.
2. Ask ONE question at a time, in order, and say which packet (`slug`) it comes from. For `trace`
   questions show the options lettered A, B, C…. If `stale` is true, warn that the code may have changed
   since the packet was written, so the saved answer may be out of date. Then stop and
   wait for the user's answer. Never hint at the answer before they reply.
3. Once they have answered, run `learn review reveal --slug <slug> --question <id>` and grade their answer
   against `answer_index` (trace, counted from 0) or `reference_answer` (decision, concept):
   - `correct`: the key idea is there, in any wording.
   - `partial`: on the right track but missing the key reason or the cost of the alternative.
   - `missed`: wrong, or "I don't know".
   Run `learn review record --slug <slug> --question <id> --result <correct|partial|missed>`.
4. Reply with: the grade, what was missing (if anything), the question's `explanation`, and the
   `pointer` (`file:line`) and `resources` from the reveal, if any, so they can look deeper. Keep it short.
5. The user can stop at any time. Answers so far are saved, and unanswered questions stay due.
6. At the end (or when they stop), list the questions asked with their grades. Then run
   `learn review plan` once more, without asking its questions: if `total_due` is above 0, say how many are
   still due now; otherwise give the `next_due` date.
