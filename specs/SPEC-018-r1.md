# SPEC-018-r1

## Product ask

Let the factory verify a read-only GitHub MCP connection to its own repository at a specific commit before any agent uses it.

## Tests

- Run the connection check on main. List the repository root through GitHub MCP, read the README it lists and confirm its contents match that commit. Show the tool, paths and commit, not file contents or credentials.
- Try a write, another repository or a different revision. None should reach GitHub.
- Make MCP unavailable or give the check a mismatched file. The check fails rather than substituting a local or direct API read.

## Acceptance criteria

- A successful check proves real GitHub MCP directory and file reads against the same factory commit, without exposing file contents or credentials in logs.
- Only repository content reads for the selected factory commit are allowed. The check grants no write access and does not change existing agent behavior.
- Missing access, unavailable tools and mismatched content produce a clear failure without a fallback.
