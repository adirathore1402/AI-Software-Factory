# SPEC-071-r1

## Product ask

Make every ordinary review and every spec review hand in its decision through the factory's checked review form. A reply in plain prose must never decide a review or leave it without a clear reason.

## Tests

- An ordinary pull request is reviewed. The Approver is required to hand in the code review form, and the comment shows the decision and findings from that form.
- A spec pull request is reviewed. The Spec Validator and then the Approver are each required to hand in the spec review form.
- A reviewer returns only prose, a different form or two forms. Nothing is approved or rejected. The review ends as an error that names the expected review form. Restarting the approval workflow reviews the same commit again.
- A verified product review keeps its current private answer format and is not asked for a review form.

## Acceptance criteria

- In every ordinary review, require the Approver to hand in the code review form. In every spec review, require the Spec Validator and the Approver to hand in the spec review form.
- A finished reply that does not hand in the expected form exactly once, such as prose only, a different form or two forms, is a review error, not an approval or a request for changes. In an ordinary review the error reads exactly "Invalid review. The reviewer did not hand in exactly one completed code review form (submit_code_review). No decision was recorded." In a spec review it reads the same with "spec review form (submit_spec_review)" in place of "code review form (submit_code_review)". Publish nothing from the reply and allow no merge on it. Like other review errors, it is not a rejection: restarting the approval workflow reviews the same commit again, unless that commit already has a rejection. A cut-off reply is not counted as a missing form and keeps its current error.
- Check a handed-in form with the current rules. This does not change what a valid review contains or how it is shown.
- Tracked task reviews and verified product reviews do not change.
