# SPEC-018-r1

## Product ask

Retire the factory’s Python orchestration scripts, use GitHub MCP for deployed agents’ repository access, and use trusted workflows to coordinate issue handling through linked pull requests.

## Tests

- Ask only "How does the factory create GitHub Issues from approved specifications?" The Developer finds the code independently, explains the steps and links to the exact lines it read. The run shows GitHub MCP reads and no writes.
- If evidence is missing, the Developer says what it could not verify. If MCP is unavailable, it reports that and stops without guessing or switching to another source.
- A spec is approved after independent validation, successful checks and merge into main. An Issue is ready when the ready label is applied.
- Apply the ready label to an Issue. Expect trusted workflows to coordinate the following without running Python orchestration scripts: Plan, develop, test, review, and open a linked pull request.
- Fail a test or reject a change. The existing retry limits and approval rules still apply. The failed or rejected change cannot merge.
- Remove the old orchestration scripts and repeat both the question and the ready Issue successfully.
- Owner decision: When a specification is approved, should the factory automatically create a GitHub Issue, or should this plan only cover handling Issues that already exist? Answer: Create an Issue for each approved specification.
- Owner decision: What makes a workflow trusted for coordinating Issue handling? Answer: Only approved workflows on main.
- Owner decision: What should count as independent validation and successful checks before a specification is approved? Answer: Spec Validator and Approval bot approval, with all required checks passing.
- Owner decision: When should the old orchestration scripts be removed? Answer: Remove them only after the trusted workflows successfully handle both the question and a ready Issue.
- Owner decision: When asked “How does the factory create GitHub Issues from approved specifications?”, should the Developer explain the new trusted-workflow process or document the existing process before migration? Answer: Explain the process implemented at the revision inspected.
- Owner decision: Should GitHub MCP remain read-only for deployed agents, with approved workflows on main performing Issue and pull request creation? Answer: Agents read through MCP; only approved workflows on main write.
- Ask “How does the factory create GitHub Issues from approved specifications?” Verify the Developer explains the process implemented at the inspected revision, finds the code independently, links to the exact lines read, and the run shows GitHub MCP reads with no writes.
- With missing evidence, verify the Developer says what could not be verified. With GitHub MCP unavailable, verify the Developer reports that and stops without guessing or using another source.
- Approve a specification only after Spec Validator and Approval bot approval and all required checks pass; verify an Issue is created for it.
- Apply the ready label to an Issue; verify approved workflows on main coordinate planning, development, testing, review, and opening a linked pull request without Python orchestration scripts. Fail a test or reject a change; verify existing retry limits and approval rules apply and the change cannot merge.
- After the trusted workflows successfully handle both the question and a ready Issue, remove the old orchestration scripts and repeat both successfully.
- Ask “How does the factory create GitHub Issues from approved specifications?” Verify the Developer explains the process implemented at the inspected revision, independently finds the code, links to the exact lines read, and the run shows GitHub MCP reads with no writes.
- When evidence is missing, verify the Developer says what could not be verified. When GitHub MCP is unavailable, verify the Developer reports that and stops without guessing or switching sources.
- Approve a specification only after Spec Validator and Approval bot approval and all required checks pass. Verify a GitHub Issue is created for it.
- Apply the ready label to an Issue. Verify approved workflows on main coordinate planning, development, testing, review, and opening a linked pull request without Python orchestration scripts.
- Fail a test or reject a change. Verify existing retry limits and approval rules apply and the failed or rejected change cannot merge.
- After trusted workflows successfully handle both the question and a ready Issue, remove the old orchestration scripts and repeat both successfully.

## Acceptance criteria

- Create a GitHub Issue for each specification approved after Spec Validator and Approval bot approval and all required checks passing.
- For deployed agents, use GitHub MCP for repository reads and do not use it to write. Only approved workflows on main may write.
- When answering the specified question, explain the process implemented at the revision inspected, independently find the code, and link to the exact lines read. Report missing evidence; if MCP is unavailable, report that and stop without guessing or switching sources.
- Applying the ready label starts trusted workflow coordination for planning, development, testing, review, and opening a linked pull request, without Python orchestration scripts.
- Preserve existing retry limits and approval rules. Failed tests and rejected changes cannot merge.
- Remove the old orchestration scripts only after trusted workflows successfully handle both the question and a ready Issue.
- Create a GitHub Issue for each specification approved after Spec Validator and Approval bot approval, with all required checks passing.
- Deployed agents use GitHub MCP for repository reads and do not use it to write. Only approved workflows on main may write.
- When answering the specified question, explain the process implemented at the revision inspected, independently find the code, and link to the exact lines read. Report missing evidence. If MCP is unavailable, report that and stop without guessing or switching sources.
- Applying the ready label starts approved workflows on main coordinating planning, development, testing, review, and opening a linked pull request, without Python orchestration scripts.
