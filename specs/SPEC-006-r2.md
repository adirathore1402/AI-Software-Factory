# SPEC-006-r2

## Product ask

Give maintainers a reproducible comparison of a single coding agent and the full factory on identical tasks, counting failures and missing prices honestly.

## Scope

Supersedes: SPEC-006-r1

Revision one described prices as nullable together while AC-02 referred to any unknown price. This replacement accepts each tier independently as an input. A partial price preserves the attempt's correctness and duration measurements but cannot support a cost comparison.

This specification defines a separate implementation task for an offline scorecard. The input is one UTF-8 JSON object with a `source` of `fixture` or `measured` and a nonempty `tasks` array. The source label is a declaration by the producer, not independent proof of a live run. Every task has exactly these fields:

- `id`: a unique, case-sensitive ASCII identifier of 1 to 64 letters, digits, underscores or hyphens.
- `revision`: the starting code revision, 40 lowercase hexadecimal characters.
- `budget`: the positive integer token limit for each strategy separately. With a limit of 100, each can use 100 tokens; this is not a shared pool.
- `single` and `team`: exactly one result per strategy, both for this task and starting revision.

Each result has exactly `completed`, `held_out`, `regression`, `tokens`, `retries`, `duration_ms`, `short_nusd` and `long_nusd`. The first three are booleans indicating delivery and the outcomes of independent acceptance and regression checks. Undelivered work must report both checks false. Other fields are nonnegative integers no larger than 10^15, except that either or both prices may be null. Both price keys are mandatory. Prices are in billionths of a US dollar. The same upper bound applies to the budget. A boolean is not an integer count.

An attempt succeeds only when delivered, both checks pass and tokens do not exceed its budget. Completion counts delivery even when over budget. Include every attempt in totals. `python factory/scorecard.py` reads one document on standard input and writes one JSON report on standard output. Accept only the listed keys at every level. Counts use JSON integer syntax, without a decimal point or exponent. The input must be UTF-8 without a byte order mark.

For each strategy, sum only its own records. For example, if two single-agent attempts cost 1000000 and 2000000 short-price units, and just the first was successful, the short price per success is 0.003 USD. Unknown prices for the team do not affect this number. If a task is not delivered it is still included in the task count, all sums and the duration mean. Its over-budget flag depends only on token use.

## Non-goals

No model calls, code execution from input, billing integration, task generation, benchmark claims, or selection of a winning strategy. Held-out checks and data collection are separate work.

## Acceptance criteria

- AC-01: Report `source`, `task_count` and separate `single` and `team` summaries. Each gives `completed`, `succeeded` and `over_budget` counts, `completion_rate` and `success_rate` as fractions of all tasks, `total_tokens`, `total_retries` and `mean_duration_ms`. Equal-to-budget is allowed. Results are independent of task order.
- AC-02: Each summary includes `short_usd_per_success` and `long_usd_per_success`. For each tier sum that strategy's costs including failures, divide by its successful task count and divide by 1000000000. Accept one or both price values as null on any attempt. In that case, or with no successes, return null for both prices for that strategy only. Known zero remains zero when a success exists and prices are complete. Use JSON numbers for all available metrics, comparing fractional values to within 1e-12 relative error (zero must match exactly).
- AC-03: Reject malformed input, duplicate JSON keys, missing or extra fields (including an absent price key), invalid values, empty batches and duplicate task IDs. Exit nonzero with `Invalid evaluation batch` on standard error and no report. Apart from the validated source label and aggregate metrics, do not copy input values into the output.

## Verification

Use synthetic pairs with a known answer. For two delivered attempts, one success at budget and one regression failure, expect two completions, completion rate 1, success rate 0.5 and both costs counted against one success. Check an over-budget attempt, failed held-out check, no successes, zero costs and reversed input. Check short-only null, long-only null and both null independently of missing keys. Exercise malformed input through the command and prove private strings are absent. Label every synthetic report `fixture`.

## Tasks

- T01: AC-01, AC-02, AC-03
