# SPEC-001-r1

## Product ask

When an approved spec merges, create one GitHub Issue per task so the factory owner can trace each change to the exact requirements.

## Scope

The factory repository accepts one new numbered specification per PR. The read-only Spec Validator checks product clarity and feasibility before the Approver evaluates the change. Both must agree on the latest head. The existing tests and merge checks remain required.

After a trusted squash merge to main, the factory records the product ask, assigned criteria and permanent spec link on each Issue. Work is identified by repository, spec ID, revision and task ID. An approved newer revision replaces the previous requirements. Work against the previous revision is no longer eligible.

The validator and review gate are bootstrap changes. This first spec is replayed once the dispatcher is installed. Subsequent specs start the same handoff automatically. Each implementation task has its own PR.

The active revision is the highest merged revision of the same spec ID on main. Each new revision defines a complete replacement task list. For example, if revision 2 replaces revision 1, even a reused task ID gets a new Issue. Its body links to every previous task Issue. Keep completed Issues closed. Mark every open previous task superseded and close it as not planned. If previous work cannot be identified, stop for reconciliation.

For recovery, a match must be a non-PR Issue in this repository created by the workflow bot with the exact task marker for the approved merge and task. Only a recorded creation attempt permits recovery. After linking, use the stored Issue identity, not its editable text. A blocked handoff must fail the workflow visibly and preserve its prior records.

An implementation identifies a task with the spec key and task ID in its branch name. For example, `task/SPEC-001-r1/T02` binds the PR to the second task. For every assigned criterion, the PR must name a test or other reproducible check and its observed result. The Approver checks that evidence against the change and the approved text. A list of IDs alone is not evidence.

## Non-goals

No new paid infrastructure, automatic execution of Issue text or expansion of the product agent's writable folders. Consumer projects and owner-created product Issues retain their existing behavior. An Issue is a tracker, not authority to merge, deploy or change a requirement.

## Acceptance criteria

- AC-01: Reject a missing or ambiguous requirement before handoff. A draft, unmerged, mixed, unapproved or superseded spec cannot create new work.
- AC-02: For an approved spec with two tasks, create two Issues. Each shows the original ask, its own task and criteria, and a link pinned to the exact merged revision.
- AC-03: If GitHub creates an Issue but the response is lost, a replay recovers the same number from a verified match. With zero or multiple plausible matches, block instead of sending another create request.
- AC-04: If two runs handle one task concurrently, only one sends the create request. A replay after completion returns the same number even if the Issue was renamed or closed, without reopening it.
- AC-05: If a run stops between tasks, replay reuses completed tasks and creates only unattempted ones. A storage failure before a claim must not create an Issue.
- AC-06: An automated spec merge starts the handoff on main. A missed dispatch can be recovered by the merged PR number. Ordinary PRs do not start this workflow.
- AC-07: An implementation PR for a tracked task is reviewed against the original assigned criteria, not subsequent Issue edits. Removing AC-08 evidence from the T02 PR blocks approval even if ordinary tests pass. Supplying evidence for both criteria allows normal review.
- AC-08: An approved replacement revision links its tasks to the prior work and marks the replaced work superseded. An implementation against the older revision cannot merge through the factory.

## Verification

Exercise invalid and approved specs through the trusted review path. Check linked Issue numbers and bodies against the merged file. Simulate a lost response, simultaneous claims, a partial batch and storage failure; count writes as well as Issues. Compare the first successful run with a repeated dispatch. Test review with omitted evidence, a changed Issue and a replacement revision. Keep the existing owner-only and main-only checks in force.

## Tasks

- T01: AC-01, AC-02, AC-03, AC-04, AC-05, AC-06
- T02: AC-07, AC-08
