# SPEC-017-r1

## Product ask

Let me start a factory request with an outcome and an example, then settle missing details in the draft PR instead of writing the whole spec myself.

## Tests

- Open a draft with "Make reports easier to read" and an example showing a missing price. Expect one comment suggesting a clearer ask and asking what to show when the price is missing.
- Answer only the price question. The draft should still ask for confirmation of the clearer goal, without repeating the price question.
- Confirm the goal. The updated spec should keep the example, include the answers and add acceptance criteria. It should go straight to independent review, not straight to merge.
- Start with a clear goal and a complete example. Expect the factory to fill in the criteria and send the result for review without asking unnecessary questions.
- Repeat an answer, answer an older draft or reply as someone other than the owner. None should cause another update.

## Acceptance criteria

- For an owner's draft containing one new factory spec, check the goal, examples, exceptions and acceptance criteria. Leave ordinary ready PRs alone.
- Keep all open product questions and suggested answers in one comment. Ask for confirmation before replacing an unclear goal. Never ask the writer to design the solution.
- Keep the draft pending until the owner answers every open question for the current draft. Remember answers and ask only about remaining or newly discovered gaps.
- Once clear, update only that spec and start the normal independent checks on the updated version. Never treat a reply as approval or create work before the spec merges.
