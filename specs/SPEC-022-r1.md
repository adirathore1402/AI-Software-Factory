# SPEC-022-r1

## Product ask

Run the Developer and Approver on GPT-6.2 Sol for better code and reviews, keep every other agent on GPT-6 Luna, and show the estimated cost of each run for both models so I can stay within my monthly budget.

## Tests

- Run a small Issue through the factory. Expect the Developer and Approver to use GPT-6.2 Sol, and the Planner, Reviewer, Security Guard and Spec Validator to still use GPT-6 Luna.
- Check the cost recorded for a Developer step that used 1,000,000 input and 100,000 output tokens on short context. Expect $3.00 at Sol prices ($2 per million input tokens, $10 per million output tokens), not "unknown model".
- Check the cost recorded for a Planner step that used 1,000,000 input and 100,000 output tokens on short context. Expect $0.15 at Luna prices ($0.10 per million input tokens, $0.50 per million output tokens), the same as before this change.
- Check the cost of a whole run where the Developer and Planner steps above both ran. Expect a Sol estimate of $3.00 and a Luna estimate of $0.15.
- Compare the monthly budget amount and its alert thresholds before and after the change. Expect them to be identical.
- Make GPT-6.2 Sol unavailable and run an Issue. Expect the run to stop with a clear message naming the missing model, without switching to another model.

## Acceptance criteria

- The Developer and Approver use GPT-6.2 Sol; all other agents keep using GPT-6 Luna.
- Every run shows an estimated cost for each model it used: GPT-6.2 Sol at $2 input and $10 output per million tokens, GPT-6 Luna at $0.10 input and $0.50 output per million tokens (short context).
- If a configured model is unavailable, the run stops with a clear message and never silently falls back to a different model.
- The existing monthly budget and its alerts stay unchanged.