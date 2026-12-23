# SPEC-010-r1

## Product ask

Require a new commit after the Approval bot rejects a change so a maintainer cannot get the same rejected commit merged by editing the PR description or retrying review.

## Scope

Apply one rejection rule to the factory review and merge scripts. The decision key is the target repository and full PR head SHA, not a PR number, short SHA, branch, title, description, comment or diff. It applies to every PR in that repository using that commit, including previously rejected commits. A return to a rejected SHA is still blocked. A different SHA is eligible for normal independent review, not automatic approval.

A rejection is a GitHub commit status whose context is exactly `Approval bot`, creator login exactly `github-actions[bot]` and state exactly `failure`. Include all such failures, including stopped reviews recorded as failure. Read every page of that commit's status history using the existing repository API helper. The newest status comes first. A newer pending, error or successful status cannot erase a rejection. An infrastructure `error` is not a rejection; a later genuine success may replace it. No matching failure in an empty history permits review but never substitutes for approval at merge.

Before starting a model session, check the reviewed head's statuses. For a rejected head return a failing review explaining that a new commit is required. Do not send modified PR content to a model for that SHA. Keep this decision independent of the merge script, which reads the current head's complete status history again on each decision, including local workflow handoff. If status retrieval fails, stop without approval or merge; do not convert a failed API request into an empty history. This policy uses statuses visible at check time; it does not make GitHub reads and writes atomic.

## Non-goals

No new privileges, changes to workflows or consumer pins, automatic correction commits, overrides, proof of semantic differences between commits, or changes to post-merge specification replay. The existing tests, trusted creator check, unresolved threads, outstanding change requests, spec evidence and exact-SHA merge checks remain mandatory.

## Acceptance criteria

- AC-01: Before model review, read all pages of statuses for the exact head in the target repository. Any `Approval bot` failure from `github-actions[bot]` blocks review of that SHA without an agent call, even after a PR edit, reopen or manual rerun. Return a failing review asking for a new commit. An API read failure must not result in approval.
- AC-02: Independently stop merge and local readiness for the same rejection anywhere in that head's paginated history, including behind a newer trusted success and passing tests. Do not merge on a failed history read. A different SHA must pass all normal gates using its own statuses.
- AC-03: Only the exact context, creator and failure state above make a rejection permanent. With no such failure, preserve normal review and merge behavior, including recovery from an earlier error, waiting for missing or pending approval, and stopping for a latest untrusted approval or failed tests. Document the difference between retrying an infrastructure error and correcting a rejection.

## Verification

In the implementation PR simulate a failed review with edited PR text and a fresh pending status ahead of the failure. Expect no model calls and a failure message requiring a new commit. Simulate a trusted success on page one and an older trusted failure on page two with green tests. Expect no merge request. Repeat on a different head with only trusted success and green checks: normal review and merge are permitted. Fail the status read on each path; neither may proceed. Check a newer trusted success with an older error, unrelated context or other creator's failure does not create a permanent block. Retain the existing negative merge cases.

## Tasks

- T01: AC-01, AC-02, AC-03
