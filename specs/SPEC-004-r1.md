# SPEC-004-r1

## Product ask

When an agent call has no cost estimate, tell the maintainer why without revealing the model deployment or the request.

## Scope

The existing trace can report token counts and still show `estimated_usd: null`. A maintainer needs to distinguish an unsupported price from an incomplete token report. This specification defines the output for a separate implementation task after the specification merges.

An agent call is a child span, including one that fails before a response arrives. Evaluate these conditions in order and use only the first applicable reason:

1. `no_response`: the call did not reach response usage recording.
2. `unknown_model`: a response arrived but did not match the existing Luna rate card.
3. `missing_usage`: input, output or total count is unavailable.
4. `missing_cache_read`: the cached input count is unavailable.
5. `missing_cache_write`: the cache write count is unavailable.
6. `inconsistent_usage`: the total differs from input plus output or cached input exceeds input.
7. `cache_write`: cache writes are positive and not priced by the existing rate card.

Only nonnegative integer counts are available. A boolean is not a count. Zero is a valid count.

## Non-goals

No price changes, guessing missing values, billing queries, external export or extra model calls.

## Acceptance criteria

- AC-01: Each unpriced child span has `estimated_usd: null` and a `cost_reason` string from the ordered list above. Report exactly one reason even when multiple conditions apply.
- AC-02: Priced calls retain the existing short and long estimates and omit `cost_reason`. The session parent has neither cost field.
- AC-03: The diagnostic adds no raw model names, deployment identifiers, exception details, prompts or replies to the trace. A call that raises before returning a response still emits its failure span and propagates the exception.

## Verification

In the implementation PR, exercise all seven reasons and overlap cases using controlled responses. Compare the two prices for 1,000 input, 400 cached, 100 output and zero writes with the existing fixture. Parse the child and parent JSON for success and failure. Use distinct private test strings and verify they are absent from the output.

## Tasks

- T01: AC-01, AC-02, AC-03
