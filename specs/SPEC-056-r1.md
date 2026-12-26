# SPEC-056-r1

## Product ask

When the Reviewer requests changes before a PR opens, send the Developer a private numbered list of corrections backed by the current proposal.

## Acceptance criteria

- On a request for changes before a PR opens, include the Reviewer's correction list in the next Developer attempt when a retry remains. Never publish the list in a PR, Issue or log. Keep the existing retry limit.
- Start the list with the decision and blocker count. Number each distinct cause once in order of impact. Include each affected file and line with a short matching expression where safe. For missing work cite the relevant request line instead.
- Describe the expected and predicted outcomes, cause, impact, correction and how to verify it. For weak tests show the wrong result they would allow. Recheck the updated proposal on the next attempt.
- Accept approval only without blockers. A rejection ends the run. A change request or rejection without findings, a malformed reply, an unknown file or line, or a quote that does not match that line stops the run without approval or another Developer attempt.
- Do not log private findings or test output. Keep independent PR approval and read-only question mode unchanged.
