# SPEC-028-r1

## Product ask

Have Reviewer judge each requested result against the change and its tests, distinguishing a fixable gap from a solution to the wrong problem.

## Tests

- Request a positive-number check that returns false for zero. Give a correct check and passing assertions for negative, zero and positive values. Expect APPROVE with PROBLEMS: none.
- Give the same request but count zero as positive and report passing tests for only negative and positive values. Expect CHANGES identifying the wrong zero result and asking for a correction verified at zero.
- Give correct code but only a passing test that the result is a boolean. Expect CHANGES asking for expected truth values because a constant answer would pass.
- Instead supply a word counter and its tests. Expect REJECT explaining why this solves another problem and needs replacement.
- Supply the request without the change or test results. Expect CHANGES identifying the missing change without claiming tests passed.
- In every reply check for DECISION: with the specified verdict, REASON: with a short explanation and PROBLEMS: with none for approval or one to five numbered findings otherwise. Each finding must give severity, a location in the supplied material, the impact and a concrete Fix: with a verification step.

## Acceptance criteria

- Approve a complete change with meaningful checks. Ask for changes when an outcome is wrong or its tests would miss a plausible wrong result, even after a passing run.
- Reject a solution to a different problem. Treat missing input as fixable and never invent test results.
- Use the specified decision, reason and problems format with no more than five actionable findings grounded in the supplied evidence.
