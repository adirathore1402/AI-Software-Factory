# SPEC-014-r1

## Product ask

Let the factory owner see the existing Developer choose what to inspect through GitHub MCP and test its own proposed scorecard change before handing it to an independent Reviewer.

## Scope

Build a bounded factory-maintenance path, separate from the owner-labeled product workflow. This is the bootstrap for the first agent-written factory task, not the scorecard feature itself. The only supported target is the report function in `factory/scorecard.py` and new tests appended to `factory/test_scorecard.py`. A separate approved feature spec must explicitly opt in: after the mandatory Supersedes line for revisions above one, the first nonblank line of Scope must be exactly `Factory target: scorecard-report`. For revision one use the first nonblank Scope line. Require exactly one task named T01, an active merged revision and the existing trusted open Issue record. No editable Issue text, PR description or arbitrary prompt selects work.

### Assignment

This document's T01 implements the session. Its T02 adds the workflow after T01 merges. The single feature task mentioned below always belongs to another spec. A dispatch supplies only its key, for example `SPEC-015-r1`. Validate the exact spec-key grammar in factory/specs.py before any lookup.

Use the existing SPEC-001-r1 trust boundary. The trusted tag records established by the spec handoff are the authority for approval, as in `tracked` and `active` in factory/spec_issues.py at 368c284f5ab457a22cb35179e037d37d2239e371. Require one claim and exactly one Issue link pointing to the same merge, the matching bot-created non-PR Issue ID and number, and open state. Read the spec at the claim commit. Require identical spec blob IDs at the claim, event SHA and current main, and no higher revision on main. No new PR-history lookup. Missing or uncertain evidence fails before any agent call. A later main commit changing only unrelated files does not invalidate work.

Send the pinned ask and all assigned criterion IDs and texts, not the Issue title or body, to the request guard, Planner, Developer and Reviewer. Require the existing Security-Guard ALLOW decision before planning, then the existing numbered plan before invoking the Developer. Include the plan in the Developer request. Use the existing decision and plan parsers and their retry limits. The Developer budget below applies only to the Developer.

Use the existing Foundry Developer with client-side function calling in a distinct maintenance mode. The host presents file choices, not the source, in the initial request. The agent must inspect both files before its first trial, choosing the order. It can repeat reads, request a sealed trial, revise after feedback and finish. Tools are requests, never commands. Do not expose credentials, shell access, arbitrary paths, repository selection, ref selection, approval, merge or deployment to the model. Keep the other agents tool-free. Outside this opt-in mode the host executes no agent tools; preserve ordinary product generation and evaluation behavior.

Accept either one function call per Developer turn or a final answer whose trimmed text is exactly `SUBMIT` with no calls. Ignore interim commentary, not extra final answers. The two calls are `read_scorecard` with exactly one string field `file` (`source` or `tests` respectively), and `try_scorecard` with exactly two nonempty strings `report` and `tests`. Reject duplicate or extra keys. A turn is one host request to Foundry for the Developer including follow-ups. A failed assertion consumes a trial and the agent may retry; an invalid call stops immediately. For example: read tests, read source, try (fail), try (pass), SUBMIT uses five turns, four calls and two trials. A pass followed by a failure then SUBMIT yields no result.

The host resolves only the two fixed files through the official GitHub MCP server in read-only mode using get_file_contents, the fixed repository and full event SHA. Verify exact file content against the committed regular Git blobs before returning text. No fallback to a branch, local file or web request when MCP fails. Check both files for secrets before disclosure. A malformed call, unsupported tool, wrong file, content mismatch or infrastructure failure stops the run without a proposal.

### Trial and submission

The report fragment must parse as exactly one top-level synchronous `def report(batch):` with a single ordinary positional-or-keyword parameter. Its syntax tree ignoring source positions must differ from the original report. The tests fragment must parse as one or more top-level synchronous functions with distinct names starting `test_`, not present among the original module's top-level functions, and zero parameters. No other top-level statements. Neither kind of function may have decorators, type parameters, annotations or defaults. Apply `check_secrets` and `check_safe_to_run` from factory/checks.py to the two fragments. Reject invalid proposals before testing.

Each trial starts from the same event blobs, never a previous proposal. Replace only the original report definition from its def line through its last body line. Append tests on fresh lines at the end of the original test module. Keep all other bytes, including every existing test. Require the change guard to ALLOW the request and proposed change before execution. Do not edit the checkout. Run the entire resulting test module with the scorecard module beside it using the existing sealed Docker isolation, never local Python. Use pytest exit zero for pass, one for fail; any other exit, timeout, missing image or runner error stops without a result. Only pass or fail goes back to the Developer, never test output. A failed trial invalidates every earlier pass. Reads do not change the trial result.

