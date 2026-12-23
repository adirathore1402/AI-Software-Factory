# SPEC-015-r1

## Product ask

Let a factory owner describe a change in plain English and leave the technical plan to the agents.

## Scope

After this change merges, use this form for every new factory spec PR, including revisions. Here is a complete example for `specs/SPEC-016-r1.md` (shown indented only for display):

    # SPEC-016-r1

    ## Product ask
    Show me the version a test started on so I can repeat it.

    ## Tests
    - Run a test on version A. Its result should say A.
    - Publish version B and reopen that result. It should still say A.

    ## Acceptance criteria
    - Each result shows the version that was tested.
    - Publishing a new version never changes an earlier result.

Use the title and three headings exactly as shown, without indentation, substituting the actual spec number and revision. Ignore blank lines. Each test and criterion is a single line starting with `- ` followed by nonblank text. Trim surrounding whitespace from the text. Number criteria by their position, never by interpreting their wording. Tests are examples to read, not commands to execute.

Use the rules on main at bb97915b8d4f39f777d8edfa5538ffae670ae7d1 for everything outside this form change. A new form always represents one task for all its criteria. The example means one Issue for SPEC-016-r1 / T01. Its first criterion is AC-01 and its second is AC-02. Tests appear together in their own list. They need no separate evidence numbers. An Issue edit never changes what the Approver sees as approved requirements.

The next consecutive revision replaces the preceding one in full. For example, when SPEC-016-r2 merges, link its new Issue to the prior one, close the prior one if open and block further implementation of r1. The existing six-section form remains valid for previously merged records, including replay of multi-task requests. Reject that form in new PRs.

## Non-goals

Keep existing approvals, privacy checks, length limits, revision history and merge rules. Do not start implementation automatically.

## Acceptance criteria

- AC-01: New submissions use only Product ask, Tests and Acceptance criteria in that order. Require a one-line ask, at least one test and 1 to 99 criteria. Use one nonempty dash bullet per test or criterion. A new revision needs no replacement note. Previously approved requests keep their original tasks.
- AC-02: For spec review, update the Spec Validator and Approver instructions to accept a clear, consistent outcome demonstrated by the examples without requiring a technical plan. Reject vague, contradictory or untested outcomes. Instruct the Planner to choose implementation steps and checks when called. No change to when agents run.
- AC-03: Each merged request creates one Issue with the original ask, tests and criteria. The factory assigns T01 and numbers criteria in order from AC-01. Replays reuse the Issue. Review uses the approved wording, not later edits, and requires evidence for every criterion.
- AC-04: The README shows SPEC-012 in the new form: a connected project checks work against the original request, blocks a changed request and never accepts rejected work just because the description changed.

## Verification

- Try the example and its next revision. Accept both. Reject the old form for new submissions, a missing or extra section, wrong order, two-line ask, empty bullet or 100 criteria. Accept 99. Replay a previously approved two-task request and confirm both tasks remain. After its replacement merges, check both links, closure of open tasks and that only the new revision can be used for work.
- Check the agent instructions. After release, try the example without a design. Expect approval and a plan that checks the result after B arrives. Change the ask to "Make it better", contradict the expected version or give only an unrelated test. Each should fail validation.
- Simulate merging the example. Compare the Issue and review with the original text, including both tests and both numbered criteria. Edit the Issue and replay. Expect the same Issue number and unchanged review requirements. Omit evidence for the second criterion and expect review to stop.
- Try the guide's example. It should fit the form and show all three outcomes in AC-04 without engineering instructions.

## Tasks

- T01: AC-01, AC-02, AC-03, AC-04
