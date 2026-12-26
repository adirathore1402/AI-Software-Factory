# SPEC-022-r2

## Product ask

Upgrade the PR Approver to GPT-6.3 Astra for stronger reviews. Keep the other agents, independent approval rules and budget protections unchanged, and show the cost of the new model.

## Acceptance criteria

- Configure GPT-6.3 Astra Global Standard with high reasoning for the Approver only. Keep the Developer on GPT-6.2 Sol and the other four agents on GPT-6 Luna. Document the model selection and how to check it before release.
- Estimate each model's cost separately per call and per run. For Astra use $8, $0.40 and $40 per million ordinary input, cached input and output tokens for short context and $16, $0.80 and $60 for long context. Recognize both the model name and its December 11, 2026 version. Preserve existing estimates and keep unknown costs unknown.
- Limit each Approver request to 8192 output tokens and no automatic SDK retries. A missing model, incomplete answer or failed readiness check cannot grant approval or substitute another model. Keep other agents' request limits unchanged.
- Before releasing, test the proposed Approver on the nine existing synthetic review cases and report the decisions separately from simulated checks. Require all nine decisions to be correct. Preserve the current response formats, existing rejection history, independent review, test and discussion gates, release checks, permissions, budgets and alerts.
