# SPEC-039-r2

## Product ask

Require one structured Spec Validator decision, evaluate proposed changes before switching versions, and fail the release if the deployed validator does not pass its live checks.

## Acceptance criteria

- In specification review only, require one completed validator submission with exactly one result: APPROVE, SAFETY, CONTRADICTION, AMBIGUOUS, COVERAGE or FEASIBILITY. Only APPROVE proceeds to the independent Approver. Other results stop review with the fixed reason, not submitted text.
- Block missing, incomplete, repeated, malformed or unexpected calls, duplicate or extra fields, unknown results, refusals and accompanying prose without retry or disclosure. Allow internal reasoning. The submission cannot read, write, approve a PR or change permissions.
- Before applying a new or changed validator definition, exercise the proposed instructions, tools and configured model on a clear measurable ask without examples, mutually exclusive outcomes and an omitted requested outcome. Require approval, contradiction and coverage respectively. A wrong result or unavailable evaluation stops the entire update before version creation. Preview, unchanged validator and unrelated updates run no validator evaluations.
- Keep model readiness, independent checks, question mode, other roles and optional examples. Before merge, demonstrate proposed evaluation results and test the release checks with simulated endpoint responses, including a failure after creation. A PR cannot deploy a version.
- Only after merge, when the trusted release creates a validator version, automatically check the deployed endpoint without overriding its instructions or tools. Require structured APPROVE for the complete example-free spec and CONTRADICTION for conflicting criteria. Report both verified outcomes on success. A wrong, malformed or unavailable response fails the release explicitly after creation without claiming rollback. These live results belong to the release, not the pre-merge PR.
