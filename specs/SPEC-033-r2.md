# SPEC-033-r2

## Product ask

Have the Approver read the verified factory task and return one structured decision, so the factory never has to guess a verdict from prose or Markdown.

## Acceptance criteria

- Only the Approver reviewing a verified factory task may read its assignment or submit this decision. Other agents, questions, spec reviews, ordinary reviews and product reviews retain their existing behavior without these operations.
- Before each decision require one fresh, read-only get_task_context call with no arguments. A wrong link or missing, redirected, repeated or failed lookup blocks approval. The factory supplies the pinned spec and task identifiers, approved goal, any examples and only assigned criteria through that call, not in the opening prompt or from editable Issue prose.
- Require one subsequent submit_task_review call with exactly one decision (APPROVE or CHANGES) and a list of distinct failed criterion IDs from this assignment. Approval requires an empty list. Changes always block, including general findings with no criterion ID. Neither operation writes to GitHub or grants merge authority.
- Require completed responses and calls. Allow internal reasoning but reject any other output alongside either call, including commentary, refusals and extra calls. Missing, malformed, premature, conflicting or incomplete decisions block approval without guessing from text or retrying for a better answer.
- Record safe operation names and outcomes without logging or publishing returned requirement text, raw agent output or private details. Show the decision and any verified failed IDs. Existing test, review and merge gates still apply.
- Exercise the same review path on a matching and a conflicting change. With complete evidence and a task requiring zero on empty, approve zero and request changes for blank even if the Issue says blank. Verify a failed test still prevents merging an approved change.
