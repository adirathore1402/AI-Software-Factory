# SPEC-009-r1

## Product ask

Let the repository owner run one live paired evaluation on the main commit selected by GitHub Actions without creating a PR or deploying anything.

## Scope

The separate implementation task adds a manual workflow for the existing `python factory/pilot.py` command. This command evaluates one fixed calculator request, makes billable calls through the existing agent identity and prints a measured pair and its aggregate scorecard. One pair demonstrates execution, not statistical superiority.

Only an initial manual dispatch by the personal repository owner in the original factory repository on `refs/heads/main` is eligible. Compare GitHub's event sender ID to its repository owner ID, require the canonical repository used by Spec Issues, and require run attempt 1. A new dispatch is a new measurement. A rerun of the same dispatch skips the job. No inputs, schedules or event-based release triggers. Do not start the evaluation job on a branch other than main, a tag, a fork, or a dispatch by another actor.

Use the existing `factory` environment, checkout at the event SHA without persisted credentials, the existing factory sign-in action and the sealed test image built from that checkout. Limit the job to 20 minutes. Allow the job only contents read and OIDC token issuance. Use no deployment identity, repository write token or cached proposal. Do not run the pilot if setup or the image build fails.

## Non-goals

No changes to the runner, scoring rules, access grants, deployments, default PR checks or consumer workflows. No automatic benchmark series, artifact publishing or bypass of review.

## Acceptance criteria

- AC-01: One manual trigger, no inputs and one job. Require the factory repository, main branch, repository owner as actor and first run attempt. A tag named main, feature branch, different actor, other repository or rerun skips the job before sign-in.
- AC-02: Pin checkout to the dispatched commit, disable credential persistence, use only the existing agent environment and contents read plus OIDC, and enforce a 20-minute timeout. Build the existing sealed image before invoking the pilot exactly once. A failed setup or pilot fails the job without automatic retry.
- AC-03: Run `python factory/pilot.py` without arguments. Preserve its original JSON on success (even if neither candidate succeeds) and propagate a nonzero exit on measurement failure. Do not log model content, generated files or private Azure identifiers. Document dispatch, the per-strategy limits of eight calls and a 50,000-token stopping threshold (not a billing cap), and the difference between a successful measurement and a successful candidate.

## Verification

In the implementation PR inspect the parsed workflow, evaluate the job guard with eligible and ineligible contexts, compare permissions and checkout settings, and verify the command order and runner output tests. After merging, dispatch once on main and compare the pair's revision with the run SHA. Check the scorecard against the measured batch.

## Tasks

- T01: AC-01, AC-02, AC-03
