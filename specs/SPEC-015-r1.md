# SPEC-015-r1

## Product ask

Let me request a factory change in plain English without having to design the solution.

## Scope

For each new request or revision, I describe one outcome. Here is a complete example after the usual title:

    ## Product ask
    Show me which version was tested so I can reproduce a failure.

    ## Tests
    - Start testing version A, then publish B. The result should still say A.

    ## Acceptance criteria
    - Each result shows the version that was tested.
    - Publishing a new version never changes an earlier result.

Keep the existing title, file naming, length and privacy rules. Use these exact headings in this order. Write the ask on one line and each example or criterion on its own line starting with a dash and a space. Ignore blank lines between bullets. Allow up to 99 criteria. Reject empty entries and extra sections.

This transition request uses the old form. Once the change is released, the new form is required for every new submission. A revision replaces the preceding request in full, without a separate replacement note. Keep the existing rules for closing unfinished work.

## Non-goals

Do not rewrite approved requests, reopen completed work or change who can approve or merge. This changes how agents handle requests, not when they start work.

## Acceptance criteria

- AC-01: New requests and revisions need only the three sections above, in order. Each needs an ask, at least one test and at least one acceptance criterion. The old form still works for past approvals, not new submissions.
- AC-02: The validator and approver accept a clear, testable request like the example without asking for engineering details. Reject a vague goal, conflicting outcomes or a test that does not show the requested result. The Planner's instructions make it responsible for choosing the technical steps and checks, not the writer.
- AC-03: Each new approved revision creates one Issue for all its criteria. The factory names the task T01 and numbers criteria AC-01, AC-02 and so on in order. The Issue and review both include the approved ask, tests and criteria. Retrying creates no duplicate. Editing the Issue does not change the requirements. Review still needs evidence for every criterion.
- AC-04: The guide shows the request from SPEC-012 in plain English so a new writer can follow the example without knowing how the factory works.

## Verification

Try the example above. Check the Issue and review, then retry with an edited Issue. Expect one Issue and the same approved requirements. Remove the test or say only "make it better" and check that the request stops. Try a second revision and confirm the first can no longer be used for new work. Check the agent instructions before release and try the example with the updated agents after release.

## Tasks

- T01: AC-01, AC-02, AC-03, AC-04
