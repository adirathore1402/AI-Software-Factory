# SPEC-014-r2

## Product ask

Let the owner run a bounded scorecard pilot where the deployed Developer chooses what to read through GitHub MCP, tests its proposal in isolation and hands it to an independent Reviewer.

## Tests

- Replace the two old assignments with this pilot. Dispatch a different active, approved single-task feature whose first test is exactly Factory target: scorecard-report. Only a fresh owner dispatch on main may start it. A rerun, other caller, other branch, missing opt-in, superseded feature or missing open task must not call agents.
- Use only the approved ask, examples and criteria, not edits to the Issue. Require Security Guard approval and a numbered Planner plan. Developer can read tests first or source first through read-only GitHub MCP at the dispatch revision. Block a missing read, a different file, mismatched bytes, secrets or MCP failure without a fallback.
- Change only report(batch) in factory/scorecard.py and append new tests to factory/tests/test_scorecard.py. Reject modifications to original tests, extra statements, unsafe code and attempts to run arbitrary commands. Ordinary product work must still have no access to these tools or files.
- After both reads try a failing proposal then a passing one. Check the guard before each sealed run of the full scorecard suite. Return only pass or fail to Developer. A passing trial followed by a failure, no trial, a runner error, a fourth trial, a ninth turn or a ninth tool call cannot produce a result.
- After SUBMIT on the latest passing trial and independent Reviewer approval, recheck the same active task and publish only its revision-bound proposal for one day. Rejection, closed or changed assignment or any failure yields no proposal. Never edit the checkout, open a PR, merge or deploy in this pilot.
- Show the linked task's progress, roles, bounded trial outcomes and next step without source, requirements, prompts or raw logs. A stopped run must show manual attention rather than success.

## Acceptance criteria

- Supersede SPEC-014-r1 with a single owner-only, first-attempt pilot on main in this repository. Verify a separate pinned active approved T01 feature with the exact first test Factory target: scorecard-report and its immutable open task binding before work and before handoff.
- Guard the pinned requirements, use the numbered plan and let only Developer choose bounded reads and trials. Verify both fixed files through read-only GitHub MCP against safe committed blobs before testing. Never fall back or broaden ordinary product access.
- Retain the fragment restrictions and sealed trial rules of SPEC-014-r1, using factory/tests/test_scorecard.py for tests. Preserve all original tests and unrelated bytes. Guard each proposal and expose only pass or fail. Limit Developer to eight turns, eight calls and three trials; stop on invalid input or infrastructure errors.
- Only SUBMIT after the latest passing trial, independent Reviewer approval and unchanged eligibility may yield the six-field one-day proposal defined in SPEC-014-r1. No partial result, checkout edits, code publication, merge or deployment. Keep generation read-only.
- Report role and trial progress, outcome and next step on the verified task through separate trusted reporting. Expose no submitted content, raw logs or private details. Blocked work must request manual attention.
