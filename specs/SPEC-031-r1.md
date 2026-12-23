# SPEC-031-r1

## Product ask

Group all Python tests under the tests folder of the component they check, without changing which tests run or which files the product agent can edit.

## Tests

- List all tracked Python test modules before and after the move. Expect all 14 factory modules under factory/tests and both product modules under product/tests. No module should be missing, copied or left next to source code.
- Run the existing separate factory and product checks in CI. Compare each suite's test names and parameter cases with the original suite, ignoring the folder change. Expect all 449 factory cases and 23 product cases exactly once, all passing. A missing scorecard command test or a duplicate web page test must fail the comparison even if the total is unchanged.
- Compare the files supplied to the product agent before and after. Expect only the calculator source and calculator tests in both sets. Neither the web page tests nor any factory test may appear.
- Check attempted edits to the calculator tests, web page tests and scorecard tests at their final locations. Expect only the calculator test edit to be allowed. The web page tests must still run in product CI even though the agent cannot edit them.

## Acceptance criteria

- Every Python test module lives under factory/tests or product/tests according to its component.
- The existing separate factory and product test runs discover and pass the same cases without omissions or duplicates.
- Keep the existing product agent read and write scope unchanged, including the exclusion of web page and factory tests.
