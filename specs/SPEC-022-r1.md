# SPEC-022-r1

## Product ask

Run the Developer and Approver on GPT-6.2 Sol for better code and reviews, keep every other agent on GPT-6 Luna, and show the estimated cost of each run for both models so I can stay within my monthly budget.

## Tests

- Run a small Issue through the factory. Expect the Developer and Approver to use GPT-6.2 Sol, and the Planner, Reviewer, Security Guard and Spec Validator to still use GPT-6 Luna.
- Check the cost recorded for a Developer step. Expect an estimate at Sol prices ($2 per million input tokens, $10 per million output tokens), not "unknown model".
- Check the cost recorded for a Planner step. Expect the same Luna estimate as before this change.
- Check the cost of a whole run that used both models. Expect one estimate for Sol and one for Luna, each matching its own price.
- Compare the monthly budget amount and its alert thresholds before and after the change. Expect them to be identical.
- Make GPT-6.2 Sol unavailable and run an Issue. Expect the run to stop with a clear message naming the missing model, without switching to another model.

## Acceptance criteria

- The Developer and Approver use GPT-6.2 Sol; all other agents keep using GPT-6 Luna.
- Every run shows an estimated cost for each model it used, based on that model's published price.
- If a configured model is unavailable, the run stops with a clear message and never silently falls back to a different model.
- The existing monthly budget and its alerts stay unchanged.