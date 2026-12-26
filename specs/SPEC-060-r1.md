# SPEC-060-r1

## Product ask

Let the factory change its own sample app without failing the tests of the app rehearsal. The rehearsal reads the two app files that were approved for it from its own saved copy.

## Tests

- Add a function to the calculator in the sample app and run all the factory tests. They pass, and a rehearsal without faults ends as promoted, on this computer only.
- Change one character in the rehearsal's saved copy. The rehearsal reports blocked and does not run the changed file.
- Delete one file from the saved copy. The rehearsal reports blocked.

## Acceptance criteria

- Keep a saved copy of the two approved app files with the factory's own code. The rehearsal reads the app only from this copy, so after a change to the sample app the tests of the rehearsal still pass and a rehearsal without faults still ends as promoted.
- The saved copy has the same content as the approved app files, and the approved fingerprints of the two versions stay the same. If a saved file is changed or missing, the rehearsal reports blocked and runs none of the app code.
- The rehearsal keeps its commands, limits, reports and safety checks. It runs only on this computer and never changes the deployed app.
- The README says where the saved copy is, that it stays the same when the sample app changes, and that the rehearsal does not test the current sample app.
