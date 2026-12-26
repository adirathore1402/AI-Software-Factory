# SPEC-056-r1

## Product ask

When the Reviewer asks for code changes, show the Developer exactly which lines are wrong, why they are wrong and how to verify each fix in the next attempt.

## Tests

- A test on line 12 checks only the type of the result. The next Developer attempt identifies the test file and line 12, explains which wrong value passes and asks for a check of the expected value. The correction does not appear in the run log.
- A review cites line 12 of a file with only 10 lines. The run stops without approving the proposal or asking the Developer to change it.

## Acceptance criteria

- On a request for changes before a PR opens, include the Reviewer's correction list in the next Developer attempt when a retry remains. Never publish the list in a PR, Issue or log. Keep the existing retry limit.
- Start the list with the decision and blocker count. Number each distinct cause once in order of impact. Include each affected file and line with a short matching expression where safe. For missing work cite the relevant request line instead.
- For each finding explain what should happen, why the code would do something else, who or what is affected, what to correct and which check would prove the correction. For weak tests show the wrong result they would allow. Recheck the updated proposal on the next attempt.
- Accept approval only without blockers. A rejection ends the run. A change request or rejection without findings, a malformed reply, an unknown file or line, or a quote that does not match that line stops the run without approval or another Developer attempt.
- Do not log private findings or test output. Keep independent PR approval and read-only question mode unchanged.
