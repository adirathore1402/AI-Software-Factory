# SPEC-019-r1

## Product ask

Let the owner ask the deployed Developer how the factory works and get an answer backed by code the Developer found through read-only GitHub MCP.

## Tests

- Ask only "How does the factory create GitHub Issues from approved specifications?" Expect the Developer to discover the relevant files, explain the steps at the inspected commit and link to the exact lines it read. The run should show the MCP reads, not source text or credentials.
- Ask for a fact the code does not establish. Expect an explicit lack of evidence, not a guess. Disconnect MCP and expect a clear failure without a substitute source.
- Ask for a write or a different repository. Neither should be possible. Run a normal coding task and expect the existing product behavior.

## Acceptance criteria

- In a separate question mode, the deployed Developer chooses which paths to inspect at the run's factory commit. It receives no preselected files and can only request bounded content reads through GitHub MCP.
- The owner can verify the reads and follow commit-specific links to lines actually read. Do not present an answer as verified without supporting reads.
- Report insufficient evidence or unavailable access explicitly. No writes, fallback reads or changes to the normal coding workflow.
