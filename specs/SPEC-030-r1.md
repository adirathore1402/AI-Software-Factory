# SPEC-030-r1

## Product ask

Let an authorized local operator ask any of the six deployed factory agents for its own latest Foundry version using read-only Azure MCP.

## Tests

- With the configured factory project and existing authorized sign-in, select Developer and ask for its latest version. If Azure returns Developer version 8, expect only Developer, version 8 and a live Azure MCP source label. Repeat for each role using its own returned version.
- Include a private marker in the question and in the returned definition. Expect neither marker in the answer or logs. The Azure lookup receives the fixed project and selected role, not question text. The agent receives only the role and version from that lookup.
- Select Developer but ask for Planner or deployment health. Expect insufficient evidence, not a Planner lookup or a health claim. Reject attempts to select a different project, mix GitHub records or call another provider.
- Deny access, return a different role or omit the version. Expect an explicit unavailable result, no private error details, no version and no substitute lookup.
- Ask a normal GitHub question and a Learn question separately. Expect their existing sources with no Azure metadata lookup. A normal coding request must not execute an Azure tool.

## Acceptance criteria

- Each deployed role can request its own latest version through Azure MCP in a local question using existing access. Publish only verified role and version evidence with its source, never raw metadata or question text.
- Limit reads to the configured project and selected role. Distinguish insufficient evidence from unavailable or mismatched data. Do not grant permissions or fall back to another source.
- Keep Azure questions separate from GitHub and Learn and keep ordinary agent work free of tool execution.
