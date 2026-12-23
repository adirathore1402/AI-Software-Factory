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

Keep the usual title (for example, `# SPEC-016-r1`) and matching file name. Keep the existing privacy checks, 30,000 character limit and one-line ask of up to 400 characters. Use the three headings shown above exactly as written, starting at the left margin. Write each example or criterion on its own line starting with `- ` followed by nonblank text. Ignore blank lines between entries. Allow one or more tests and 1 to 99 criteria. Reject empty entries, extra sections and text outside the three sections apart from the title.

This transition request uses the old form. After the change merges, every spec submitted for review must use the new form, even a revision of an older request. Previously approved requests keep their original tasks and remain readable for handoff, review and merge. The next consecutive revision replaces the preceding request in full, without a replacement note. Only after approval and merge, close unfinished tasks from the previous revision as superseded, leave completed ones closed and link them all from the new Issue.

## Non-goals

Do not rewrite approved requests, reopen completed work or change who can approve or merge. This changes how agents handle requests, not when they start work.

## Acceptance criteria

- AC-01: New requests and revisions use only Product ask, Tests and Acceptance criteria, in that order. Require one short ask, at least one example and 1 to 99 criteria as plain bullets. Accept the next revision without a replacement note. The old form still works for past approvals, not new submissions.
- AC-02: The validator and approver accept a clear, testable request like the example without asking for engineering details. Reject a vague goal, conflicting outcomes or a test that does not show the requested result. The Planner's instructions make it responsible for choosing the technical steps and checks, not the writer.
- AC-03: Each new approved revision creates one Issue for all its criteria. The factory names the task T01 and numbers criteria AC-01, AC-02 and so on in order. The Issue and review both include the approved ask, tests and criteria. Retrying creates no duplicate. Editing the Issue does not change the requirements. Review still needs evidence for every criterion.
- AC-04: The guide shows the request from SPEC-012 in plain English so a new writer can follow the example without knowing how the factory works.

## Verification

Before release, try the example above with a simulated approval and Issue. Check that the Issue and review include the test and both criteria. Retry after editing the Issue. Expect one Issue and the original requirements. Leave out evidence for the second criterion and expect review to stop. Check an old request with two tasks still works. Replace it with a new request and expect one new Issue linking both previous tasks. Check the guide and agent instructions.

Remove Tests, swap two headings or give 100 criteria: each stops before agent review. With 99 criteria the last one is AC-99. For agent checks after release, use the example as written, then change just the ask to "Make it better". The first should pass and the second should be rejected as unclear. Neither check needs to create real work.

## Tasks

- T01: AC-01, AC-02, AC-03, AC-04
