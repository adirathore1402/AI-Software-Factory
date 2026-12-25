# SPEC-044-r1

## Product ask

Show how many tasks both strategies solved, only the single agent solved, only the team solved, or neither solved, so equal success rates do not hide different results.

## Tests

- Factory target: scorecard-report
- On four tasks, let both succeed on the first, only the single agent on the second, only the team on the third and neither on the last. Expect one in each group. Reverse the order and expect the same report.
- Compare two batches where each strategy succeeds on one of two tasks. If they solve the same task, expect one shared success and one shared failure. If they solve different tasks, expect one success unique to each strategy and zero in both shared groups.
- Give both strategies a budget of 100 tokens each. Both deliver and pass both checks. The single agent uses 100 tokens and has an unknown price. The team uses 101 tokens. Expect one single-only success and zero in the other groups.
- Count a missing delivery, a failed independent acceptance check and a failed regression check as unsuccessful attempts even when under budget. Reject a duplicate task identifier rather than counting the task twice.

## Acceptance criteria

- For every valid fixture or measured batch, add one top-level `paired` summary to the existing scorecard report. It contains exactly four nonnegative integer counts: `both`, `single_only`, `team_only` and `neither`. Include zero counts.
- Classify each task once by comparing its two attempts. A strategy succeeds only if it delivered, passed both the held-out and regression checks and stayed at or below its own token budget. Missing prices do not change success.
- The counts must sum to the task count. Shared successes plus each strategy's unique successes must match that strategy's existing success count. Results must not depend on task order.
- Preserve all existing report fields, values, price handling and input validation. Invalid batches still produce no report. Add no task identifiers, revisions, private text or recommendation of a winner.
