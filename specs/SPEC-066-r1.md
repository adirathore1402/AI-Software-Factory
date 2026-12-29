# SPEC-066-r1

## Product ask

Move the README paragraph that explains how tracked tasks are reviewed to its own page and link to it from the same place. The review bot reads every changed file in full, so a small edit to that paragraph should not make it read the whole README again.

## Acceptance criteria

- The paragraph that starts with "On tracked factory tasks the Approver calls" is in `docs/tracked-task-review.md`, word for word, under a title.
- In its old place, the README has one short sentence with a link that opens the new page. The rest of the README stays as it was.
- Only the README and the new page change. How reviews work does not change.
