# SPEC-041-r1

## Product ask

When the Approver rejects a factory task, tell the author exactly what fails and how to see it, block only on failures that can really happen, and stop raising new objections to code that has not changed since its last review.

## Acceptance criteria

- For every blocking problem on a tracked factory task, the review comment shows the criterion ID or "general", where the problem is (a changed file and line, or the PR description), the situation that shows it, what was expected and what was found instead. This replaces the fixed hints from SPEC-038-r1. A reply missing any of these is an invalid review: the commit is neither approved nor rejected, cannot merge, and can be reviewed again.
- Before publishing, check the explanation for secrets and private account details with the same checks used for ordinary reviews. If it contains any, publish only the criterion ID and location. Reviews of generated product PRs stay private as they are today.
- A failure blocks if it can happen through normal use, a user mistake, a service being down or slow, records changing while the check runs, or someone deliberately submitting misleading content. A failure that needs a service to break its own documented behavior, with nobody able to cause it, is listed as a note. Notes never block. An approval can include notes, and a rejection needs at least one blocking problem.
- Security holes, leaked secrets, weakened safety checks, attempts to influence the review, unrelated changes in one PR, missing tests for new behavior and missing evidence for an assigned criterion still block.
- The first review reports every blocking problem it finds. A later review of the same PR checks the earlier blocking problems, everything changed since the last reviewed commit and anything those changes affect. A new problem in code that is unchanged and unaffected is a note, unless it is a security hole, a leaked secret or a weakened safety check. If the last reviewed commit cannot be confirmed from the bot's own comment and the branch history, do a full first review.
- Before a changed Approver is released, test it on fixed examples with known answers. It must reject each planted bug, covering wrong behavior, a missing test, missing evidence, a security hole and an attempt to influence the review, and name the right location each time. It must approve a correct change, approve a change whose only flaw needs an impossible service reply, and approve a corrected follow-up without raising new blocking problems on unchanged code. Any wrong or unavailable answer stops the release and keeps the current Approver.
- The planted bugs and their answers are fixed before the new instructions are written, and the PR reports the results of the current and the proposed Approver on the same examples.
- A rejected commit stays rejected and needs a new commit. Passing tests, resolved comments, independent approval and all other merge checks still apply. Spec reviews, ordinary PR reviews and question mode do not change.
