# SPEC-020-r1

## Product ask

Give every factory agent the same read-only GitHub MCP access for investigating code, Issues, pull requests and checks. Replace the Developer-only entry point.

## Tests

- Ask the Planner, Developer, Security Guard, Reviewer, Spec Validator and Approver how the factory turns a specification into an Issue. Each agent should choose its own reads and cite code at the inspected commit.
- Ask about a specific Issue, a pull request and its checks. Expect live GitHub MCP evidence linked to the requested records, clearly distinguished from code at a fixed revision.
- Try a different repository, a write, an unrequested record or an unknown agent. Expect no such operation. Disconnect MCP and expect an explicit failure without a fallback.
- Run ordinary planning, coding, safety checks and independent review. Asking an agent a question must not change its normal job or count as approval.

## Acceptance criteria

- One shared entry point serves all six deployed agents. All agent-requested GitHub reads go through the same bounded MCP connection without giving the agents credentials, shell access or write permissions.
- Answers cite only code actually read at the run commit or explicitly requested Issue, pull request and check data actually read from this repository. Report missing evidence or access instead of guessing.
- Retire the redundant Developer-only path. Preserve the existing trusted workflows for verified inputs, approval, publishing and merging. No question can authorize a change.
