# SPEC-035-r1

## Product ask

Let the deployed Developer correct a rejected factory-generated product PR in this repository at most twice, with fresh tests and independent review for each correction.

## Tests

- When the private Approver decision finds only missing tests for an unchanged verified request, let Developer add meaningful tests without changing source or removing existing assertions. For incorrect behavior alone, permit the necessary product fix with a regression test. Keep unrelated files unchanged.
- For each eligible correction require the existing guard, sealed tests and independent Reviewer to pass before appending a commit to the same PR. Failed tests, refusal or unavailable infrastructure must stop without a commit.
- Reject a generated proposal for a missing test, then reject its first correction for incorrect behavior. Expect a new guarded Developer attempt and a fresh sealed test run and independent review for each. Let the second correction pass both new PR checks. An unresolved discussion must still block merging until resolved.
- On each new commit start fresh Build and Approval checks. The rejected revision stays rejected and earlier passing results never authorize the new revision. Merge only through the normal gate after both pass and all discussions are resolved.
- Reject the original and both fixes. Expect exactly two attempts, no third change and a manual next step. Replaying a decision or racing two runs on one revision must not create an extra attempt or commit.
- Try a mixed, unclear, safety or permissions finding, an ordinary PR or a repair instruction in a comment. None may start a repair. Change the Issue, close the PR, replace the branch or add an unverified commit before work or before publication: never overwrite or publish against changed work.
- On both the Issue and PR, see the attempt count, Developer role, check links and current result or manual next step. Private request details, review category, model output and logs must remain absent.

## Acceptance criteria

- Start automatically only in this repository on a trusted private Approver rejection solely for tests or solely for behavior on the exact current verified factory proposal or verified repair. Ordinary PRs, comments, mixed, uncertain, unsafe or permission-related findings cannot trigger work.
- Before generation and again before publication verify the same open PR, original branch, current head, request record and unchanged open Issue. Stop without publishing if any check fails. Never overwrite an intervening edit.
- Use the deployed Developer within the existing product scope. Preserve unrelated work and existing assertions. Test repairs only add meaningful tests without changing source. Behavior repairs correct the requested behavior and include a regression test.
- Each attempt independently requires a fresh guard check, passing sealed tests and independent Reviewer approval before a separate trusted publisher appends one correction to the same PR. No agent gains write authority. Refusal, failed tests or unavailable checks stop without a commit.
- Allow a second attempt only after a new eligible rejection of the first correction. Count at most two attempts per original request and one per rejected head across races and replays. Stop for manual handling on error or exhaustion.
- Start fresh Build and Approver checks for each corrective commit. Preserve every rejected revision. Earlier results never authorize a new revision. Merge only through the normal gate after both new checks pass and all discussions and change requests are resolved.
- Update the verified Issue and PR activity reports with Developer attribution, attempt count, check links, result and next step, including manual intervention after a stop. Never disclose the request, private category, model output or logs.
