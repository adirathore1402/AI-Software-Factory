# SPEC-058-r1

## Product ask

When the Approver requests changes on a tracked task PR, show the author all blockers in one numbered comment with safe locations and corrective checks.

## Tests

- Missing input should give zero. An early return leaves it blank. The comment should identify the assigned criterion, file 2 line 14, the predicted blank, the early return and a check for zero with no input.
- A check is listed without its result. Point to the criterion entry in the PR description and ask for the result. Do not claim the check failed.

## Acceptance criteria

- After verified task lookup, a valid review has one decision: approval with zero findings or changes with at least one blocker. For changes, show the count and list all confirmed causes most severe first, grouping locations that need the same fix. Give the assigned criterion or general rule for each.
- For code, cite resulting lines by file number in reviewed diff order starting at one and explain that numbering. For missing check evidence cite the matching description entry instead. For entirely absent work cite the assigned criterion instead. Invalid references, empty rejections and conflicting submissions are review errors with no comment or verdict.
- Use fixed public wording. For a behavior defect give the situation, expected and predicted results, cause, impact, correction and expected check outcome. For weak tests identify a wrong result that would pass. Ask for missing evidence without inventing results. Keep paths, excerpts, private details and agent prose out of tracked reports and logs.
- On a new revision recheck earlier concerns against the current work and review the rest independently. Never use a prior verdict as approval. Preserve rejection history, independent checks, merge rules and other review modes.
