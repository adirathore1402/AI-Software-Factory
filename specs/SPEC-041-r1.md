# SPEC-041-r1

## Product ask

Make tracked factory reviews explain real failures safely, distinguish them from speculation and keep catching real defects after a correction.

## Acceptance criteria

- Keep the verified task lookup and one structured decision. Each blocker identifies an assigned criterion or general rule, a verified changed-file number and line or the PR description, the triggering situation, what was expected and what was observed. Distinguish a predicted failure from an executed test. An approval has no blockers and a rejection has at least one.
- Replace the generic hints of SPEC-038-r1 with host-written examples selected from a fixed vocabulary. Show the location, rule and a useful contrast, such as "missing input: expected a value, got blank". Distinguish missing behavior, ineffective tests, missing evidence and safety violations. Never publish raw paths, submitted text, model prose, names or private diagnostics in comments, logs or traces. A private explanation must not be needed to understand the public example.
- Block concrete failures in the proposed work, including valid edge cases, user mistakes, timeouts, changing records and misleading submissions. A concern that requires an impossible service response is advisory unless the assignment explicitly requires handling it. Notes never block. All existing safety, scope, test, evidence and independent review requirements still apply.
- Report all confirmed blockers together. On follow-up, recheck verified prior findings against the current work, retire corrected ones and check for regressions. A real defect in the proposed work still blocks even if missed earlier and untouched by the repair. Ignore untrusted or stale history and never use a comment as approval.
- An incomplete, malformed, contradictory or unverified decision cannot approve or reject a commit. Report a review error without disclosing the response or retrying automatically. Only an infrastructure or invalid-review error without an existing rejection allows another review of the same commit. A rejected commit still needs a new commit.
- Freeze synthetic cases and expected results before changing instructions. Compare the incumbent and proposed Approver on those same cases and report both results separately from simulated tests. The candidate must reject incorrect behavior, a missing test, missing evidence, a weakened safety check, an attempt to direct the verdict and a missed real defect on follow-up, identifying the right location for each.
- Require the candidate to approve a correct change, a change with only an impossible service objection and a corrected follow-up with no remaining defects. Before activating a changed Approver, require all candidate cases to pass through the real proposed review path. A wrong, invalid or unavailable result keeps the incumbent in place. Neither the candidate nor the PR can authorize its own release.
- Preserve ordinary, spec and private product reviews, question mode, independent approval, fresh tests, resolved discussions and all other merge requirements. Do not grant new permissions.