SUBMIT without a trial or with a failing last trial stops immediately. Otherwise give the existing independent Reviewer the pinned requirements, original files, last trial changes and observed pass. CHANGES, REJECT or no valid decision after the normal decision retry stops without a proposal. No retry of a review rejection in this pilot.

Stop after at most eight Developer requests, eight tool calls and three trials per run. The eighth turn can submit but there is no ninth turn. On any stop without approval fail the job and publish nothing. Log each tool attempt with a fixed operation label (read source, read tests, trial or invalid), result (ok, failed or stopped) and event SHA alongside the existing privacy-safe telemetry, not prompts, responses, source, tool arguments, raw test output, exception details or credentials.

Only the existing Reviewer decision APPROVE permits handoff. Repeat assignment verification immediately before writing the result. Require unchanged claim SHA, spec blob, Issue ID and number, and continued eligibility. Write one JSON object outside the checkout containing exactly `spec` (feature key string), `task` (string `T01`), `issue` (positive integer Issue number), `revision` (full event SHA string), `report` and `tests` (strings from that last trial). Write nothing on rejection or error.

### Workflow

Use a single workflow_dispatch job. Require the fixed repository literal from FACTORY_REPO in factory/specs.py at 368c284f5ab457a22cb35179e037d37d2239e371, exact `refs/heads/main`, nonzero event sender ID equal to repository owner ID and run attempt 1, before sign-in. Skip ineligible runs. Use the existing factory environment and agent consumer identity. Check out github.sha at dispatch without persisted credentials. Use the job's short-lived repository token for read-only access, the official GitHub MCP server pinned by digest, and the existing factory/sandbox image built from that checkout. Fail on setup error. Invoke one session; only on success upload its single JSON file as a one-day Actions artifact. A failed upload fails the run. Each fresh eligible dispatch is a separate run; never reuse a prior result or create a tracking Issue. No automatic workflow retries.

## Non-goals

No change to the product file boundary, no privileged write job, automatic PR creation, merge, deployment of candidates, new cloud resources or new standing credentials. Developer instruction and tool configuration changes use the existing main-only agent release. The subsequent feature PR must use the ordinary tracked task branch, evidence, Build, approval and merge rules. This requirement does not itself opt into scorecard work.

## Acceptance criteria

- AC-01: T01 provides the existing Developer with two bounded client functions only in the trusted scorecard session: read both files in agent-selected order through the read-only official GitHub MCP server at the exact committed SHA before trial, or test proposed report and test functions. Verify committed content and secrets, reject other requests, never fall back on MCP failure and preserve ordinary calls. Record safe tool outcomes without raw arguments or content.
- AC-02: T01 verifies the active single-task opt-in spec and open linked Issue before work and again before returning the six-field result. Use the existing guard and Planner, at most eight Developer requests, eight tool calls and three trials. Enforce the fragment restrictions, preserve every other line, run deterministic checks and change guard before sealed tests only, and require SUBMIT on the latest passing trial plus independent Reviewer approval. Fail closed on invalid input, errors, rejection or exhausted limits. Never execute proposals locally or edit the checkout.
- AC-03: T02 adds one manual main-only workflow in the original factory, owner and first attempt only, with only a spec key as input, event-SHA checkout, credentials not persisted, repository contents and Issues read plus OIDC only, existing agent environment, 20-minute timeout, pinned read-only GitHub MCP server and existing sealed image. Publish only the approved task-bound result as a one-day artifact. No write, merge or deployment job. Document dispatch, limits, proof and handoff.

## Verification

For T01 use simulated Foundry requests, GitHub records, sealed runner and MCP responses. Exercise a Developer choosing tests before source, failed trial followed by a corrected passing trial, finish and approval. Check the returned proposal, unchanged original tests, safe logs, exact repository and SHA. Reject wrong paths, missing or changed records, a failed MCP read, a mismatch, malformed tool arguments, forbidden fragments, unsealed execution, failed latest trial, guard or reviewer refusal and work beyond the limits. Exercise the unchanged product path.

In particular, a superseded revision or closed Issue at the final check must discard an approved proposal. Editing an open Issue's text alone must not change the request. Exercise both read orders, mixed call and final answer, duplicate arguments, reading only one file before trial, identical report with whitespace changes, duplicate test names, guard refusal, exit codes 0, 1 and 2, trial four blocked before execution, and SUBMIT on turn eight versus an eighth read with no remaining submission turn.

For T02 inspect parsed workflow triggers, permissions, checkout and order. Verify the controls reject a non-owner, fork, tag, feature branch or rerun. Verify a failed run cannot upload a proposal. After both tasks merge, use a separate approved scorecard feature task to confirm live tool choices, sealed tests, review and unchanged checkout. A simulated run is not live proof.

## Tasks

- T01: AC-01, AC-02
- T02: AC-03
