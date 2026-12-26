# SPEC-057-r1

## Product ask

If a factory run stops while it opens its PR, let me finish that PR by re-running the failed jobs. A re-run must never open a second PR or overwrite work that does not match.

## Tests

- A run saves its branch and request tag, but opening the PR fails. I re-run its failed jobs. The run saves nothing again, opens one PR with the approved files, starts its tests and review, and marks the Issue as in review.
- A run opens the PR, but starting the tests fails. I re-run its failed jobs. The run keeps that PR, starts its tests and review, and there is still only one PR.
- A run saves its branch and tag and stops. Someone then adds a commit to the branch. I re-run the failed jobs. The run stops, says in its log that the branch does not match, and leaves the branch, the tag and all PRs as they were.
- A run stops before it saves anything. I re-run its failed jobs. The run saves the branch and tag and opens the PR, as a first run does.

## Acceptance criteria

- When I re-run the failed jobs of a run that stopped while opening its PR, the run continues from what is already on GitHub. It ends with one open PR for the Issue, or it stops as described below.
- Before saving, compare the Issue's branch and request tag on GitHub with this run's work. If neither exists, save both together as today. If both point to one commit that has exactly the approved files, the same starting version of the project and the same record of the Issue as this run, do not save them again. In every other case, stop.
- After that, look for PRs from that branch. If there is none, open one. If there is exactly one, and it is open, targets the main branch and closes this Issue, use it. In every other case, such as a closed PR or a second PR, stop.
- When the run stops for one of these reasons, it changes no branch, tag or PR. The run log says which of the three does not match, in fixed wording without Issue text. A re-run never deletes, moves or overwrites a branch or tag.
- Once the PR is open, start its tests and review and mark the Issue as in review instead of in progress or blocked. The checks of the approved files for secrets and unsafe code run again on every re-run, before anything is saved.
- Use only GitHub's records and the approved files kept with the run. The README explains how to re-run the failed jobs, that the approved files are kept for one day, and what to do when a re-run stops or that day has passed.
