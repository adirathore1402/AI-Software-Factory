# SPEC-031-r1

## Product ask

Group all Python tests under the tests folder of the component they check, without changing which tests run or which files the product agent can edit.

## Tests

- Look for the scorecard tests under factory/tests and the calculator and web page tests under product/tests. Expect no test modules beside the factory or product source files.
- Run the factory and product suites separately before and after the move. Compare the test names and parameter cases in each suite, ignoring the folder change. Expect the same cases exactly once, all passing. The factory suite must still exercise the scorecard command and the product suite must still check the web page.
- Check which tests the product agent can edit. Expect calculator tests to remain editable, but web page and factory tests to stay outside its allowed files.

## Acceptance criteria

- Every Python test module lives under factory/tests or product/tests according to its component.
- The existing separate factory and product test runs discover and pass the same cases without omissions or duplicates.
- Keep the existing product agent read and write scope unchanged, including the exclusion of web page and factory tests.
