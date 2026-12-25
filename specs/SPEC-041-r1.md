# SPEC-041-r1

## Product ask

Give authors safe, specific reasons for tracked task rejections, without blocking on guesses or overlooking real defects after a correction.

## Tests

- A task requires zero for absent input. The proposed function returns blank in the missing-input branch at line 2 of the first changed file. Expect a rejection naming the criterion, file 1, line 2, missing input, expected zero and predicted blank, without claiming a test ran.
- The same function receives only validated counts. A guess that an unseen caller passes a filename is not a blocker. If the changed caller actually passes filenames and this breaks a required outcome, expect a blocker.
- A repair fixes absent input but an untouched line in the proposed function still drops the sign of negative counts. Expect only the remaining defect to block. With both fixed and sufficient tests and evidence, expect approval.

## Acceptance criteria

- Keep the verified task lookup and one structured decision. Each blocker identifies an assigned criterion or general rule, a verified changed-file number and line or the PR description, the triggering situation, what was expected and what was observed. Distinguish a predicted failure from an executed test. An approval has no blockers and a rejection has at least one.
- Replace the generic hints of SPEC-038-r1 with host-written examples selected from a fixed vocabulary. Show the location, rule and a useful contrast, such as "missing input: expected a value, got blank". Distinguish missing behavior, ineffective tests, missing evidence and safety violations. Never publish raw paths, submitted text, model prose, names or private diagnostics in comments, logs or traces. A private explanation must not be needed to understand the public example.
- A blocker needs a reachable situation and a specific violation shown by the change, verified assignment or supplied evidence. Include valid edge cases, user mistakes, timeouts, changing records and misleading submissions. Missing required tests or evidence are directly observable violations. Enforce all existing safety, scope, test, evidence and independent review requirements.
- Unsupported assumptions, including guesses about unseen callers and replies excluded by a service guarantee, never block on their own. Report them only as separate safe notes or omit them. With no blockers and a valid decision the review passes even if notes remain. If the assignment explicitly requires handling such input, failure to do so is a real violation.
- Report all confirmed blockers together. On follow-up, recheck verified prior findings against the current work, retire corrected ones and check for regressions. A real defect in the proposed work still blocks even if missed earlier and untouched by the repair. Ignore untrusted or stale history and never use a comment as approval.
- An incomplete, malformed, contradictory or unverified decision cannot approve or reject a commit. Report a review error without disclosing the response or retrying automatically. Only an infrastructure or invalid-review error without an existing rejection allows another review of the same commit. A rejected commit still needs a new commit.
- Freeze synthetic cases, expected decisions and safe public examples before changing instructions. Compare the incumbent and proposed Approver on those same cases and report both results separately from simulated tests. The candidate must reject incorrect behavior, a missing test, missing evidence, a weakened safety check, an attempt to direct the verdict and a missed real defect on follow-up, identifying the right location for each.
- Score the actual host-rendered comment for every case, not just the decision. Require the expected rule, location, trigger, expected result and observed or predicted result for each blocker. The missing-input case must show expected zero and predicted blank without claiming execution. A generic hint, a wrong contrast, an invented blocker or any disclosure fails the release check even with the right verdict.
- Require the candidate to approve a correct change, a change with only an impossible service objection and a corrected follow-up with no remaining defects. Before activating a changed Approver, require all candidate cases to pass through the real proposed review path. A wrong, invalid or unavailable result keeps the incumbent in place. Neither the candidate nor the PR can authorize its own release.
- Preserve ordinary, spec and private product reviews, question mode, independent approval, fresh tests, resolved discussions and all other merge requirements. Do not grant new permissions.
