# SPEC-038-r1

## Product ask

When the Approver rejects a tracked factory task, tell the author what to investigate for each failed criterion without publishing private text or making a second decision.

## Acceptance criteria

- Keep the verified task lookup and single structured decision. For each failed criterion require exactly one finding with its assigned ID, a fixed reason and a fixed area to inspect. A general rejection with no failed criterion still blocks approval; an approval must have no findings.
- In the existing PR review comment show the failed IDs and a separate host-written hint for each, distinguishing incorrect behavior, missing behavior, inadequate tests, missing verification evidence and unsafe changes. Identify the affected area from a fixed list covering identity, checks, release, reporting, input, output, permissions, tests, documentation and other. Never echo submitted text, model prose, file contents or private details.
- Reject malformed, duplicate, unassigned, unknown or conflicting findings without retry or disclosure. On follow-up carry forward only verified assigned IDs from complete rejection comments written by the trusted review host, including earlier ID-only reports. Ignore copied reports from other authors, even with valid formatting and assigned IDs. Never treat a comment as approval.
- Verify that an incorrect result and a missing test produce distinct actionable hints while a correct evidenced change passes. Preserve ordinary reviews, private product decisions, fresh tests, prior rejection history and all existing merge gates.
