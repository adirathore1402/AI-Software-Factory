# SPEC-035-r1

## Product ask

Let the deployed Developer correct a rejected factory-generated product PR in this repository at most twice, with fresh tests and independent review for each correction.

## Tests

- When the private Approver decision finds only missing tests for an unchanged verified request, let Developer add meaningful tests without changing source or removing existing assertions. For incorrect behavior alone, permit the necessary product fix with a regression test. Keep unrelated files unchanged.
- For each eligible correction require the existing guard, sealed tests and independent Reviewer to pass before appending a commit to the same PR. Failed tests, refusal or unavailable infrastructure must stop without a commit.
- On each new commit start fresh Build and Approval checks. The rejected revision stays rejected and earlier passing results never authorize the new revision. Merge only through the normal gate after both pass and all discussions are resolved.
- Reject the original and both fixes. Expect exactly two attempts, no third change and a manual next step. Replaying a decision or racing two runs on one revision must not create an extra attempt or commit.
- Try a mixed, unclear, safety or permissions finding, an ordinary PR or a repair instruction in a comment. None may start a repair. Change the Issue, close the PR, replace the branch or add an unverified commit before work or before publication: never overwrite or publish against changed work.
- On both the Issue and PR, see the attempt count, Developer role, check links and current result or manual next step. Private request details, review category, model output and logs must remain absent.

## Acceptance criteria

- Only a trusted private test-only or behavior-only rejection for the exact current verified factory proposal or verified previous repair can start work. Recheck the open PR, unchanged original Issue, request record and head before generation and publication. Stop on unsafe, mixed, permission-related, uncertain or changed work.
- Use Developer within the existing product scope. Preserve unrelated work and existing assertions. Test fixes only add tests; behavior fixes include regression coverage. Require guard approval, sealed tests and independent Reviewer approval before a separate trusted publisher appends a correction. No agent gains write authority.
- Attempt at most two repairs per original request and one per rejected head across races and replays. Stop on errors or exhausted attempts. Each new head needs fresh Build, Approver and normal merge gates. Never clear an earlier rejection.
- Update both linked activity reports with roles, attempt count, evidence links and next step, including manual intervention after a stop. Never disclose private inputs, findings or logs.
