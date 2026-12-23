# SPEC-015-r1

## Product ask

Let me request a factory change in plain English without having to design the solution.

## Scope

For each new request or revision, I describe one outcome under three headings:

- Product ask: What do I want and why?
- Tests: What should I try and what should happen?
- Acceptance criteria: What must be true before I accept the change?

Use the existing title and file naming rules. Write the ask on one line and use one plain bullet per example or criterion. The factory handles numbering and links a revision to the previous one. This last transition request uses the old form.

## Non-goals

Do not rewrite approved requests, reopen completed work or change who can approve or merge.

## Acceptance criteria

- AC-01: New requests and revisions need only the three sections above, in order. Each needs an ask, at least one test and at least one acceptance criterion. The old form still works for past approvals, not new submissions.
- AC-02: The validator checks that the outcome is clear and testable. The Planner owns the technical steps. Neither the validator nor the approver asks the writer for file names, commands, version numbers or a task list just to explain how to build it.
- AC-03: An approved request creates one Issue with the ask, tests and all criteria in order. Retrying creates no duplicate. Review uses the approved text even if the Issue changes and still requires evidence for every criterion.
- AC-04: The guide shows the request from SPEC-012 in plain English so a new writer can follow the example without knowing how the factory works.

## Verification

Try a request to show which version a test ran against. Include a test where a newer version arrives later. The original version should still be shown. Check that the request reaches review without a technical plan. Remove the test or say only "make it better" and check that the request stops. Try a second revision and confirm the first can no longer be used for new work.

## Tasks

- T01: AC-01, AC-02, AC-03, AC-04
