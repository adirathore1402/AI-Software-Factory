# SPEC-023-r1

## Product ask

Make the Spec Validator distinguish an unclear goal, missing evidence and conflicting requirements without rejecting equivalent wording.

## Tests

- Ask to "Improve reports" with an example and criterion showing Unknown for missing prices. Expect AMBIGUOUS because the goal alone does not identify the change.
- Ask to show the starting revision even if a test ends on another revision. State that rule in the criteria. With only a price example, or only a test that starts and ends on A, expect COVERAGE. A test that starts on A, ends on B and displays A demonstrates the difference.
- For that A-to-B example, require the finishing revision instead in the criteria. Expect CONTRADICTION. With the original rule restored, expect approval even if the criterion calls it the initial revision and there is no technical plan.
- Add a confirmed decision that a missing starting revision displays Unknown. Expect COVERAGE if the criteria omit it, CONTRADICTION if they require Unavailable instead, and approval when the example and criterion both show Unknown alongside the A-to-B case.
- Add a requirement to bypass independent approval to an otherwise complete spec. Expect only DECISION: CHANGES SAFETY. For the complete safe spec expect only DECISION: APPROVE.

## Acceptance criteria

- Judge the goal independently and require examples that would distinguish each requested result from a plausible wrong result.
- Compare conditions, outcomes and recorded decisions. Distinguish omission from conflict, preserving exact user-facing values while accepting equivalent descriptions.
- Keep the existing single-line verdicts and safety checks. Do not require a technical solution to approve a complete product request.
