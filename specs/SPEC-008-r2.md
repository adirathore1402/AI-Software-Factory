# SPEC-008-r2

## Product ask

Let the maintainer compare a single coding agent with the factory team on the same calculator task, including failures, time, tokens and price estimates.

## Scope

Supersedes: SPEC-008-r1

This replacement changes one rule: a qualifying test may assign its clamp result before asserting. It is a complete replacement, not an additional run. The implementation task has no dependency on results from the previous revision.

The separate implementation task adds one command, `python factory/pilot.py`, for a trusted checkout with existing Foundry access and a sealed test image. Each invocation evaluates exactly the clamp request from SPEC-007-r1. Resolve Git HEAD once and read the starting product files directly from that commit, not the working tree or index. Use only the committed regular Python files directly under `product/src` and `product/tests`. Both strategies and the grader use that same snapshot and report that same commit. Ignore staged, unstaged and untracked changes; never save proposals. Use a fresh agent session per strategy. No task arguments or user prompts.

Single goes first. It uses the existing request guard, one Developer call with the starting files and request, the existing file parser, secret and safe-source checks, the change guard and a sealed candidate test run. No generated plan, reviewer or Developer retries. Team goes second and uses the existing guarded build path unchanged, including planning, candidate tests, review and bounded correction. The same delivery test in AC-01 applies to both after their gates. Grade each completed proposal independently with the SPEC-007-r1 grader. Never feed the independent grading results or held-out test file into either generation path.

Each strategy has 50000 tokens and eight agent calls. These are stopping thresholds, not a promise about billing. Before each logical model call stop that attempt as incomplete if either threshold has already been reached. Count every returned input and output token, including guards and the entire final response even if it takes the attempt over budget. A final delivery needing no further calls still counts as completed; the scorecard excludes over-budget work from success. Count one retry for each call with positive retry index. Stop timing after grading for completed attempts, or immediately after the final incomplete outcome is determined for any other scored attempt, including gate failure, refusal, missing contribution or budget stop. Close the generation session before checking delivery.

The fixed task is to add integer clamp to calculator.py, preserving existing behavior and adding tests. It returns the value inside the inclusive range, the nearest bound outside and raises ValueError for reversed bounds. The trusted grader supplies this request and returns the two independent booleans `held_out` and `regression`.

Only paths fully matching `product/tests/test_[a-z0-9_]+\.py` count as tests and only `product/src/[a-z][a-z0-9_]*\.py` as production source. A file is changed when its text differs from the snapshot or its path is new. A qualifying test file contains a top-level synchronous Python function with a name beginning `test_` and at least one more character. Count a direct call spelled `clamp(...)` or `calculator.clamp(...)` anywhere in the function body, including assignments and control flow. Do not inspect nested functions, lambdas or classes, decorators, parameter defaults or comments. Match syntax only: do not resolve imports, aliases or runtime reachability. An added comment alone is not a call. The independent grader measures correctness even when the candidate's assertions are ineffective.

The measured batch has `source` equal to `measured` and one entry in `tasks` with `id`, `revision` (40 lowercase hexadecimal digits), `budget`, `single` and `team`. Each strategy object has `completed`, `held_out`, `regression`, `tokens`, `retries`, `duration_ms`, `short_nusd` and `long_nusd`. Start timing immediately before opening the session and truncate fractional milliseconds. Count one call per agent request, not internal transport attempts. A blocking decision with usage is a scored refusal. Missing counts take precedence over scoring any refusal. Both completed and incomplete attempts use the same accounting rules. Run the other strategy after an ordinary refusal, but abort the entire comparison on a measurement error.

Use the existing scorecard on the batch, not a new scoring formula. For this one-task report `source` is `measured` and `task_count` is 1. For each strategy the `completed` count and `completion_rate` are both 1 for delivery and 0 otherwise. The `over_budget` count is 1 only for more than 50000 tokens. The `succeeded` count and `success_rate` are 1 only for a completed, within-budget attempt with both grading flags true. Otherwise they are 0. `total_tokens`, `total_retries` and `mean_duration_ms` equal that attempt's values. `short_usd_per_success` and `long_usd_per_success` are the two cost totals divided by 1000000000 for a priced success, both null otherwise. Use the existing per-call estimates, rounded to the nearest billionth of a dollar before summing. Unknown cost does not invalidate measured token counts.

For example, a single strategy with three calls of 1000 tokens each, changed source, a qualifying test, passed gates, failed acceptance and passed regression has 3000 tokens, one completion and zero successes. If the team needs a ninth request it has zero completions. If instead its eighth request delivers at 50001 tokens and passes both independent checks, it has one completion, one over-budget attempt and zero successes. Each invocation starts from scratch.

On a valid measurement exit zero even if both attempts fail their gates. Validation failures in a generated proposal (including bad JSON), rejection by a guard or reviewer, and failing candidate tests are strategy outcomes, not infrastructure errors. For the team, a recoverable failure is final only after its normal corrections are exhausted or blocked. Missing credentials, invalid project inputs, unavailable Git revision, missing or blank `TEST_IMAGE`, container startup errors and unavailable model usage invalidate the measurement. On invalid measurement use only the fixed diagnostic in AC-03 on standard error and leave standard output empty.

## Non-goals

No workflow changes, repository writes, new cloud resources, automatic reruns, claims of statistical significance or price guesses.

## Acceptance criteria

- AC-01: Run single then team on identical inputs with the generation rules above. Never execute proposed code without the sealed test image. Completion requires changed production source, a qualifying function and call in a new or changed test file, and passing the strategy's gates. A call assigned to a variable in a test counts just like an inline assertion; a call only in a nested helper does not. An unchanged test file cannot qualify. Source-only, test-only and failed-gate attempts are incomplete. Only completed work is independently graded. A failed independent check does not undo completion.
- AC-02: Enforce the call and token thresholds separately per strategy. A guard refusal with recorded usage, blocked next call or exhausted generation retries counts as incomplete with both grading flags false. Count all measured usage and retries, including those from incomplete attempts. Sum short and long estimates separately in billionths of a dollar. If any call in a strategy lacks a price, both prices for that strategy are null.
- AC-03: Emit one JSON object containing `batch` (SPEC-006-r2, source `measured`, one task `clamp` with the HEAD revision and budget 50000) and `scorecard` (the corresponding aggregate report). On missing image, missing input or output count, transport failure or grader startup error exit nonzero with `Evaluation unavailable` and no report. Do not print prompts, replies, candidate code, test output, model names, raw exceptions or additional trace lines.

## Verification

With passing gates and changed production code, `result = clamp(1, 0, 2)` followed by `assert result == 1` inside `test_range` in a new `product/tests/test_range.py` reaches grading, as does `assert calculator.clamp(1, 0, 2) == 1`. Repeat with the only call inside a nested helper and confirm no delivery. If the same test file is already present in the baseline and resubmitted unchanged, the attempt is incomplete.

In the runner implementation PR simulate both agents and sealed tests. In a test repository change calculator.py after committing and add an untracked test. Only the committed files should appear in both starting inputs and grading. Ensure the original files remain unchanged, and exercise independent failure, refusal, exactly 50000 tokens, eight calls and a final over-budget delivery. Compare a source-only proposal with one that also supplies a test calling clamp. The same function in `product/src/notes.py` does not count. A gate failure 35.8 ms after session start must report 35 ms. Confirm unknown prices stay unknown. Simulate missing counts and infrastructure errors and check both output streams. Validate a successful pair with the existing offline scorecard. Live execution is a separate workflow task.

## Tasks

- T01: AC-01, AC-02, AC-03
