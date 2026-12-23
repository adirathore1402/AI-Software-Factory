# SPEC-032-r1

## Product ask

Show who did the work, what passed and what needs attention on each tracked factory Issue and its implementation PR, without making readers piece together workflow logs.

## Tests

- After task creation show the approved spec and a waiting-for-PR update on the Issue. When the owner opens a linked PR declaring chat assistance, show the PR number, owner as opener and chat assistance as reported authorship on both pages. With no declaration, show unknown authorship even if the factory reviewed it.
- For a factory-generated product PR tied to its original Issue, show automation as opener and the factory Developer as writer of the original proposal. Do not credit later unverified edits to that agent.
- Given passing tests and a rejected review, show the test result, the Approval bot decision, links to the checks and the need for corrections. On a new revision with no results show pending, not the previous approval. If tests fail despite approval, both pages must report the failure and ask for corrections.
- Use synthetic labels SampleAuthor, HiddenGoal and PrivateTrace for the author, private requirement and log output. Expect none of these on either activity report, but keep role labels and links to checks.
- For a merged PR show who merged it by role. Show a successful release only for the merged revision. A failed release needs attention and a successful release for a different commit cannot count.
- Refresh the same work twice. Expect one current activity comment per page without deleting review feedback or other comments. A forged closing reference to another Issue must not post there. Never copy submitted text, personal names, private requirements or logs into the activity report.
- Open a task PR and check both comments automatically show pending checks. Finish tests first: while open both show passed tests and pending review. Finish review: before merge both show passed tests and approval with evidence links. Merge: both show merged and link the PR. Complete the release: both show the run link and outcome.
- Remove the completed PR report and leave the Issue report stale. Manually refresh and expect the same current results and evidence links as automatic reporting, leaving other comments alone. With a private marker in the PR description and a comment claiming approval but no real approval check, expect no marker, a pending review and no merge authorization.
- When the owner merges an automation-opened PR, show owner as merger and automation as opener on both pages without names.
- For Issue 20 and PR 21, check both numbers on both pages. On revision A with green tests and approval show both successes. On revision B before either check runs show both pending and wait for checks. After automation merges B, show automation as merger and link the release for its merge commit.
- For a product PR whose closing line names Issue 30 but whose original task record is for Issue 20, do not publish to Issue 30. For a task PR without a matching task record do not publish to either page.

## Acceptance criteria

- Show the approved spec and waiting state on a new task Issue. Once linked, show the Issue and PR numbers and opener role on both pages. Identify declared chat assistance as reported, unknown work as unknown, and verified factory generation as the original Developer proposal only.
- Show test and Approval bot results for the current revision, the merge actor role and release outcome for the merge commit. Link to the evidence. Ask for corrections on rejection or failed tests, wait for missing checks and flag failed releases.
- Automatically update a single activity comment on each page at task creation, PR opening, check completion, merge and release completion. Manual refresh must give the same result without changing other comments.
- Verify the task or original product Issue link independently of closing text. Omit names, private inputs and logs. Never use comments as approval evidence.
