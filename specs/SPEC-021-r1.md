# SPEC-021-r1

## Product ask

Make the Planner settle only real gaps in a draft and give the Developer a short plan that shows how to prove each requested outcome.

## Tests

- Start with "Make test results clearer" and an example of a test starting on revision A. Expect the Planner to ask whether the result should identify the starting revision and propose "Show the revision each test started on." Once confirmed, it must not ask that again.
- Ask to show the revision a test started on, but give only an example about prices. Expect the Planner to identify the missing test scenario, not to infer revision behavior from prices. If two examples disagree on what happens after a new revision arrives, expect one question about that choice.
- Confirm that a running test keeps its starting revision and that missing revisions display Unknown. Expect both decisions in the criteria, without new questions about them or questions about implementation.
- Give a complete example with no criteria. Expect completion without questions. Supply the completed examples and criteria again. Expect no new restatements of the same behavior.
- Request an implementation plan for the same revision display. Expect checks for the initial revision, a later change and the missing value, not generic advice to run tests.

## Acceptance criteria

- Distinguish a vague goal, irrelevant evidence and conflicting outcomes. Ask the unresolved product questions together with suggested answers, without replacing a clear goal or reopening settled decisions.
- Preserve confirmed restrictions and exact display values. Complete settled drafts with relevant examples and checkable criteria, without inventing requirements or adding paraphrased duplicates.
- Give the Developer up to four numbered steps starting at one, linking each requested behavior to a concrete check. Keep planning separate from clarification, code writing and approval.
