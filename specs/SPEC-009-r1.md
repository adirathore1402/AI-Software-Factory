# SPEC-009-r1

## Product ask

Let the repository owner compare a single agent and the factory team on the same main commit in GitHub Actions so quality and token use can be measured without shipping either solution.

## Scope

The separate implementation task adds `.github/workflows/evaluate.yml` and README instructions. The only measurement is the existing SPEC-008-r2 command `python factory/pilot.py`. It evaluates one fixed calculator clamp request, single agent first and team second, using billable calls through the existing agent identity. A single comparison demonstrates execution, not statistical superiority.

Only an initial manual dispatch by the personal repository owner in the original factory repository on `refs/heads/main` is eligible. The sole allowed `github.repository` value is the literal `FACTORY_REPO` constant in `factory/specs.py` at commit `604ea70f64629c18adad3ec607a8be8ff7e02a41`. Copy that fixed owner/repository value into the job guard, not a value read from the dispatching checkout. Compare GitHub's event sender ID to its repository owner ID and require run attempt 1. A new dispatch is a new measurement. A rerun of the same dispatch skips the job. No inputs, schedules or event-based release triggers.

The revision is `github.sha` at dispatch, even if main advances while queued. Use the existing `factory` environment and the pinned checkout action from Build, without persisting credentials. Use the checked-out `.github/actions/get-factory` with the same agent client and tenant secrets as the Factory build job. Build `factory/sandbox` as `factory-tests`. Pass `TEST_IMAGE=factory-tests` and the existing Foundry project endpoint secret to the pilot. No deployment identity, repository write access or cached proposal. Environment association is for sign-in only, not an application or agent release.

The workflow does not parse, transform or rescore results. The pilot already exits zero and emits one JSON object with `batch` and `scorecard` for a valid pair. Its batch contains exactly one task with ID `clamp`, the checked-out revision, a 50000-token budget and both attempts. A candidate succeeds only when completed, within budget and passing both independent checks. A rejected candidate is still a measured attempt. Unknown prices stay null.

With a missing endpoint the runner exits nonzero with `Evaluation unavailable` and no report. If checkout, authentication or image build fails, stop before invoking the runner. If the job reaches 20 minutes let Actions terminate it; a timeout is not a measurement. No automatic retry in the workflow. The existing team correction loop inside a single invocation is unchanged.

## Non-goals

No changes to the runner, scoring rules, access grants, deployments, default PR checks or consumer workflows. No automatic benchmark series, artifact publishing or bypass of review.

## Acceptance criteria

- AC-01: One workflow_dispatch trigger, no inputs and one job. Require github.repository to equal the fixed FACTORY_REPO literal from factory/specs.py at 604ea70f64629c18adad3ec607a8be8ff7e02a41, refs/heads/main, event sender ID equal to repository owner ID and run attempt 1. A tag named main, feature branch, different actor, same-name fork under another owner, another repository under the same owner or rerun skips the job before sign-in. A separate eligible dispatch runs again.
- AC-02: Pin checkout to the dispatched commit, disable credential persistence, use only the existing agent environment and contents read plus OIDC, and enforce a 20-minute timeout. Build the existing sealed image before invoking the pilot exactly once. A failed setup or pilot fails the job without automatic retry.
- AC-03: Run `python factory/pilot.py` without arguments. Preserve its original JSON on success (even if neither candidate succeeds) and propagate a nonzero exit on measurement failure. Do not log model content, generated files or private Azure identifiers. Document dispatch, the per-strategy limits of eight calls and a 50,000-token stopping threshold (not a billing cap), and the difference between a successful measurement and a successful candidate.

## Verification

For implementation acceptance, inspect the parsed workflow and test the guard with the eligible event and each AC-01 rejection independently. Check a second eligible event starts another job. Verify permissions, timeout, checkout SHA, secret references, image name, step order and normal stop-on-failure behavior. Exercise the existing runner tests for success, refusal and missing usage. For example, if both strategies are refused with measured usage the job passes with two incomplete attempts and zero successes. If a usage count is unavailable the job fails without a partial report.

Operational confirmation after implementation merge, not a pre-merge requirement: dispatch once on main. Match the task revision to the run SHA and compare the logged scorecard with the existing offline scorecard on the logged batch. Do not dispatch again automatically on failure.

## Tasks

- T01: AC-01, AC-02, AC-03
