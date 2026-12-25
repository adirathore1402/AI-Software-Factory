# SPEC-048-r1

## Product ask

Group the factory's GitHub, Microsoft Learn and Azure MCP integrations in one Python package without breaking existing commands or connected projects.

## Tests

- Run the existing GitHub check with a matching pinned file and then a different file. With simulated service responses, the first must pass and the second must fail, just as before.
- Ask for a supported Learn topic and for the selected agent's Azure version. Check that each uses only its selected source. Simulate an unavailable source and verify there is no fallback to a different source.
- Compare the names of all existing factory and product test cases, including each parameter choice, before and after the move. A missing test and an extra copy of another test must not cancel each other out.
- Compare the files a product agent can see and change before and after. The calculator and its tests stay in scope. Web tests and factory code stay out of scope.
- Check both a factory checkout and a connected project with different source and test folders. Each must still use its own project settings and the trusted factory code.

## Acceptance criteria

- Put the reusable GitHub, Learn and Azure MCP clients together in one clearly named importable factory package, with one implementation per client. Keep the command entry points separate from the clients. Document where each client lives and how to run and test it.
- Preserve existing command paths, inputs, outputs, exit codes, setup commands and dependency versions. The GitHub-only check must run without Azure packages or Azure credentials. It must succeed when the pinned root lists README.md and its content matches the local file, and fail for a missing entry or mismatched content.
- For a supported Learn topic use only Microsoft Learn. For a local Azure version lookup use only Azure and return the selected role's version. If a selected source is unavailable, report failure without switching sources or publishing an answer. Preserve pinned GitHub reads, citation checks and tool limits.
- In both the factory checkout and a connected project with different source and test folders, load the trusted factory code but use each project's own settings and folders. Preserve the exact readable and editable file sets. In the factory these include the calculator and its unit tests, not web tests or factory code.
- Compare both suites with the starting revision. Require each original test name including parameter choices exactly once, no new skips and no regressions. Verify command outputs and exit codes on success and failure. Use simulated services for these checks; do not contact services, run a model or deploy to verify the move.
- Keep the factory, product, infrastructure, specifications and automation separate. Keep test folders, agent definitions and review instructions in place. Leave workflow permissions, pinned consumer versions, isolated product tests, approval rules and release selection unchanged.
