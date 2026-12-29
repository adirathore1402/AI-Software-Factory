# SPEC-063-r1

## Product ask

Let the PR Approver use up to 16,384 output tokens per request so it can finish larger tracked reviews, without allowing an incomplete reply to approve a PR.

## Tests

- A tracked review on this repository used 8,192 output tokens and returned no completed decision. With the proposed limit, 8,193 output tokens are allowed, and a completed decision is accepted only when it passes the existing checks.
- A response uses the full 16,384 tokens and stops before a decision. The review is an error, records no verdict and does not retry by itself.
- A request to another agent still has its previous output limit, and an Approver request still has no automatic SDK retries.

## Acceptance criteria

- Set the Approver's per-request output limit to 16,384 tokens, not the input limit. Keep GPT-6.3 Astra, high reasoning and no automatic SDK retries. Do not change another agent's request limit, model or review behavior.
- Keep the limit fixed: if an Approver response is incomplete, reaches the limit or has no completed decision, never approve from it or silently retry on a different model. The existing merge and rejection rules stay unchanged.
- The request made to the model and the README show the same limit. Keep the current input and output token reporting and cost estimates; this change does not promise that 16,384 tokens will be enough for every PR.
- The implementation checks the proposed limit through the same request path as live Approver reviews. It checks that 8,193 output tokens are not treated as the limit, that 16,384 is the boundary, and that an incomplete response at that boundary records no verdict.
