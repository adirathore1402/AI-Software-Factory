# SPEC-051-r1

## Product ask

Show me on each Issue I open whether the factory is waiting to start, working, stopped or has opened a PR, with the relevant link and what I should do next.

## Tests

- I open an Issue without the `ready` label. The progress comment says waiting and asks me to add `ready`. I add it, and the comment says working and links to the run.
- That run ends without opening a PR. The comment says stopped, links to the run and asks me to check it.
- Another run opens a PR. The comment says PR opened, links to the PR and asks me to follow it there.

## Acceptance criteria

- When the owner opens an Issue without `ready`, show waiting and ask for that label. When the Issue has `ready`, whether from the beginning or added later by the owner, show working, link to the run and say that nothing is needed. When the run opens a PR, show PR opened, link to the PR and ask the owner to follow it there. When the run ends without opening a PR, show stopped, link to the run and ask the owner to check it. Each state stays until the next of these events.
- Show the current state in one progress comment on the Issue. Each successful update replaces the previous one, so states never pile up. Leave the Issue title and body and all other comments unchanged. If an update fails, the comment may stay out of date until the next successful one, and the build and the PR continue.
- Show these states only on Issues opened by the repository owner. An Issue opened by anyone else gets no progress comment and starts no work.
- Use only fixed wording and the links to the run and the PR. Never include Issue text, agent replies, test output or error text. Explain the four states in the README, with the Issue events a connected project must pass to the factory.
