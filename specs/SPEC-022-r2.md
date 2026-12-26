# SPEC-022-r2

## Product ask

Switch only the PR Approver to GPT-6.3 Astra with high reasoning. Cap its output at 8192 tokens per request, disable automatic SDK retries for it and include Astra in the existing cost estimates.

## Tests

- The existing pay-per-token Astra deployment passed the readiness probe. With high reasoning and the current Approver instructions and tools, an evaluation without changing any live agent matched all nine frozen decisions in 18 requests. Verify the proposed agent has the same settings and report the comparison before merge. This is a one-time qualification, not a requirement for every future model response to be identical.
- A call with 100,000 ordinary input tokens and no other tokens shows $0.80 short and $1.60 long. Two such Astra calls in one run show a model total of $1.60 short and $3.20 long.

## Acceptance criteria

- The Approver uses GPT-6.3 Astra Global Standard with high reasoning. The Developer stays on GPT-6.2 Sol. The other four agents stay on GPT-6 Luna.
- Show both short and long USD estimates for each priced call regardless of token count. Sum them separately per model for the run. For gpt-6.3-astra and gpt-6.3-astra-2026-12-11 use the same Astra rates per million tokens: ordinary input $8 short and $16 long, cached input $0.40 short and $0.80 long, output $40 short and $60 long. Count cached input only once. For 100,000 ordinary input tokens alone show $0.80 short and $1.60 long. Preserve Sol and Luna pricing. Report unpriced calls as unknown and count them separately, never as zero-cost calls.
- Limit each Approver request to 8192 output tokens with no automatic SDK retries. Never approve from an incomplete reply or fall back to another model. Keep the other agents' request limits unchanged.
- Require evidence of nine correct decisions for the proposed settings before merge. Use the synthetic cases A through I from factory/reviewer-cases-v2.json at commit 13fed7ea81fd1fcd3fdc21340091826e59451721. Report actual model decisions separately from simulated tests. Compare against the scoring key outside the model. Do not grade comment wording or change the active agent during evaluation.
- Document the model selection. Keep the existing independent approval, prior rejection, test, discussion and model readiness checks, response formats, permissions, budgets and alerts.
