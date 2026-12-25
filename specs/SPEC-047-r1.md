# SPEC-047-r1

## Product ask

Let me check offline whether every factory agent matches the exact version and settings recorded for a release or a rollback.

## Tests

- A rollback expects Planner version 4. Version 5 has identical settings. Only version 4 with the recorded settings qualifies. A draft or disabled version 4 does not qualify.
- A release expects two changed roles. Both updates were acknowledged, but only one active role was observed. Refuse confirmation. Confirm only after both match and every unchanged role still matches.
- One role did not exist before a release. For rollback, explicit confirmation that it is absent matches the previous state. An unavailable lookup does not.

## Acceptance criteria

- Compare a supplied expected state with a separately supplied observation for every factory role, including unchanged roles. Require one record per role on each side. Reject missing, extra, repeated, conflicting or unknown roles and incomplete evidence.
- For each expected agent, require the same role, exact positive whole version number and complete matching definition, including instructions, model, tools and settings. Field order does not matter. List order, value types and missing versus empty or null fields do matter. Require evidence that the observed agent is enabled and the version is active and not a draft.
- Match an explicitly absent role only to a confirmed absence. An error, missing observation, pending update or acknowledgement alone never confirms active state or absence. Confirm the whole comparison only when every role matches.
- Document and test both matching and refused comparisons offline. Return a clear outcome and safe reasons for refusal without exposing definitions, provider replies or private input. Do not contact services, change workflows or agents, or treat a match as a deployment or permission to release.
