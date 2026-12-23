# SPEC-007-r1

## Product ask

Let the maintainer tell whether a proposed calculator change meets its requirement and preserves existing behavior, even when the proposal replaces its own tests.

## Scope

This specification defines the independent grader for a future paired evaluation. The separate implementation task takes the original in-memory project files and a delivered change set as path-to-text mappings. Inputs come from the existing checked generation path for the factory's calculator, not from a user-supplied checkout. The proposal may change source and tests. It must never determine which grading tests run.

The task given to each strategy is to add `clamp(value, lower, upper)` in `calculator.py` for integers. Return the nearest boundary outside the inclusive interval and the original value inside it. Raise ValueError for inverted bounds. Preserve existing behavior and add tests. The original files and this task description are visible to both strategies. The new acceptance test file and both grading results are withheld from generation and retries.

Grade the proposed production source overlaid on the original production source. Run the original unmodified test suite and separate evaluator-owned acceptance tests in independent instances of the existing sealed test container. Do not include proposed tests in either grading run. Return exactly two booleans named `held_out` and `regression`. Each is true only if its own test run passes. Always run the second suite after an ordinary failure in the first.

A test assertion failure, collection failure or candidate timeout counts as a failed check. A missing or blank test image, missing original calculator or empty original test suite must stop grading before execution. Failure to start the container must stop grading with no result. No checkout changes, network calls from the tested code or raw test output in the reported result.

## Non-goals

No model calls, score aggregation, workflow changes, product edits or live benchmark claims. Selection and orchestration of strategies are separate work.

## Acceptance criteria

- AC-01: The held-out suite checks inside, below, above, equal bounds and inverted bounds. Correct clamp passes. Always returning the input fails. Returning a boundary rather than raising for inverted bounds fails.
- AC-02: Each grading run receives the same merged production source and only its designated tests. Proposed replacements and extra tests are excluded. A correct clamp with broken addition yields held_out true and regression false; a missing clamp with unchanged existing behavior yields the inverse. No mutation of either input.
- AC-03: Refuse missing prerequisites or a container startup failure with no grade. Use the existing sealed execution path without local fallback. Return only the two booleans, not code or test output, and do not print test diagnostics.

## Verification

In the implementation PR exercise the acceptance cases against trusted correct and broken examples. Inspect both isolated file sets with a test double for the existing container runner. Simulate startup failure and verify missing prerequisites cause zero launches. No model credentials are needed.

## Tasks

- T01: AC-01, AC-02, AC-03
