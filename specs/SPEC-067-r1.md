# SPEC-067-r1

## Product ask

Let me add `ready` again on my product Issue to restart review of its stopped factory PR. Show me on the Issue whether review restarted or what still needs fixing.

## Tests

- A PR passed its tests but a conversation stopped the merge. I resolve it and add `ready` again. The same PR gets one new review. No code is generated.
- I restore the original request after a pause and add `ready`. Review restarts. Adding `ready` again while it runs does not start another review.
- The Approver rejected the commit. Adding `ready` leaves the PR open and tells me on the Issue to push a correction.

## Acceptance criteria

- Only the repository owner adding `ready` to their own Issue can restart work. When the progress comment shows a stopped or paused factory PR, check the current PR and Issue again. If eligible, request one normal approval run for that PR, remove `ready` and show `in-review`. This includes a restored request or a resolved conversation. All review and merge checks still apply.
- The Issue must be open and match the original request. Require one matching open, non-draft factory PR in this repository targeting the default branch, its original request record and a current commit belonging to that request. The current commit must have passing tests, no previous rejection, no outstanding change request and no unresolved conversation.
- If a check fails or the factory cannot verify the work, do not restart review. Remove `ready` and explain the reason and next step. For a rejection ask for a correction commit. For a changed request ask me to restore it. Never close or replace a PR for me.
- If generation or review is already in progress, another `ready` starts nothing and leaves the current progress in place. Do not repeat work that has merged. This restart never generates code, opens a PR, changes a branch or changes a request record. Keep the normal start for an Issue without prior work and keep re-running failed publication jobs separate.
- Use the one Issue progress comment. For a restart show that review was requested, link the PR and keep the earlier agent results. If the request to start review cannot be confirmed, say so and tell me to check before retrying. Show how review and merge end as usual. Use only fixed wording, numbers and links. Never overwrite newer progress.
