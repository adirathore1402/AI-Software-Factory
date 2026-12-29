# SPEC-072-r1

## Product ask

When the factory refuses a complete ordinary or spec review form because it breaks a reporting rule, tell that reviewer which part broke which rule and let it correct its own form once, as tracked task reviews already can. A form that is still refused ends the review as an error, as now.

## Tests

- An ordinary review quotes text that is not on the cited line. The Approver is told which finding and rule failed, corrects the quote, and the corrected review is published.
- A spec review reports a conflict but cites only one line. The reviewer is told, then cites both conflicting lines, and the corrected review is published.
- In a spec review, the Spec Validator corrects a refused approval and approves. The Approver then reviews the spec, gets its own correction for a conflict that cites only one line, and its corrected review is published.
- An ordinary review approves but lists a finding. The Approver is told that the whole review broke the decision rule. No finding was named, so it keeps the finding unchanged, asks for changes, and the corrected review is published.
- The correction breaks a rule again. Nothing is published, and the review ends as an error that names the broken rule, as today.
- The first ordinary or spec review did not approve. The correction withdraws every finding and approves. This is refused, because withdrawing findings does not show that the change is good.
- The correction keeps every finding that was not named but holds more other findings than were named, or changes a finding that was not named. This is refused.
- The correction replaces the named finding with a different finding that follows every rule. The corrected review is published.
- The first reply has no form or a form with a missing or unexpected field, is cut off, or fails at the provider. It ends after one request, without a correction. A correction like that ends with the same error.

## Acceptance criteria

- The Approver in an ordinary review, and the Spec Validator and the Approver in a spec review, may each correct their own form at most once per review. One reviewer's correction does not use up another's. In a spec review the Approver starts only after the Spec Validator approves, with or without a correction. A correction is offered only when a complete review form breaks a reporting rule. Tell the reviewer each refused part, "review" for the whole form or "finding N" for the Nth finding, with the broken rule and its fixed explanation. Naming the review does not name any of its findings. Never log, publish or show the refused text to anyone else.
- The correction must be a complete review form for the same reviewed version. Every finding that was not named as "finding N" must appear again unchanged, even when the review was named. Besides those, it may contain at most as many findings as were named. Each of these may correct a named finding or replace it with a different one, and leaving one out withdraws it. If the first form did not approve, the correction must not approve.
- Check a complete correction with the same reporting rules and the limits in the criterion above. Publish it only if it passes. Otherwise publish nothing, record no decision and allow no merge, like other review errors. The error reads "Invalid review. Broken rules after one correction: " followed by each refused part and rule, such as "finding 1 quote", or "review correction" when the limits are broken, and ends with ". No decision was recorded."
- A first reply without exactly one review form, with a missing or unexpected field, cut off or stopped by a provider failure is not corrected and keeps its current error. A correction like that ends with the same error as such a first reply.
- Keep the current reporting rules, comment format and size limits. Tracked task reviews and verified product reviews do not change.
