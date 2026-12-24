# SPEC-014-r2

## Product ask

Let the owner run a bounded scorecard pilot where the deployed Developer chooses what to read through GitHub MCP, tests its proposal in isolation and hands it to an independent Reviewer.

## Tests

- Replace the two old assignments with this pilot. Dispatch a different active, approved single-task feature whose first test is exactly Factory target: scorecard-report. Only a fresh owner dispatch on main may start it. A rerun, other caller, other branch, missing opt-in, superseded feature or missing open task must not call agents.
- Use only the approved ask, examples and criteria, not edits to the Issue. Require Security Guard approval and a numbered Planner plan. Developer can read tests first or source first through read-only GitHub MCP at the dispatch revision. Block a missing read, a different file, mismatched bytes, secrets or MCP failure without a fallback.
- Change only report(batch) in factory/scorecard.py and append new tests to factory/tests/test_scorecard.py. Reject modifications to original tests, extra statements, unsafe code and attempts to run arbitrary commands. Ordinary product work must still have no access to these tools or files.
- After both reads try a failing proposal then a passing one. Check the guard before each sealed run of the full scorecard suite. Return only pass or fail to Developer. A passing trial followed by a failure, no trial, a runner error, a fourth trial, a ninth turn or a ninth tool call cannot produce a result.
- After SUBMIT on the latest passing trial and independent Reviewer approval, recheck the same active task and publish only its revision-bound proposal for one day. Rejection, closed or changed assignment or any failure yields no proposal. Never edit the checkout, open a PR, merge or deploy in this pilot.
- Submit on turn eight after a passing trial and inspect the one-day artifact: it must contain only the opted-in spec key, T01, linked Issue number, full dispatch revision, changed report and appended tests from that trial. Repeat with the feature superseded before handoff: expect no artifact.
- Refuse a guard rejection, a missing numbered plan or a proposal with duplicate test names. Do not start trials on any of these failures. A Reviewer rejection after a passing trial must not trigger a retry or a handoff.
- Show the linked task's progress, roles, bounded trial outcomes and next step without source, requirements, prompts or raw logs. A stopped run must show manual attention rather than success.

## Acceptance criteria

- Supersede both SPEC-014-r1 assignments with one pilot. Accept only a fresh owner dispatch on main in this repository naming a separate active approved feature with exactly one task T01 and the exact first test Factory target: scorecard-report. Refuse reruns, other callers, other branches and missing or superseded opt-ins before invoking agents.
- Verify the pinned feature revision and immutable open task binding before work and immediately before handoff. Ignore editable Issue prose. Use the approved ask, any examples and assigned criteria. Require Security Guard approval and a numbered Planner plan before Developer starts.
- Let only the deployed Developer choose read order and request trials. Before any trial require both factory/scorecard.py and factory/tests/test_scorecard.py through the official read-only GitHub MCP at the dispatch revision. Verify exact committed regular file contents and check for secrets before disclosure. Refuse other paths, commands, missing reads, mismatches and MCP failure without fallback. Preserve ordinary product access limits.
- Replace only report(batch) and append only new, distinct test functions under the fragment restrictions of SPEC-014-r1. Preserve all original tests and unrelated bytes. For every trial start from the same committed files, check safety and require guard approval before running the entire scorecard suite in isolation. Never run proposals on the host. Return only pass or fail to Developer.
- Enforce eight Developer turns, eight calls and three trials at most. Allow a corrected trial after an assertion failure. A failed latest trial invalidates any earlier pass. Stop on malformed input, refusal, infrastructure failure or exhaustion. Accept SUBMIT through turn eight only after the latest passing trial and require independent Reviewer approval without retrying a rejection.
- Only after approval and unchanged eligibility publish one JSON artifact for one day containing exactly spec, task, issue, revision, report and tests as defined in SPEC-014-r1. Bind it to the opted-in feature, T01, verified Issue, full dispatch revision and latest passing fragments. Any failure leaves no proposal. Keep generation read-only: no checkout edits, PR, merge or deployment.
- Report role and trial progress, outcome and next step on the verified task through separate trusted reporting. Expose no submitted content, raw logs or private details. Blocked work must request manual attention.
