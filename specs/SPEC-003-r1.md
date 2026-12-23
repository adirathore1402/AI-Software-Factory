# SPEC-003-r1

## Product ask

Let the factory reviewer verify the linked task Issue so maintainers can merge valid changes without giving the review job permission to edit Issues.

## Scope

The `review` job of `.github/workflows/approve.yml` must read the linked Issue's numeric ID, creator and state. The pilot stopped at the Issue lookup before reaching the Approver. Add only `issues: read` to this job's existing token permissions. Keep `contents: read`, `pull-requests: write`, `statuses: write` and `id-token: write` for the existing review operations. The separate merge job keeps its current permissions.

An eligible task has a matching repository task record, numeric Issue ID and workflow bot creator, an open Issue in the same repository and an active spec revision. All normal evidence checks still apply. The reviewer loads requirements from the pinned spec, never from the Issue body.

## Non-goals

No new credentials, changes to merge authority, exceptions to task checks or changes to consumer repositories.

## Acceptance criteria

- AC-01: The trusted review job has read access to Issues but not Issue write permission. The existing merge job retains its separate permissions.
- AC-02: With all evidence supplied for the open trace revision task, the Approver receives AC-01 through AC-03 and returns a review decision. For a closed Issue, a different stored ID, a different creator or an unavailable Issue API, the review must not approve or merge the PR. Retrying a lookup must not change the Issue.

## Verification

Compare the effective job permissions before and after the change. Check the task lookup against an open and a closed task. Repeat the previously blocked pilot after merging and verify a real review decision.

## Tasks

- T01: AC-01, AC-02
