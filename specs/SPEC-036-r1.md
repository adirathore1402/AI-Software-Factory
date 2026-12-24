# SPEC-036-r1

## Product ask

Let the owner preview a verified summary of who did the work and what passed for a factory task or generated product PR, without writing comments or changing approval decisions.

## Tests

- Preview an assigned task without a PR. Show its approved spec, Issue and waiting state. For a linked owner-opened PR declaring chat assistance, show both numbers, the owner role and reported chat assistance. Remove the declaration: show unknown implementation, even after approval.
- For an automation-opened product PR bound to the original request, credit Developer for the tagged proposal only. Show later unverified edits as unknown. Refuse an unrelated branch, missing record or wrong closing reference.
- On revision A show the linked successful Build and Approval bot decision. On revision B with no checks show both pending and wait for checks. Fail Build with review pending or approved, or reject review despite passing tests: ask for corrections. Cancellation with no failure calls for investigation, not a code fix.
- Have the owner merge a bot-opened PR and automation merge an owner-opened one. Show their distinct merger roles. Link a successful release for the merge revision, flag a failed release even if another revision succeeded, and distinguish no release required from missing evidence.
- Include SampleAuthor, HiddenGoal and PrivateTrace as a name, requirement and log entry, plus a comment claiming approval. Expect no copied content, no approval from comments and no writes.

## Acceptance criteria

- Verify the tracked assignment or original product request independently of submitted prose. Show the spec and waiting state on an unstarted task, both linked numbers for a PR, opener and merger roles, reported versus unknown authorship and verified original Developer work distinct from later edits.
- Refuse unrelated branches, missing identity records and wrong closing links. Label the opener and merger independently as owner, automation, contributor or unknown. Approval alone never establishes authorship.
- Link Build and Approval bot evidence for the current head only. A new revision starts pending. Use the first matching recommendation: request corrections for a failed test or rejected review, investigate interrupted or conflicting checks, wait for missing or pending checks, otherwise await remaining merge checks.
- Link release outcomes only for the exact merge revision. Report failures even when another revision succeeded. Distinguish a verified lack of required releases from unavailable policy or missing run evidence. When historical policy is unknown, still show confirmed runs without claiming completeness.
- Produce a read-only preview using role labels and verified evidence. Never copy names, requirements or logs, accept comments as decisions, or change workflow or merge behavior.
