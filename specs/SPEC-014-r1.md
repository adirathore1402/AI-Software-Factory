# SPEC-014-r1

## Product ask

Let the factory owner see the existing Developer choose what to inspect through GitHub MCP and test its own proposed scorecard change before handing it to an independent Reviewer.

## Scope

Build a bounded factory-maintenance path, separate from the owner-labeled product workflow. This is the bootstrap for the first agent-written factory task, not the scorecard feature itself. The only supported target is the report function in `factory/scorecard.py` and new tests appended to `factory/test_scorecard.py`. A separate approved feature spec must explicitly opt in: the first nonblank line of its Scope must be exactly `Factory target: scorecard-report`. Require one task T01, an active merged revision and the existing trusted open Issue record. No editable Issue text, PR description or arbitrary prompt selects work.

T01 implements the capability. T02 wires it into one owner-initiated workflow after T01 merges. The workflow input is only a spec key such as `SPEC-015-r1`. Verify the original factory repository (the FACTORY_REPO constant in factory/specs.py at 368c284f5ab457a22cb35179e037d37d2239e371), initial owner dispatch and main branch. Check out the event SHA without persisted credentials. Require the target spec on that commit to match the pinned approved version. Use its original ask and criteria for the existing request guard, Planner, Developer and Reviewer. The guard must allow the request before planning.

Use the existing Foundry Developer with client-side function calling in a distinct maintenance mode. The host presents file choices, not the source, in the initial request. The agent can inspect the implementation or tests in either order, request a sealed trial of its proposed report function and additional tests, revise after feedback and finish. Tools are requests, never commands. Do not expose credentials, shell access, arbitrary paths, repository selection, ref selection, approval, merge or deployment to the model. Keep the other agents tool-free. Outside this opt-in mode the host executes no agent tools; preserve ordinary product generation and evaluation behavior.

The host resolves only the two fixed files through the official GitHub MCP server in read-only mode using get_file_contents, the fixed repository and full event SHA. Verify exact file content against the committed regular Git blobs before returning text. No fallback to a branch, local file or web request when MCP fails. Check both files for secrets before disclosure. A malformed call, unsupported tool, wrong file, content mismatch or infrastructure failure stops the run without a proposal.

For a trial accept two code strings, not filenames or commands. Require exactly one undecorated `report(batch)` function and one or more undecorated top-level synchronous `test_` functions with new distinct names, no parameters, no annotations or defaults. Apply the existing secret and safe-source checks to both fragments. Preserve all original code outside the report function, including every existing test. Require a real change. Run the change guard before running candidate code. Reuse the existing sealed test runner on copies of both modules next to each other, never the local Python fallback. Return only pass or fail to the Developer. Do not edit the checkout. Only the most recent successful trial can be submitted and only if no later trial failed. Require explicit completion by the Developer and approval by the existing independent Reviewer over the request, original code, proposed change and actual test outcome.

Stop after at most eight Developer requests, eight tool calls and three trials per run. Stop before exceeding any limit, on an invalid completion or on rejection. Log only fixed tool names, result categories, revision and the existing privacy-safe telemetry, not prompts, responses, source, tool arguments, raw test output, exception details or credentials. The review-approved result consists only of the two proposed fragments for the selected task and revision. This workflow may retain that result in a one-day GitHub Actions artifact for trusted handoff, never in logs.

## Non-goals

No change to the product file boundary, no privileged write job, automatic PR creation, merge, deployment of candidates, new cloud resources or new standing credentials. The normal agent instruction release is unchanged. The subsequent feature PR must use the ordinary tracked task branch, evidence, Build, approval and merge rules. This requirement does not itself opt into scorecard work.

## Acceptance criteria

- AC-01: T01 provides the existing Developer with two bounded client functions only in the trusted scorecard session: read one of the two approved files through the read-only official GitHub MCP server at the exact committed SHA, or test proposed report and test functions. Verify committed content and secrets, reject other requests, never fall back on MCP failure and preserve ordinary calls. Record safe tool outcomes without arguments or content.
- AC-02: T01 verifies the active single-task opt-in spec and open linked Issue, then uses the existing guard and Planner, at most eight Developer requests, eight tool calls and three trials. Enforce the fragment restrictions, preserve every other line, run deterministic checks and change guard before sealed tests only, and require explicit finish on the latest passing trial plus independent Reviewer approval. Fail closed on invalid input, errors, rejection or exhausted limits. Never execute proposals locally or edit the checkout.
- AC-03: T02 adds one manual main-only workflow in the original factory, owner and first attempt only, with only a spec key as input, event-SHA checkout, credentials not persisted, repository contents and Issues read plus OIDC only, existing agent environment, 20-minute timeout, pinned read-only GitHub MCP server and existing sealed image. Publish only the approved task-bound result as a one-day artifact. No write, merge or deployment job. Document dispatch, limits, proof and handoff.

## Verification

For T01 use simulated Foundry requests and MCP responses. Exercise a Developer choosing tests before source, failed trial followed by a corrected passing trial, finish and approval. Check the returned proposal, unchanged original tests, safe logs, exact repository and SHA. Reject wrong paths, missing or changed records, a failed MCP read, a mismatch, malformed tool arguments, forbidden fragments, unsealed execution, failed latest trial, guard or reviewer refusal and work beyond the limits. Exercise the unchanged product path.

For T02 inspect parsed workflow triggers, permissions, checkout and order. Verify the controls reject a non-owner, fork, tag, feature branch or rerun. Verify a failed run cannot upload a proposal. After both tasks merge, use a separate approved scorecard feature task to confirm live tool choices, sealed tests, review and unchanged checkout. A simulated run is not live proof.

## Tasks

- T01: AC-01, AC-02
- T02: AC-03
