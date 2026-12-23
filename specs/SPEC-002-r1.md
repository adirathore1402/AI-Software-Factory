# SPEC-002-r1

## Product ask

When a factory run fails, show the maintainer the exact project revision the agents worked on so the failure can be reproduced.

## Scope

Include one project commit in each exported OpenTelemetry JSON line for an agent call and its session, including failed calls. For Issue builds this is the starting project revision from the GitHub event. For PR reviews it is the fetched PR head supplied by the trusted review step, not the default branch on which the reviewer runs. Capture it once when the session starts.

## Non-goals

Do not look up a moving branch, contact GitHub, change approval decisions or publish repository addresses, branch names or raw invalid inputs. This field does not identify a model version or an uncommitted generated file.

## Acceptance criteria

- AC-01: For an Issue build with GitHub event commit A, every emitted call and session reports A in project_sha, even if the event value changes to B after the session starts.
- AC-02: When an explicit reviewed commit B is supplied alongside event commit A, every row reports B, including the failed call and its failed session.
- AC-03: Accept only full 40-character hexadecimal GitHub commit IDs, normalized to lowercase. A missing event commit without a review commit, or an explicitly supplied malformed review commit even with a valid event commit, produces JSON null. Never print the malformed input or prevent a normal agent result.

## Verification

Capture the exported lines for two different simulated commits. Change the event value between calls, simulate a failed review and compare every row to the expected commit. Test missing, abbreviated and malformed input, including a private-looking string. Assert no invalid value appears in output.

## Tasks

- T01: AC-01, AC-02, AC-03
