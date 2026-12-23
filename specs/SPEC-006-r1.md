# SPEC-006-r1

## Product ask

Give maintainers a reproducible comparison of a single coding agent and the full factory on identical tasks, counting failures and missing prices honestly.

## Scope

This specification defines a separate implementation task for an offline scorecard. The input is one UTF-8 JSON object with a `source` of `fixture` or `measured` and a nonempty `tasks` array. The source label is a declaration by the producer, not independent proof of a live run. Every task has exactly these fields:

- `id`: a unique, case-sensitive ASCII identifier of 1 to 64 letters, digits, underscores or hyphens.
- `revision`: the starting code revision, 40 lowercase hexadecimal characters.
- `budget`: the positive integer token allowance shared by both attempts.
- `single` and `team`: exactly one result per strategy, both for this task and starting revision.

Each result has exactly `completed`, `held_out`, `regression`, `tokens`, `retries`, `duration_ms`, `short_nusd` and `long_nusd`. The first three are booleans indicating delivery and the outcomes of independent acceptance and regression checks. Undelivered work must report both checks false. Other fields are nonnegative integers no larger than 10^15; both prices in billionths of a US dollar may instead be null together. The same upper bound applies to the budget. A boolean is not an integer count.

An attempt succeeds only when delivered, both checks pass and tokens do not exceed its budget. Completion counts delivery even when over budget. Include every attempt in totals. The command reads one document on standard input and writes one JSON report on standard output.

## Non-goals

No model calls, code execution from input, billing integration, task generation, benchmark claims, or selection of a winning strategy. Held-out checks and data collection are separate work.

## Acceptance criteria

- AC-01: Report `source`, `task_count` and separate `single` and `team` summaries. Each gives `completed`, `succeeded` and `over_budget` counts, `completion_rate` and `success_rate` as fractions of all tasks, `total_tokens`, `total_retries` and `mean_duration_ms`. Equal-to-budget is allowed. Results are independent of task order.
- AC-02: For each strategy report both short and long estimated USD per success: sum that strategy's costs including failures, divide by its successful task count and convert to dollars. Return null for both if any price is unknown for that strategy or it has no successes. Known zero remains zero when a success exists.
- AC-03: Reject malformed input, duplicate JSON keys, missing or extra fields, invalid values, empty batches and duplicate task IDs. Exit nonzero with `Invalid evaluation batch` on standard error and no report. Apart from the validated source label and aggregate metrics, do not copy input values into the output.

## Verification

Use synthetic pairs with a known answer. For two delivered attempts, one success at budget and one regression failure, expect two completions, completion rate 1, success rate 0.5 and both costs counted against one success. Check an over-budget attempt, failed held-out check, no successes, unknown and zero costs and reversed input. Exercise malformed input through the command and prove private strings are absent. Label every synthetic report `fixture`.

## Tasks

- T01: AC-01, AC-02, AC-03
