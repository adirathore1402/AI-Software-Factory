# SPEC-012-r1

## Product ask

Let a connected repository adopt original Issue checks and rejection history together so its factory never creates work that its own reviewer cannot verify.

## Scope

Publish a matched release of the existing reusable Issue and approval workflows. Pin their four external `get-factory` steps to the reviewed squash of #104, `489b6d64576e3753822a9df891716358fb10b5bb`. This revision includes SPEC-010-r1 and SPEC-011-r1. The writer records a fingerprint of the owner-authorized Issue event, while review and merge read the matching open Issue. All three must use the same record format. A rejected head must not become eligible by editing its description.

Only the external setup references change in the implementation PR. Keep the factory repository's local action paths. Preserve the existing event payload, repository identity, status history access, Issue permissions, owner checks, sign-in choices and merge gates. Adopting both callers is a separate consumer change, after checking there are no open legacy generated PRs. Existing pinned consumers do not change until then.

## Non-goals

No new permissions, runtime edits, deployment, trigger changes, migration of existing generated branches, new workflows or changes to consumer repositories in this release.

## Acceptance criteria

- AC-01: The external setup steps in the Issue build, PR writer, approval review and merge jobs each use the full runtime SHA `489b6d64576e3753822a9df891716358fb10b5bb`. No step may be missing, floating or pinned to another revision.
- AC-02: Only those four references change. Preserve every other parsed workflow setting, including local action paths, permissions, owner checks and secrets. Neither the writer nor the merger signs in to Azure.
- AC-03: Verify the pinned runtime against its existing writer, review and merge tests, including atomic publication, a changed Issue and an earlier rejection behind a newer success. Both write-side scripts must import without installed dependencies.

## Verification

In the implementation PR compare both workflow files with their base versions after substituting the exact four intended references. Check that the local action and factory code tested are identical to the target Git tree. Exercise the three test modules and import the writer and merger with Python site packages disabled. An extra permissions change, a missing action, a failing test or a dependency in a write-only job blocks release.

## Tasks

- T01: AC-01, AC-02, AC-03
