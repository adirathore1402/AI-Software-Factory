# SPEC-051-r1

## Product ask

From the moment I open a product Issue until its PR is opened, I want one comment on that Issue to show each factory step, and a clear reason and next step whenever nothing is moving.

## Tests

- I open an Issue and forget the `ready` label. A comment tells me work has not started and that adding `ready` starts it.
- I add `ready`. The same comment says the agents are working and links to the run.
- The first try fails its tests and the second passes. When the agents finish, the comment shows both tries, the passing tests and the PR link.
- Every try fails its tests. The comment says the tests still failed after all tries and what I can do next.

## Acceptance criteria

- When the repository owner opens an Issue without `ready`, the factory comments that work has not started and that adding `ready` starts it.
- When the owner adds `ready` to an Issue written by someone else, the factory comments that it only builds Issues written by the owner. No agent runs.
- Opening or labeling an Issue as anyone other than the owner never causes a progress comment.
- When work starts, the comment says the agents are working and links to the run. Steps completed by the agents appear together once their work ends, because the job running the agents cannot write to the repository.
- After the agents finish, the comment lists, in order, that a plan was made, each coding try with the cause of any retry, the test result, the internal review result and the opened PR as a link.
- An Issue has one current progress comment. Normal progress edits it in place. When work stops, the comment is posted again as the newest comment and the earlier copy is removed, so that GitHub notifies the owner.
- When work stops before a PR is opened, the comment names one of these reasons and a next step: blocked by the safety check, no usable plan, no code change made, all tries used with the last cause, refused by the internal reviewer, no clear decision from an agent, stopped by the Azure safety filter, a model that is not deployed, an Azure error, the PR could not be published, or an unknown reason with the run link.
- The comment contains only fixed wording, counts and links to the run and PR. It never contains Issue text, agent replies, test output, people's names or Azure details. An unrecognized or malformed progress record is shown as an unknown reason.
- The factory never edits the title or body of the Issue to show progress.
- If a progress comment cannot be written, the build and the PR continue as they would have without it.
- The README explains the progress comment, its limits and the Issue events a connected project must pass to the factory.
