# SPEC-037-r1

## Product ask

Let people write and submit factory specs without providing examples.

## Tests

- Follow the author instructions and start a draft with only a title and the ask "Show Unknown for a missing price and 0 for zero." Expect the Planner to complete the criteria without asking for examples. Completing with no tests must not add an empty Tests section.
- Start with "Make prices clearer." Expect a question about the desired behavior, not a demand for an example. Confirm how missing prices should appear and check the completed request keeps the answer.
- Submit the clear price request with criteria covering both values and no Tests section. Expect the Spec Validator and Approver to accept it. After approval the Issue and task review should have both numbered criteria and no invented examples. Omit one outcome or all criteria and expect the incomplete submission to be blocked.
- Include a Tests section with a missing-price example. Expect it to reach the Issue and task review unchanged. Change it to contradict the criteria and expect rejection. An empty or malformed Tests section must still fail.
- Read a historical task with its original assignment. Expect no change to its criteria or examples. Try submitting the old task-list format as a new spec or an implementation without verification evidence. Both must still fail.
- With complete evidence and passing tests, withhold independent approval. The implementation must not merge. Separately, with complete evidence and approval, fail a test. It must still not merge.

## Acceptance criteria

- The author instructions and draft flow allow a product ask alone under the matching title. Clarification asks about unresolved outcomes, never just for examples, and retains confirmed decisions.
- New completed specs require a clear ask and testable acceptance criteria covering the request. Tests are optional; when supplied, their bullets must be well formed and consistent. Neither review requires an example as proof of coverage.
- Issues and task reviews keep the approved ask, numbered criteria and any supplied examples. Existing specs and assignments remain valid without rewriting them.
- The old task-list format remains read-only. Independent review, implementation evidence and passing tests are still required.
