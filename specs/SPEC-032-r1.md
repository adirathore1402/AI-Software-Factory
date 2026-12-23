# SPEC-032-r1

## Product ask

Show who did the work, what passed and what needs attention on each tracked factory Issue and its implementation PR, without making readers piece together workflow logs.

## Tests

- After task creation show the approved spec and a waiting-for-PR update on the Issue. When the owner opens a linked PR declaring chat assistance, show the PR number, owner as opener and chat assistance as reported authorship on both pages. With no declaration, show unknown authorship even if the factory reviewed it.
- For a factory-generated product PR tied to its original Issue, show automation as opener and the factory Developer as writer of the original proposal. Do not credit later unverified edits to that agent.
- Given passing tests and a rejected review, show the test result, the Approval bot decision, links to the checks and the need for corrections. On a new revision with no results show pending, not the previous approval. Report failed tests as failed even if approved.
- For a merged PR show who merged it by role. Show a successful release only for the merged revision. A failed release needs attention and a successful release for a different commit cannot count.
- Refresh the same work twice. Expect one current activity comment per page without deleting review feedback or other comments. A forged closing reference to another Issue must not post there. Never copy submitted text, personal names, private requirements or logs into the activity report.
- Open a task PR, finish the test and review runs and merge it without requesting updates. Expect the Issue and PR comments to advance automatically from pending checks to the actual results and merged state, with links to the PR and check evidence. Expect the release run link and outcome after it finishes.
- Manually refresh a completed PR. Expect the same results as the automatic report. With a private marker in the PR description and a comment claiming approval but no real approval check, expect no marker, a pending review and no merge authorization.

## Acceptance criteria

- Update the linked Issue and PR with separate opener and implementation roles, distinguishing verified factory generation, declared authorship and unknown work.
- Show current test, review, merge and release evidence with links and a clear next step. Keep pending, failed and successful outcomes distinct across revisions.
- Refresh automatically as work progresses. Support manual refresh, preserve other comments, publish only safe summaries on verified links and never use activity reports to grant approval.
