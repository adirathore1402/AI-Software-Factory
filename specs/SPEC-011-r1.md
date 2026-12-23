# SPEC-011-r1

## Product ask

Let the Approver check a generated product PR against the original Issue requirements, so a short PR summary or a later Issue edit cannot silently change the expected behavior.

## Scope

This is one change to the product PR writer, reviewer and merge gate in the factory runtime. It applies to the reserved `agent/issue-N` branch convention in the factory and consumer repositories using this runtime. N is a positive decimal Issue number without leading zeroes. Reject malformed names starting with `agent/issue-`. Leave other branches, including tracked factory tasks, on their existing paths. Only adopt this runtime where no legacy generated PR is open.

The existing owner-only workflow uses the same labeled Issue event in its generation and PR writer jobs. Use the writer's GitHub event file, not a later Issue lookup, artifact note or generated summary. Require the expected repository, action `labeled`, label `ready`, matching Issue number, and the sender and Issue author IDs both equal to the personal repository owner ID. Reject PR objects. Read the nonblank title and the body (null means empty). Apply the existing deterministic secret check to the request before publication. The existing normalized title may still be used as the PR and commit title.

Record a SHA-256 fingerprint, not the body, in one final commit line `Factory-request: ` followed by 64 lowercase hexadecimal characters. Hash the UTF-8 compact JSON array of Issue numeric ID, number, author numeric ID, exact title and exact body, in that order, without ASCII escaping or extra whitespace. Preserve line endings. Publish the generated branch and a lightweight tag `factory-request/issue-N` pointing at that initial commit together in one atomic Git push. Do not move or delete tags. A conflicting existing tag blocks publication of a different initial commit. If the push fails or its outcome is unknown, do not open a PR or retry the write. Reconcile manually before retrying. Like the task tags, this relies on trusted tag writers, not on a commit author name or a secret fingerprint.

Before model review and independently at merge readiness, verify that the tag points to the head or an ancestor of the head in this repository. Use GitHub's commit comparison when different. Accept only the original commit's single well-formed final record. Require exactly one `Closes #N` reference matching the branch using the same case-insensitive pattern as the factory Issue closer. Fetch the current Issue by that number. Require a real open Issue whose recomputed fingerprint matches. A changed title, body, author or identity invalidates the match. Restoring identical text restores the match, not a rejected head's eligibility under SPEC-010. Comments and labels are not requirements.

Provide the matching title and body as separately identified untrusted product requirements to the Approver, not as review instructions. The Approver should request changes when the implementation contradicts those requirements. Never copy the Issue body into the PR description, commit, tag, workflow log or generated diagnostic. Do not use request text as shell commands. Preserve existing safety, tests, review and merge rules. No new token permissions or services. A missing, conflicting or unreadable record stops the operation, never a fallback to the summary.

## Non-goals

No Issue editing, automatic repair loop, changes to workflow permissions, task dispatch, external runtime pins or migration of old generated branches. Do not persist raw Issue bodies as snapshots. Live reads are point-in-time checks, not an atomic lock on Issue edits. This is not protection against administrators rewriting trusted tags.

## Acceptance criteria

- AC-01: On the existing authorized ready event, bind the exact Issue identity and text to the initial generated commit with the specified fingerprint and atomic branch and create-only tag push. Reject mismatched events or secret-check failures before publishing. A rejected push cannot create a PR. Do not persist the body or grant new permissions.
- AC-02: For reserved generated branches, before calling the Approver verify the original tagged commit is the reviewed head or its ancestor, the single final fingerprint matches the open Issue and exactly one closing link matches the branch. Supply the verified title and body as untrusted requirements for comparison with the implementation. Block malformed branches, missing or malformed records, wrong ancestry, API failures, PR objects, closed or changed Issues and incorrect links without sending them to the model. Do not echo the request body in diagnostics.
- AC-03: Repeat the binding and open-Issue checks independently at merge, including local readiness. A changed Issue after approval prevents merge. A correction commit descended from the original is eligible for ordinary review and merge only with matching requirements and all existing gates. Other branch conventions remain unchanged. Document the trusted tag, edit behavior and recovery after a failed push.

## Verification

Use a local bare Git remote with a synthetic event for Issue 7. Verify the tag and branch point to the same commit, the body is absent from the message, and a conflicting tag rejects both writes. Simulate missing authorization and flagged secret text. For simulated review of a PR titled `Update status`, give the Issue the requirement `Return 204 with no body`. Verify that requirement reaches the Approver even when absent from the PR description. Change the body to `Return 200` and verify review and merge both stop, including after an earlier approval. Check a missing tag, malformed fingerprint, mismatched closer, wrong ancestry, closed Issue and failed lookup. Exercise a valid descendant and existing ordinary and factory task cases. Keep write-job imports dependency-free.

## Tasks

- T01: AC-01, AC-02, AC-03
