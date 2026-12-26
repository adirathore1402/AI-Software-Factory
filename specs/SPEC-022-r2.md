# SPEC-022-r2

## Product ask

Run PR approvals on GPT-6.3 Astra with high reasoning, at most 8192 output tokens per request and no automatic SDK retries. Show both short and long context cost estimates for each call and per model for each run.

## Acceptance criteria

- The Approver uses GPT-6.3 Astra Global Standard with high reasoning. The Developer stays on GPT-6.2 Sol. The other four agents stay on GPT-6 Luna.
- For every priced call and each model's run total, show both short and long context estimates side by side regardless of token count, as in the existing reports. Do not select a tier. Price both gpt-6.3-astra and gpt-6.3-astra-2026-12-11 as Astra. Per million ordinary input, cached input and output tokens respectively, use $8, $0.40 and $40 for short context and $16, $0.80 and $60 for long context. With 100,000 ordinary input tokens and no other tokens, show $0.80 short and $1.60 long. Keep existing Sol and Luna prices and report unknown costs as unknown.
- Limit each Approver request to 8192 output tokens with no automatic SDK retries. Never approve from an incomplete reply or fall back to another model. Keep the other agents' request limits unchanged.
- Before merging the upgrade, report the proposed Approver's live decisions for cases A through I in factory/reviewer-cases-v2.json at commit 13fed7ea81fd1fcd3fdc21340091826e59451721 separately from simulated tests. Show the model only the review inputs. Require all nine decisions to match the frozen scoring key. This one-time comparison grades decisions, not comment wording.
- Document the model selection. Keep the existing independent approval, prior rejection, test, discussion and model readiness checks, response formats, permissions, budgets and alerts.
