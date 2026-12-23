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
