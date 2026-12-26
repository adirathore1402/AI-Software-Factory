# SPEC-051-r1

## Product ask

On each Issue the repository owner opens for the factory, show whether work is waiting to start, working, stopped or has opened a PR, and what the owner should do next.

## Tests

- The owner opens an Issue without the `ready` label. Expect waiting and a request to add `ready`. After the owner adds it, expect working and a link to the run.
- The first try fails its tests. The second passes its tests and the Reviewer agent approves it. After the PR opens, expect PR opened, the PR link and these finished steps in order: plan made, first try failed its tests, tests passed, Reviewer agent approved.
- Every try fails its tests. Expect stopped, with the reason that all tries were used and the last one failed its tests, and a suggestion to make the Issue smaller or more exact.
- The run stops and its record contains an unrecognized step. Expect stopped, no list of steps, an unknown reason and a request to check the run.
- Put a private marker in the Issue, an agent reply and the test output. Expect it in no progress comment.

## Acceptance criteria

- Show the state in a progress comment on the Issue. Show waiting when the owner opens the Issue without `ready`, and ask for that label. Show working when the owner adds `ready` or opens the Issue with it, link to the run and say that nothing is needed. Show PR opened when the run opens a PR, link to it and ask the owner to follow the PR from then on. Show stopped when the run ends without opening a PR, link to the run and give a reason and a next step.
- For PR opened and stopped, list the finished steps in the order they happened: plan made, each failed try with its cause, tests passed and Reviewer agent approved. If the record of steps is missing, malformed or contains an unrecognized step, say that the steps are unavailable instead.
- Give one of these reasons for a stop, with a next step that fits it: safety check, Azure safety filter, no usable plan, no code change, all tries used with the cause of the last failure, refused by the Reviewer agent, no clear agent decision, model not deployed, Azure error, or PR not published. If the steps are unavailable or none of these was recorded, give the reason as unknown and ask the owner to check the run.
- After each successful update the Issue has exactly one progress comment, and it shows the new state. When work stops, that update also makes GitHub notify the owner. Other comments and the Issue title and body stay the same. If GitHub refuses an update, the comment may be missing or out of date, but the build and the PR still continue.
- Do not start work or show a state on an Issue opened by anyone else. If the owner adds `ready` to one, comment that the factory builds only Issues opened by the owner.
- Use only fixed wording, counts and links to the run and PR in these comments. Never include Issue text, agent replies, test output or Azure error text. Explain the states in the README, with the Issue events that a connected project must pass to the factory.
