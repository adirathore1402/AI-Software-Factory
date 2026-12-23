# SPEC-003-r1

## Product ask

Let the factory reviewer read a task's linked GitHub Issue so an eligible PR reaches the Approver.

## Scope

This document defines a future repair. Its merge creates the tracking Issue for T01, not a permission change. The workflow change and evidence for both criteria belong to the separate implementation PR for that Issue.

The `review` job of `.github/workflows/approve.yml` must read the linked Issue's numeric ID, creator and state. The pilot stopped at the Issue lookup before reaching the Approver. Add only `issues: read` to this job's existing token permissions. Keep `contents: read`, `pull-requests: write`, `statuses: write` and `id-token: write` for the existing review operations. The separate merge job keeps its current permissions.

This is one workflow permission correction. No change to how a decision is made. For example, branch `task/SPEC-002-r1/T01` is linked to Issue #70. The existing gate compares the Issue ID with its recorded ID, requires the workflow bot as creator, verifies the spec revision is active and checks that the Issue is open. The PR must close that Issue and include evidence for each criterion of that task. Issue text is not a source of requirements.

## Non-goals

No new credentials, changes to merge authority, exceptions to task checks or changes to consumer repositories.

## Acceptance criteria

- AC-01: In the approval workflow the only difference in job permissions is `issues: read` added to `review`. No other job or workflow changes permissions.
- AC-02: Given the matching open Issue #70 and complete evidence for SPEC-002-r1 task T01, the review can read that Issue, retrieve the three assigned criteria from the approved file and call the Approver. Either a positive decision or a request for changes counts as a completed review. A closed Issue instead produces a failed approval check; no Approver call or merge occurs.

## Verification

For AC-01 compare the two parsed workflow permission maps. For AC-02 run the existing task check with the open task and a simulated closed task, without changing the live Issue. Record the observed results in the T01 PR. After the fix reaches main, repeat the review on PR #71 and confirm that the workflow logs a completed Approver call instead of stopping at the Issue lookup.

## Tasks

- T01: AC-01, AC-02
