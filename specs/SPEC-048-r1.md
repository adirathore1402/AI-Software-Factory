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
- Preserve existing command paths, input and output formats, exit codes and dependency versions. Existing setup commands must still work for both the factory and connected projects. The GitHub-only check must not need Azure packages or credentials.
- Keep the factory, product, infrastructure, specifications and automation separate. Keep existing test folders, agent definitions and review instructions in place. Preserve project selection and the exact product agent read and write limits, including protection of web tests and the factory itself.
- Compare existing test identities and results in both suites against the starting revision. Require each original case exactly once, no new skips and no regressions. Check command compatibility on success and failure and verify that both local and connected projects still load the intended code.
- Preserve pinned GitHub reads, citation checks, source restrictions, failure handling and tool limits. Keep workflow permissions, pinned consumer versions, isolated product tests, approval rules and release selection unchanged. Verify the move offline without contacting services, running a model or deploying.
