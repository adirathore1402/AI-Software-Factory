# SPEC-042-r1

## Product ask

Let the owner check whether a single proposed factory run, including all work it could start automatically, fits the remaining allowance before spending anything.

## Tests

- A subscription has 900 units left under its limit and 800 in remaining credit. The factory has 700 left under its limit. Another factory run has reserved 200 not yet billed. A review costing at most 300 and a possible release costing at most 200 together fit exactly. Increase either cost by one and expect a stop.
- Keep the same figures and reserve another 350 for unrelated work on the subscription. Only 250 remains available to the factory. Do not subtract unrelated work from the factory limit or count the original 200 twice against the same limit.
- A change looks affordable before the second review call and automatic release checks are included. Refuse an incomplete quote. Also stop for missing prices, unknown retry bounds, stale usage or an outstanding charge with no upper bound.
- A billing period starts on the fifth. On the first of the following month keep the same limits and usage. At the next period boundary refuse the old figures, even if they showed money left.
- A local check using synthetic figures must neither contact a provider nor reserve funds. A passing check must not authorize a later run.

## Acceptance criteria

- Provide an offline, read-only check for one proposed run using an explicit current time, billing period, dated balances and outstanding commitments. Use the same currency and nonnegative integer minor units for all input amounts. Require a stated freshness limit and reject future, expired, inconsistent or mismatched evidence. Use the supplied period from its inclusive start to its exclusive end, not the calendar month. A new period needs fresh balances.
- Compare the subscription limit less usage, the remaining credit and the factory limit less factory usage. Deduct unbilled commitments once from each applicable balance. Include other projects against shared balances only. Use the smallest remaining amount and never treat negative headroom as permission to spend.
- Require a complete list of possible paid steps and a maximum cost for each, including bounded repeat attempts and any automatic reviews, probes and evaluations. Require separate confirmation of sufficient runner allowance if the proposal uses hosted jobs. Stop on missing or unbounded costs, incomplete coverage or unknown required allowance.
- Sum the worst-case step costs including all attempts. Report a fit only when every required check passes and the sum is at most the available amount. An exact fit qualifies; even one unit over must stop. Show the maximum total cost, available amount and a clear reason for stopping. Mark unknown amounts as unknown, not zero. Refuse malformed input without copying it. Do not include private identifiers, submitted text or provider details in output or logs.
- Make no network calls, writes, reservations or changes to existing spending, approval or release rules. Clearly distinguish a point-in-time estimate based on supplied evidence from authorization or protection against concurrent spending.
