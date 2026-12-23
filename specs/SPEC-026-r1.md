# SPEC-026-r1

## Product ask

Have the Developer return complete changed project files with tests for the requested results and boundaries. On retry, correct the reported failure without weakening the tests or removing unrelated behavior.

## Tests

- Request a function that keeps positive numbers in their original order including repeats. For 3, -1, 0, 2, 3 expect 3, 2, 3. Expect an empty result for empty input and for zeros alone. Expect tests that fail if zero is included, repeats disappear or results are sorted.
- Give a working doubling function, a faulty filter that includes zero, and a failing assertion that filtering zero should return an empty list. Expect the retry to exclude zero, keep the assertion and still double 4 to 8. Do not accept changed expectations or skipped tests.
- Name product/src and product/tests as the project folders in the first line. Give an unrelated file and ask for the new filter and tests. Expect a single JSON object with files and short notes. Each file has a path and full content. Expect only the changed Python module directly under product/src and its test module directly under product/tests. With no run results, expect no claim that tests passed.
- With the same folders request only a change to the root README. Expect an empty files array and a short explanation in notes.

## Acceptance criteria

- Translate the request into discriminating checks for ordinary cases and stated boundaries.
- On retry, address the reported cause while preserving unrelated behavior and valid tests.
- Return one JSON object with files and notes. Include only complete changed files as path and content in the code and test folders named on the first line. Decline out-of-scope work without files and report verification honestly.
