# SPEC-055-r1

## Product ask

When a factory run has opened a PR, show me on the Issue when that PR is approved, merged or stopped, why it stopped and what I should do next.

## Tests

- The Approver agent approves the PR. The comment says approved and that the merge attempt has started. The tests pass, the attempt merges the PR and the comment now says merged instead.
- The Approver agent asks for changes because the tests are too weak. The comment says stopped, gives that reason and asks me to push a correction to the PR.
- The Approver agent approves the PR and the comment says approved. The merge attempt then ends without a merge because a comment on the PR is unresolved. The progress comment now says stopped instead, gives that reason, asks me to fix it and start the approval workflow again, and links to that workflow.

## Acceptance criteria

- The run that opens a PR already puts a link to it in the progress comment on its Issue. Update that comment when a review of the PR ends and when a merge attempt ends. Each approval starts one merge attempt, which waits for the tests. After an approval, say approved, that the merge attempt has started and that the owner has nothing to do while it runs. After a merge, say merged and that nothing is left to do. Link to the PR in both cases. Each update replaces the state that the comment showed before.
- After a review without an approval, or a merge attempt without a merge, say stopped, link to the PR and give one reason. If the Approver agent asked for changes, say which it reported: the tests are too weak, the code does not do what the Issue asks, or, for anything else, a person needs to check it. Then ask the owner to push a correction to the PR. If something else ended it, give the first of these that is true: a person requested changes, a comment on the PR is unresolved, the review broke off without a verdict, the tests failed, the tests gave no result within the 15 minutes that the attempt waits, or the merge had another problem. Then ask the owner to fix it and start the approval workflow again, and link to that workflow.
- Keep the list of what the agents finished in the run. Below it, list the approval of the newest reviewed commit and the merge, each only if it happened. If the comment no longer links to this PR because a newer run changed it, leave it as it is. PRs that no factory run opened change no Issue. If an update fails, the review and the merge continue, and the comment is out of date until the next successful update.
- Use only fixed wording, numbers and links. Never show Issue text, agent replies, test output or error text. The review comment on the PR still shows only the verdict. Explain each state, reason and next step in the README.
