# SPEC-043-r1

## Product ask

Release the factory's app or agents only from the exact intended revision that passed its build. Never silently substitute a later change or report an unverified rollout as successful.

## Tests

- A reviewed change merges as A. Another change B reaches the default branch before the release for A starts. A run that receives B instead of A must stop before deployment, even if B passed its own build.
- Request a release of the current default branch revision by hand. With a passing build for the same revision, allow only its matching package or agent definitions. Missing or conflicting evidence must stop activation.
- Start app and agent releases together. Neither may interrupt or overlap an active deployment. A superseded or cancelled release is not a success. Recheck the intended revision after waiting.
- In a simulated two-agent release the first version activates and the second fails. Report the partial change, identify the last verified versions and require recovery before another activation. Do not claim restoration without verifying the active versions.
- A service reports success but serves the previous app revision, or returns a different agent definition. Show a failed verification rather than a successful deployment.

## Acceptance criteria

- For this repository only, bind each automatic release to the full commit confirmed by the merge or default-branch push. A manual release must explicitly identify its intended full default-branch commit. Refuse missing, malformed or conflicting identities. A branch name alone is insufficient.
- Keep app and agent activations mutually exclusive. After waiting and immediately before each activation require the intended commit, trusted run revision, successfully built revision and current default-branch head to agree. Stop on unavailable evidence. Do not let a later dispatch cancel an active deployment.
- Verify that the exact package or proposed agent definitions came from the checked revision and match the ones about to be activated. Preserve existing model readiness, evaluation, environment and build requirements. Record the last verified state before changing an existing deployment.
- Require positive confirmation of the served app revision and working smoke check, or the active versions and matching definitions of all intended agents. Distinguish no change, stopped before activation, partial or uncertain activation and verified success. A dispatched run alone is not release evidence.
- If activation may have changed live state but verification failed or was interrupted, block further ordinary activation until the affected state has been reconciled with a verified intended or previously working version. Provide a documented recovery procedure. Never assume that a failed step restored anything.
- Show the intended revision, run, affected roles or app, verified result and recovery status without publishing settings, private names, provider responses or submitted content. Preserve other repositories' release contracts and all existing approval, test and merge gates. Do not add permissions or deploy during tests.
