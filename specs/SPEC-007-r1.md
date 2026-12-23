# SPEC-007-r1

## Product ask

Let the owner compare delivery, correctness, time and cost for one coding agent and the factory team on the same task using acceptance tests withheld until grading.

## Scope

This specification defines two implementation tasks for a one-pair pilot, not a performance benchmark. The request for both strategies is to add `clamp(value, lower, upper)` to the existing calculator, returning the nearest boundary outside the inclusive interval and the original value inside it. Inputs are integers. Raise ValueError for inverted bounds. Preserve existing behavior and add tests.

Each attempt starts from the same checkout's product source and original tests. The single strategy uses the existing Developer once with the request and starting files, without a generated plan or reviewer. Retain both Security Guard checks and deterministic file, secret and source checks. The team uses the existing guarded plan, build, test, retry and review path. Calls to all roles count, including the guards. Delivery means at least one production source file changed, the candidate test suite passed and the strategy's gates passed. No proposed files are saved to the checkout.

For delivered work, grade only the proposed production source overlaid on the original source. Run the original unmodified test suite and separate evaluator-owned acceptance tests in independent sealed containers. Do not include proposed tests in either grading run. Only the new acceptance tests are held out of generation. Original regression tests remain visible as starting files. Neither grading run supplies feedback. A failure in grading does not undo delivery.

Use a scoring limit of 50000 input plus output tokens per strategy. Stop before another model request once that amount is reached or eight logical requests are made. A final response may exceed the token limit; count it in full. These are call and scoring controls, not a billing guarantee. Count each agent call with a positive retry index as one retry. Measure elapsed milliseconds through grading, excluding runner setup. Keep both prices unknown for an attempt if any call lacks an estimate.

The pilot runs single first and team second, each with a fresh agent session. A model refusal means a returned blocking decision with usage. An exception without usage is an incomplete measurement, not a zero-token failure. A test assertion failure, collection failure or candidate timeout is a failed check. Failure to start the container or contact the model invalidates the entire measurement. The measured pair uses task ID `clamp`, budget 50000 and the event commit as its revision. Print one JSON object with `batch` (the SPEC-006-r2 input) and `scorecard` (its output). On measurement failure exit nonzero with `Evaluation unavailable` instead.

For example, a final team approval on call eight at 50001 tokens is delivered if source changed and tests passed, but cannot score a success under SPEC-006-r2. If another call would be required after call eight, stop that attempt as undelivered. If both attempts are refused with complete counts, still show both failures. A new manual dispatch always starts a new independent pair; a job rerun does not start a second pair.

## Non-goals

No scheduled runs, custom prompts, generated PRs, deployments, edits to existing product behavior, new Azure resources, ranking claims or automatic expansion beyond one pair.

## Acceptance criteria

- AC-01: Run one guarded Developer attempt and one ordinary team attempt from identical starting files and request. Enforce the eight-call and 50000-token limits per strategy before each new call. Include every observed token, retry and elapsed time. No proposal is written back to the project.
- AC-02: Grade delivered source with both untouched regression tests and independent clamp cases for inside, below, above, equal bounds and inverted bounds. Show that replacing proposed tests cannot hide a wrong answer or regression. Never send the held-out tests or either grading result to the models. Refuse to start without a configured sealed test image.
- AC-03: Produce a SPEC-006-r2 measured pair for the checkout revision and its aggregate scorecard. A refusal, blocked next call or failed strategy gate counts as undelivered with both checks false. Unknown pricing stays null. Missing input or output token counts, model transport errors or grading infrastructure failure stop the pilot with no score. Never print model content, code, test output or raw exception details.
- AC-04: Only an owner-initiated manual main run in the factory repository may start the evaluation job. Use the existing agent environment, read-only repository access and OIDC. No user-supplied code or task inputs. Pin checkout to the event revision, build the existing sealed image, limit the job to 20 minutes and run one pair. No repository writes or deployment authority.

## Verification

For T01 use controlled model replies, a fake clock or elapsed time checks and test doubles for sealed execution. Verify both strategies, independent test inputs, rejected work, stop limits, price propagation and absence of private test strings. Exercise the evaluator's cases against known correct and broken trusted examples. For T02 compare the parsed workflow against the required restrictions before merge. After merge dispatch once on main and check the measured output against the workflow revision. A completed one-pair run demonstrates the pipeline, not a reliable advantage for either strategy.

## Tasks

- T01: AC-01, AC-02, AC-03
- T02: AC-04
