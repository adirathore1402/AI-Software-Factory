# SPEC-022-r2

## Product ask

Switch only the PR Approver to GPT-6.3 Astra with high reasoning. Cap its output at 8192 tokens per request, disable automatic SDK retries for it and include Astra in the existing cost estimates.

## Acceptance criteria

- The Approver uses GPT-6.3 Astra Global Standard with high reasoning. The Developer stays on GPT-6.2 Sol. The other four agents stay on GPT-6 Luna.
- Show both short and long USD estimates for each priced call regardless of token count. Sum them separately per model for the run. For gpt-6.3-astra and gpt-6.3-astra-2026-12-11 use the same Astra rates per million tokens: ordinary input $8 short and $16 long, cached input $0.40 short and $0.80 long, output $40 short and $60 long. Count cached input only once. For 100,000 ordinary input tokens alone show $0.80 short and $1.60 long. Preserve Sol and Luna pricing. Report unpriced calls as unknown and count them separately, never as zero-cost calls.
- Limit each Approver request to 8192 output tokens with no automatic SDK retries. Never approve from an incomplete reply or fall back to another model. Keep the other agents' request limits unchanged.
- Before merging the upgrade, report the proposed Approver's live decisions for cases A through I in factory/reviewer-cases-v2.json at commit 13fed7ea81fd1fcd3fdc21340091826e59451721 separately from simulated tests. Show the model only the review inputs. Require all nine decisions to match the frozen scoring key. This one-time comparison grades decisions, not comment wording.
- Document the model selection. Keep the existing independent approval, prior rejection, test, discussion and model readiness checks, response formats, permissions, budgets and alerts.
