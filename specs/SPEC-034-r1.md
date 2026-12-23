# SPEC-034-r1

## Product ask

Keep working agents unchanged if any model needed by a proposed agent update cannot answer a small live request.

## Tests

- Change two agents using model A and add one using B. With both models replying READY, see one live check per model before any versions are created, followed by exactly those three updates.
- Let A reply READY and B be missing, denied or time out. In each case fail the release with zero new versions, including for A. Do not create a model or try a substitute.
- For an instruction-only change, let the same model return an empty, incomplete or unexpected answer. Each must stop the update. Include PrivateTrace in a provider error and in a wrong reply; neither may appear in output.
- Preview the same changes without applying, then apply a batch with no changes. Both runs must make zero readiness requests and create no versions.

## Acceptance criteria

- Before creating any new or changed agent version, obtain a completed READY answer to a small live request from each distinct configured model for those versions. Check each once, including for instruction-only updates. On success update only those agents.
- Missing access, missing models, timeouts, incomplete replies or wrong or empty answers fail the release before any agent changes. Report a readiness failure without provider details or response text. Never provision or substitute a model.
- Preview and unchanged runs neither probe models nor create versions.
