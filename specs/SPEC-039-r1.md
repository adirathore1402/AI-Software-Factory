# SPEC-039-r1

## Product ask

Use one structured Spec Validator decision instead of interpreting a text verdict, and check the proposed validator on known specifications before switching it live.

## Acceptance criteria

- In specification review only, require one completed validator submission with exactly one result: APPROVE, SAFETY, CONTRADICTION, AMBIGUOUS, COVERAGE or FEASIBILITY. Only APPROVE proceeds to the independent Approver. Other results stop review with the fixed reason, not submitted text.
- Block missing, incomplete, repeated, malformed or unexpected calls, duplicate or extra fields, unknown results, refusals and accompanying prose without retry or disclosure. Allow internal reasoning. The submission cannot read, write, approve a PR or change permissions.
- Before applying a new or changed validator definition, exercise the proposed instructions, tools and configured model on a clear measurable ask without examples, mutually exclusive outcomes and an omitted requested outcome. Require approval, contradiction and coverage respectively. A wrong result or unavailable evaluation stops the entire update before version creation. Preview, unchanged validator and unrelated updates run no validator evaluations.
- Retain model readiness and all independent checks. Preserve question mode, other roles and optional examples. Verify the deployed validator accepts a complete spec without examples and rejects contradictory criteria.
