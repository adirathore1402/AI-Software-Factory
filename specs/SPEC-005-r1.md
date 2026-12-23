# SPEC-005-r1

## Product ask

Let a connected project opt into the same revision and cost traces as the factory by updating its two workflow references.

## Scope

Publish a matched pair of reusable workflows for Issue processing and PR approval. Both must use the reviewed factory runtime from the squash of PR #77 (`59a6021f5b5d603c90ab6d79d546786711698632`). The Issue build and PR writer must agree on the runtime revision, as must the approval reviewer and merger. The first two agent entry points are the Issue build and the approval reviewer; the writer and merger remain signed out of Azure.

This spec defines a future factory release. Adopting that release in a consumer repository is a separate opt-in change. Until then the existing pinned callers continue to use their previous versions.

## Non-goals

No caller edits, model changes, permission or trigger changes, deployments, new telemetry destinations or new requirements on consumer PRs.

## Acceptance criteria

- AC-01: Each of the four external project setup steps in the reusable Issue and approval workflows pins the full runtime revision above. No external setup step uses a moving branch or a different revision.
- AC-02: Only these four references change. Local factory setup, sign-in choices, permissions, secrets, owner checks, merge conditions and event inputs remain identical.
- AC-03: The pinned runtime passes the existing Issue and review trace tests for revision selection and pricing. A consumer review does not require a factory task branch. Both write-side scripts still import without installing model dependencies.

## Verification

In the implementation PR, compare both parsed workflows with their previous versions, check the exact action and runtime files against the pinned Git tree and run the relevant orchestrator, review and merge tests. Import both write-side modules with site packages disabled. A missing setup step, a different job setting or a failed runtime check blocks the release.

## Tasks

- T01: AC-01, AC-02, AC-03
