# SPEC-022-r2

## Product ask

Use GPT-6.3 Astra for the Approver, bound its requests and include its estimated costs in the existing reports.

## Acceptance criteria

- The Approver uses GPT-6.3 Astra Global Standard with high reasoning. The Developer stays on GPT-6.2 Sol. The other four agents stay on GPT-6 Luna.
- For each priced call show the estimated cost and add it to the run total for that model. Price both gpt-6.3-astra and gpt-6.3-astra-2026-12-11 as Astra. Per million ordinary input, cached input and output tokens respectively, use $8, $0.40 and $40 for short context and $16, $0.80 and $60 for long context. Keep the existing Sol and Luna prices and report unknown costs as unknown.
- Limit each Approver request to 8192 output tokens with no automatic SDK retries. Never approve from an incomplete reply or fall back to another model. Keep the other agents' request limits unchanged.
- As evidence for this upgrade, report the proposed Approver's actual decisions on the nine previously frozen synthetic review cases separately from simulated tests. Require nine correct decisions before merging the upgrade.
- Document the model selection. Keep the existing independent approval, prior rejection, test, discussion and model readiness checks, response formats, permissions, budgets and alerts.
