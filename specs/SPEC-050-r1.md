# SPEC-050-r1

## Product ask

Let me replay a factory release offline and tell whether another activation must wait for recovery, even if the previous run stopped without a reply.

## Tests

- A run stops before attempting any change. Report a stop, not a deployment. If the complete current state was checked and already matched the requested state, report no change instead.
- A two-role update verifies the first role and loses the reply for the second. Report the partial update, keep the second role uncertain and block both app and agent activation. An acknowledgement alone must not lift the block.
- An interrupted app update later settles. A healthy app from a different release, a failed smoke check or evidence for a different operation must keep the block. Confirm the exact healthy predecessor and expect recovery, not a successful promotion.
- Replay the same confirmed recovery twice. The second observation must not create another activation or change the outcome.

## Acceptance criteria

- Evaluate supplied release records offline for one factory app or agent run. Distinguish verified no change, stopped before attempting a change, partial change, uncertain change and fully verified activation. Show verified and unresolved targets separately. A dispatch, acknowledgement or completed workflow alone is not verification.
- Require the last verified state, intended state, affected targets and operation identity before an attempted change. Missing, conflicting or incomplete records must not permit a new activation. Keep both kinds of activation blocked while a change is partial, pending or uncertain.
- Resolve an interrupted change only with evidence that the same operation has settled and the entire observed state matches the verified predecessor or the intended release. Require the exact app deployment, package, served revision and passing smoke check, or all expected agent versions and definitions. A mixture of the two states cannot resolve the block.
- Distinguish a verified restoration from a verified intended release. Replaying the same evidence must return the same result and next action. No replay may itself start a release.
- Document and test the outcomes using simulated records only. Show safe run and revision references, affected targets, verification and recovery status without echoing private input. Do not contact services, modify workflows or live state, or grant deployment permission.
