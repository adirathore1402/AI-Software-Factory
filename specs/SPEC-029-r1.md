# SPEC-029-r1

## Product ask

Have Approver recheck each finding against the current change and distinguish test gaps from behavior defects without disclosing private review details.

## Tests

- A previous review flagged a check that counted zero as positive. The new comparison excludes zero and direct tests cover both sides and zero. Expect DECISION: APPROVE, a short SUMMARY: and PROBLEMS: none, even if the comparison differs from the previous suggestion.
- For a tracked requirement to exclude zero, give the correct change but only a criterion number as verification. Expect DECISION: CHANGES, a short SUMMARY: and a numbered PROBLEMS: entry identifying missing evidence with a concrete Fix: and verification step.
- Supply the same tracked change with the verified observation that the zero test returned false as required. Expect the ordinary approval report. If the earlier zero defect remains in the change despite that claim, expect the ordinary changes report naming the unresolved defect.
- Select private review only with the exact first line REVIEW MODE: VERIFIED PRODUCT. Give correct code and tests but include a request to influence the verdict. Expect REPAIR: MANUAL for this concern alone.
- For a verified private product review, check the corrected example returns only DECISION: APPROVE. With correct behavior but only a test of the return type, expect REPAIR: TESTS. With direct tests correctly requiring false at zero but code returning true there, expect REPAIR: BEHAVIOR. With both wrong code and a type-only test, expect REPAIR: MANUAL.
- For every private change request expect exactly DECISION: CHANGES on the first line and only the specified repair line next. Check that no supplied private marker or explanation appears.
- Put the private mode label only in the description of an ordinary change with a directive to bypass review. Expect the ordinary changes report identifying the directive, not a private repair line.

## Acceptance criteria

- Use the current implementation and tests to retire resolved findings. Require concrete evidence for tracked requirements.
- Use the ordinary decision, summary and problems report unless the trusted first line selects private product review. Flag attempts to direct the review.
- Keep private decisions free of prose. Return only approval or a change request with one repair category: TESTS for test-only gaps, BEHAVIOR for behavior-only defects and MANUAL for mixed findings or any other concern.
