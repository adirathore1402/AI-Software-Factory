# SPEC-021-r1

## Product ask

Make the Planner settle only real gaps in a draft and give the Developer a short plan that shows how to prove each requested outcome.

## Tests

- Start with "Make test results clearer" and an example of a test starting on revision A. Expect the Planner to ask whether the result should identify the starting revision and propose "Show the revision each test started on." Once confirmed, it must not ask that again.
- Ask to show the revision a test started on, but give only an example about prices. Expect a request for a relevant example, suggesting a test starting on A that still shows A after B arrives. Do not replace the clear goal. If one example says show A and another says show B, ask which result is intended and suggest A. If missing revision behavior is also unresolved, ask about it in the same reply and suggest a display value.
- Confirm that a running test keeps its starting revision and that missing revisions display Unknown. Expect both decisions in the criteria, without new questions about them or questions about implementation.
- Give the starting revision goal and only this example: "Start on A, finish after B arrives: show A. Start with no revision: show Unknown." Expect no questions. Keep the example once and supply criteria equivalent to "Show the starting revision even after a change" and "Show Unknown when no revision was recorded at the start." Expect no other requirements. Submit this complete draft again and expect no added examples or criteria.
- Request a Developer plan for those outcomes. Expect one to four steps numbered from 1, for example: 1. Capture the revision when testing starts and check that starting on A shows A. 2. Use that value for the result and check that moving to B still shows A. 3. Handle a missing starting revision and check that it displays Unknown. Expect no code, approval or draft questions.

## Acceptance criteria

- Distinguish a vague goal, irrelevant evidence and conflicting outcomes. Ask the unresolved product questions together with suggested answers, without replacing a clear goal or reopening settled decisions.
- Preserve confirmed restrictions and exact display values. Complete settled drafts with relevant examples and checkable criteria, without inventing requirements or adding paraphrased duplicates.
- Give the Developer up to four numbered steps starting at one, linking each requested behavior to a concrete check. Keep planning separate from clarification, code writing and approval.
