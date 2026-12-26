# SPEC-059-r1

## Product ask

When a factory run prints the link to the PR it opened, start the review of that PR and show the link on the Issue. If it prints no link, stop and tell me.

## Tests

- A run opens PR 12 and prints its link last. The tests and the review start for PR 12, and the progress comment on the Issue says that the PR is opened and links to PR 12.
- A run opens PR 12 and prints the names of the saved files after the link. The tests and the review still start for PR 12, and the comment still links to PR 12.
- A run prints the names of the saved files but no link to a PR. No tests and no review start. The Issue gets the blocked label. The comment says stopped and asks me to check the end of the run log, and the run ends as failed.
- In each of these three runs, the run log shows every line that the step printed, including the names of the saved files and the link if there is one.

## Acceptance criteria

- The step that opens the PR prints one link to it. Take the PR number from that link, wherever it is in the output. Never use any other printed text as the number.
- If there is a link, start the tests on the PR's branch, start the review with that number, and say in the progress comment on the Issue that the PR is opened, with the link to it.
- If there is no link, start neither the tests nor the review. Then add the blocked label to the Issue, say in the progress comment that the run stopped and ask the owner to check the end of the run log. The run does nothing else after that and ends as failed.
- Show everything that the step prints in the run log, with or without a link.
