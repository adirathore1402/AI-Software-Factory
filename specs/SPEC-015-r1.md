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

Keep the usual title (for example, `# SPEC-016-r1`) and matching file name. Keep the existing privacy checks. Count the whole document including title, headings and line breaks toward 30,000 characters. The ask must fit on one nonblank line of up to 400 characters after trimming. Use the three headings shown above exactly as written, starting at the left margin. Write each example or criterion on its own line starting with `- ` followed by nonblank text. Ignore blank lines between entries. Allow one or more tests and 1 to 99 criteria. Reject empty entries, extra sections and text outside the three sections apart from the title.

The factory numbers criteria by position, not by reading labels in the text. Writers should leave the numbers out. Reject a criterion starting with a reserved label like `AC-01:` (AC, dash, two digits and colon). Keep the wording of each entry after trimming surrounding whitespace. Tests are examples to read, not commands to run.

This transition request uses the old form. After the change merges, every spec submitted for review must use the new form, even a revision of an older request. Previously approved requests keep their original tasks and remain readable for handoff, review and merge. The next consecutive revision replaces the preceding request in full, without a replacement note. Only after approval and merge, close unfinished tasks from the previous revision as superseded, leave completed ones closed and link them all from the new Issue.

## Non-goals

Do not rewrite approved requests, reopen completed work or change who can approve or merge. This changes how agents handle requests, not when they start work.

## Acceptance criteria

- AC-01: New requests and revisions use only Product ask, Tests and Acceptance criteria, in that order. Require one short ask, at least one example and 1 to 99 criteria as plain bullets. Accept the next revision without a replacement note. The old form still works for past approvals, not new submissions.
- AC-02: The validator and approver accept a clear, testable request like the example without asking for engineering details. Reject a vague goal, conflicting outcomes or a test that does not show the requested result. The Planner's instructions make it responsible for choosing the technical steps and checks, not the writer.
- AC-03: Each new approved revision creates one Issue for all its criteria. The factory names the task T01 and numbers criteria AC-01, AC-02 and so on in order. The Issue and review both include the approved ask, tests and criteria. Retrying creates no duplicate. Editing the Issue does not change the requirements. Review still needs evidence for every criterion.
- AC-04: The guide shows the request from SPEC-012 in plain English so a new writer can follow the example without knowing how the factory works.

## Verification

Before release:

- AC-01: Try the example as a first request and as its next revision. Both should pass the form check. Blank lines between bullets are fine. With 99 criteria the last one is AC-99. Check the ask and document at their length limits, then one character over. Only the first should pass.
- AC-01: Try a mismatched title, skipped revision, private email, missing or repeated section, wrong order, empty ask, two-line ask, empty or missing bullet, a criterion starting with `AC-01:`, 100 criteria, extra text before the ask or the old form. Each should stop before agent review.
- AC-02: Read the updated agent instructions. The validator and approver should judge outcomes and examples, not require a design. The Planner should choose the steps and how to check them without changing the ask.
- AC-03: Simulate approval and merge. Check the one T01 Issue contains the exact ask, example and both numbered criteria in order. Edit its text and retry. Expect the same Issue number, no second Issue and review against the original ask, example and both criteria. Omit evidence for the second criterion and expect review to stop.
- AC-03: Replay an old two-task request with one open and one completed task. Check it keeps both task numbers and the open task still qualifies for review and merge while a replacement is pending. After the replacement merges, expect only the open one to close, one new Issue linking both and no further work against the old version.
- AC-04: Read the guide's example. It should explain checking work against the original request and keeping rejected work blocked. Check that it fits the new form without technical instructions.

After release, try the example with the validator and approver. Expect acceptance without a design. Ask the Planner for a plan and expect steps to capture the tested version and check what happens when a newer version arrives. Try three separate changes: replace the ask with "Make it better", add a rule saying the result must show B instead of A, or replace the test with "Open the page. It should load." Expect validation to stop each time. These checks do not create real work.

## Tasks

- T01: AC-01, AC-02, AC-03, AC-04
