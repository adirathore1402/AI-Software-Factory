# SPEC-016-r1

## Product ask

As a reviewer, I want the product ask to say what should change so I don't have to guess from the tests.

## Tests

- Ask to show the version a test started on. Give an example where a result still shows version A after B arrives. Expect the validator to accept it.
- Keep the same example and criteria but change the ask to "Make it better." Expect the validator to ask for clarification.

## Acceptance criteria

- A clear ask can pass without explaining how to build the change.
- If the ask doesn't name the desired outcome, the validator flags it as unclear even when the tests and criteria make the outcome obvious.
