# SPEC-062-r1

## Product ask

When a tracked PR review cannot produce a decision, tell me which fixed check failed, without showing model output or changing the decision.

## Tests

- The Approver returns a completed submission whose findings cite a line not present in the current diff. The job says the location check failed, records no verdict and does not change the PR comment.
- The Approver finishes with no completed submission, or with an extra output beside it. The job distinguishes the two cases; it never prints the extra text.
- The Approver reaches its output limit before submission. The job says that the limit was reached; it does not call this an invalid finding or approve or reject the PR.

## Acceptance criteria

- For tracked factory reviews, show a fixed check name and a fixed reason in the job log when an Approver call fails or the host cannot accept its result. Distinguish an incomplete model response, an absent or extra call, an invalid submission shape, an invalid location, and conflicting decision or finding rules. Keep the stage that failed, such as reading the assignment or submitting the review.
- An incomplete response says whether the model reported its output limit; do not guess if it did not report a reason. If the response is complete but has no completed submission, report that separately from reaching the limit. If the host rejects a submitted value, say which fixed check failed; never print the submitted value or raw exception.
- Keep the same decision and error behavior: an invalid or incomplete review records no new PR comment, no approval and no rejection; it is a review error, not a change request. Keep the existing retry and same-commit rules and the other review modes unchanged.
- Use only fixed wording, stage names and check names in the job log and the error output. Never expose Issue or PR text, model prose, paths, code, line contents, private diagnostics or raw exceptions there. Existing usage telemetry is unchanged.
- The README explains which check names to look for and that an error in the review is not a verdict on the PR.
