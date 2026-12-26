# SPEC-057-r1

## Product ask

If a factory run stops while it opens its PR, let me finish that PR by re-running the failed jobs. A re-run must never open a second PR or overwrite work that does not match.

## Tests

- A run saves its branch and request tag, but opening the PR fails. I re-run its failed jobs. The run saves nothing again, opens one PR with the approved files, starts its tests and review, and marks the Issue as in review.
- A run opens the PR, but starting the tests fails. I re-run its failed jobs. The run keeps that PR, starts its tests and review, and there is still only one PR.
- A run saves its branch and tag and stops. Someone then adds a commit to the branch. I re-run the failed jobs. The run stops, says in its log that the branch does not match, and leaves the branch, the tag and all PRs as they were.
- A run stops before it saves anything. Someone then opens a PR from another branch that closes the same Issue. I re-run the failed jobs. The run stops, says in its log that the PR does not match, and creates no branch, tag or PR.
- A run stops before it saves anything. I re-run its failed jobs. The run saves the branch and tag and opens the PR, as a first run does.

## Acceptance criteria

- When I re-run the failed jobs of a run that stopped while opening its PR, the run continues from what is already on GitHub. It ends with one open PR for the Issue, or it stops as described below.
- Before saving anything, compare the Issue's branch and request tag on GitHub with this run's work. Go on only if neither exists, or if both point to one commit that has exactly the approved files, the same starting version of the project and the same record of the Issue as this run. In every other case, stop.
- Also before saving anything, look for open PRs from any branch that target the main branch and close this Issue, and for open or closed PRs from the Issue's branch. Go on only if there are none, or if there is exactly one and it is open, comes from the Issue's branch, targets the main branch and closes this Issue. In every other case, such as a closed PR or a PR from another branch, stop.
- Only after both checks pass, save the branch and tag together if they do not exist, and open the PR if there is none. Otherwise use the ones that are there.
- When the run stops for one of these reasons, it changes no branch, tag or PR. The run log says which of the three does not match, in fixed wording without Issue text. A re-run never deletes, moves or overwrites a branch or tag.
- Once the PR is open, start its tests and review and mark the Issue as in review instead of in progress or blocked. The checks of the approved files for secrets and unsafe code run again on every re-run, before anything is saved.
- Use only GitHub's records and the approved files kept with the run. The README explains how to re-run the failed jobs, that the approved files are kept for one day, and what to do when a re-run stops or that day has passed.
