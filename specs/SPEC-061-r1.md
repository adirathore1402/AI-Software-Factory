# SPEC-061-r1

## Product ask

When a PR that the factory built for an Issue needs a release, mark the Issue as done only after the release works. Show the release and its result in the progress comment on the Issue.

## Tests

- The factory's PR for Issue 7 is merged and its release starts. The progress comment says that the PR is merged and the release is running, with a link to the release. Issue 7 is open and has no done label.
- That release ends as successful. The comment says that the change is released and links to that release. Issue 7 gets the done label and is closed.
- That release ends as failed. The comment says that the release failed, links to it and asks me to run it again. Issue 7 is open with the blocked label.
- A needed release cannot be started, or has no result after 40 minutes. The comment says which of the two happened. Issue 7 is open with the blocked label.
- The factory's PR for Issue 8 needs no release. The comment says that the PR is merged. Issue 8 gets the done label and is closed right after the merge.

## Acceptance criteria

- After the merge of a PR that the factory built for an Issue, find out which releases the changed files need. If it needs one or more, keep the Issue open while they run, or open it again if GitHub closed it. Say in the progress comment that the PR is merged and that its release is running, with a link to each release that started.
- When every needed release ended as successful, say in the progress comment that the change is released, with a link to each of these releases, add the done label and close the Issue. If no release is needed, do this right after the merge, but say that the PR is merged instead of released.
- If a needed release cannot be started, ends without success or has no result 40 minutes after the merge, keep the Issue open and replace its in-review label with blocked. Say in the progress comment which of the three happened, link to the release if it started, and ask the owner to run the release again and to close the Issue when it works.
- These updates never stop or repeat a release. PRs that the factory did not build for an Issue are merged and close their Issues as before this change.
