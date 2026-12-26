# SPEC-056-r1

## Product ask

Before a PR opens, give the Developer a private, numbered correction list from the Reviewer and stop the attempt if the feedback is missing or cites the wrong code.

## Acceptance criteria

- For changes the Developer can fix, send the decision and blocker count, then one finding per cause in order of impact. Include each affected file and line with a short matching expression where safe. For missing work cite the relevant request line instead.
- Describe the expected and predicted outcomes, cause, impact, correction and how to verify it. For weak tests show the wrong result they would allow. Recheck the updated proposal on the next attempt.
- Accept approval only without blockers. Stop on rejection, missing evidence, malformed replies or incorrect citations. Do not log private findings or test output. Keep the existing limits on retries, separate PR approval and read-only question mode.
