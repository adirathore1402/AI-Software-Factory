# SPEC-003-r1

## Product ask

Let the factory reviewer verify the linked task Issue so maintainers can merge valid changes without giving the review job permission to edit Issues.

## Scope

The trusted approval job needs to read the linked Issue's identity and state. The pilot stopped at the Issue lookup before reaching the Approver. Give that job read access to Issues while retaining existing PR comment and status permissions.

## Non-goals

No new credentials, changes to merge authority, exceptions to task checks or changes to consumer repositories.

## Acceptance criteria

- AC-01: The trusted review job has read access to Issues but not Issue write permission. The existing merge job retains its separate permissions.
- AC-02: An open verified task reaches the Approver with its original criteria. A closed or mismatched task still stops before approval.

## Verification

Compare the effective job permissions before and after the change. Check the task lookup against an open and a closed task. Repeat the previously blocked pilot after merging and verify a real review decision.

## Tasks

- T01: AC-01, AC-02
