# SPEC-061-r1

## Product ask

When the factory merges a PR that it built for an Issue and that PR needs a release, mark the Issue as done only after the release works. Show the release and its result in the progress comment on the Issue.

## Tests

- The factory's PR for Issue 7 is merged and its release starts. The progress comment says that the PR is merged and the release is running, with a link to the release. Issue 7 is open and has no done label.
- That release ends as successful. The comment says that the change is released and links to the release. Issue 7 gets the done label and is closed.
- That release ends as failed. The comment says that the release failed, links to it and asks the owner to run it again and then close the Issue. Issue 7 is open and has the blocked label.
- A needed release cannot be started, or has no result 40 minutes after the merge. The comment says which of the two happened and asks the owner to run the release again and then close the Issue. Issue 7 is open and has the blocked label.
- The factory's PR for Issue 8 needs no release. The comment says that the PR is merged. Issue 8 gets the done label and is closed.

## Acceptance criteria

- The project's factory.toml file already lists which releases the changed files need. If a merged PR needs one or more of them, the Issue stays open and has no done label while they run. If GitHub closed it, open it again. The progress comment says that the PR is merged and that its release is running, and links to each release that started.
- When all needed releases end as successful within 40 minutes after the merge, the progress comment says that the change is released and links to each of them. The Issue then gets the done label and is closed. If the PR needs no release, the comment says that the PR is merged, and the Issue gets the done label and is closed right after the merge.
- If at least one needed release could not be started, did not end as successful, or has no result 40 minutes after the merge, the Issue stays open and its in-review label is replaced by the blocked label. The progress comment says for each such release which of the three happened and links to it if it started. It asks the owner to run these releases again and to close the Issue by hand when all of them work. After that, the factory does not follow the releases or change the Issue any more.
- These updates do not stop a release or start it a second time. A PR that the factory did not build for an Issue is merged, released and closes its Issue in the same way as before this change.
