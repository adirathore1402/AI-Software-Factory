# SPEC-018-r1

## Product ask

Retire the factory's Python orchestration scripts. Have the deployed agents use GitHub MCP for repository access and trusted workflows coordinate the work.

## Tests

- Ask only "How does the factory create GitHub Issues from approved specifications?" The Developer finds the code independently, explains the steps and links to the exact lines it read. The run shows GitHub MCP reads and no writes.
- If evidence is missing, the Developer says what it could not verify. If MCP is unavailable, it reports that and stops without guessing or switching to another source.
- Mark an Issue ready. The factory plans, develops, tests, reviews and opens a linked PR without running Python orchestration scripts.
- Fail a test or reject a change. The existing retry limits and approval rules still apply. The failed or rejected change cannot merge.
- Remove the old orchestration scripts and repeat both the question and the ready Issue successfully.
