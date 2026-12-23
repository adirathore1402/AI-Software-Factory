# SPEC-017-r1

## Product ask

Let me start a factory request with an outcome and an example, then settle missing details in the draft PR instead of writing the whole spec myself.

## Tests

- As the owner, open a draft with "Make reports easier to read" and the example "A report has a missing price." Expect one comment with both questions and suggested answers: should the report distinguish missing prices from zero, and should users see "Unknown" for a missing price? Expect no questions about code.
- Answer "Show Not available" for the price only. Expect the same comment to ask only for confirmation of the goal. The draft should stay open and unchanged.
- Confirm that goal. Only the spec should change. Expect the clearer goal, examples distinguishing "Not available" from a real zero and matching criteria. Expect independent review of that version and no task Issue or implementation before merge.
- Start with a clear goal and a complete example. Expect the factory to fill in the criteria and send the result for review without asking unnecessary questions.
- Replay the same reply, answer a previous round of questions or reply as someone other than the owner. None should change the current draft or its questions.
- Open a regular ready PR or a draft mixing code and a spec. Expect no clarification comment or automated edit.

## Acceptance criteria

- Start clarification only for an owner's draft PR adding one factory spec with a product ask and at least one example. Criteria are optional at this stage. Leave PRs opened ready for review alone.
- Keep all open product questions and suggested answers in one comment. Ask for confirmation before replacing an unclear goal. Ask about what users should see, not which files or commands to use.
- If decisions are missing, wait for the owner's answers to the current questions. Remember answers for the current draft and show only remaining or new gaps. Ignore repeated and outdated replies.
- When there are no open questions, complete only the spec, preserving the requested behavior and answers. Include a clear goal, examples covering relevant exceptions and testable acceptance criteria. Send that version through the normal independent checks. A reply never counts as approval. Only a merged spec can create tasks.
