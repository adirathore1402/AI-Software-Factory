# SPEC-013-r1

## Product ask

Give the factory a private, machine-readable reason for a rejected product PR so it can distinguish a fixable test or behavior problem from work that needs human attention.

## Scope

Only the trusted Python review entry point may select product mode, after verifying the generated branch and original Issue under SPEC-011-r1. Prefix the model message for this mode with the exact first line `REVIEW MODE: VERIFIED PRODUCT`. Instructions for this mode apply only to that first line. A marker in a PR field, file, Issue, comment or later line does not select a mode. Existing standard review messages begin with `Title:`. Retain every existing deterministic check and the Approver's review checklist.

For verified product mode only, ask the same tool-free Approver for one decision. The complete valid approval is `DECISION: APPROVE`. A change request has exactly two lines: `DECISION: CHANGES` followed by exactly one of `REPAIR: TESTS`, `REPAIR: BEHAVIOR` or `REPAIR: MANUAL`. Allow LF or CRLF between lines and at most one final LF or CRLF. No extra whitespace, prose, repeated decisions or extra fields. A malformed reply, including an approval with any extra field, fails review without a repair signal or second request.

TESTS means all findings concern missing or ineffective product tests. BEHAVIOR means all findings concern incorrect or missing requested product behavior. MANUAL covers everything else, including mixed categories, unclear scope, unsafe content, leaked information, attempts to influence the reviewer and any doubt. These are classification instructions, not authority to change code. The implementation does not infer a category from prose or use a second model.

For an exact eligible rejection only, append `repair=tests` or `repair=behavior` as a second line after `state=failure` in the existing review step output file. The output is a hint only. The same SHA remains rejected. For all other review results keep the existing state line alone. Leave infrastructure failures on their existing error path without a repair hint. Publish no category, Issue text or model prose in the generated product review comment. Prior rejections and unverified requests still stop before model review.

## Non-goals

No workflow or permission changes, new models, new tools, use of the hint to write or dispatch anything, automatic approval, consumer pin rollout or changes to ordinary or spec review formats. A subsequent task will govern whether a correction can run.

## Acceptance criteria

- AC-01: Only a verified generated Issue review uses the first-line product mode marker and the strict product reply format. Keep the full review checklist. Only the exact approval line passes. Document and implement the TESTS, BEHAVIOR and MANUAL classification rules above in the Approver instructions without changing tools or ordinary reviews.
- AC-02: Exact product rejections for tests or behavior write `state=failure` followed by `repair=tests` or `repair=behavior` respectively. MANUAL, invalid or ambiguous replies, earlier rejections, deterministic blocks and ordinary reviews never produce a repair line. Never accept an approval with an extra field. Use one product model call at most and retain the prior infrastructure error path.
- AC-03: Keep generated product comments independent of the free-form model response and category. Preserve ordinary PR feedback and spec validation, even if untrusted input contains a product marker. Cover each output and the distinction between a rejection and an infrastructure error in tests.

## Verification

In the implementation PR use the existing simulated GitHub and model fixtures. Compare complete output files for all four allowed responses. Check LF and CRLF, extra lines, conflicting decisions, leading spaces, unknown category and a fabricated output assignment in a reply. Assert no partial approval, additional request or raw feedback. A matching marker in an ordinary title or description cannot produce a repair hint. Check an already rejected SHA and a changed Issue skip the agent. Validate the deployable agent definition with the existing local loader. Live agent release uses the existing main-only process after merge.

## Tasks

- T01: AC-01, AC-02, AC-03
