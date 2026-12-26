# SPEC-058-r1

## Product ask

Replace generic rejection hints on tracked task pull requests with one numbered PR comment telling the author which requirement each blocker violates, where it occurs, what to change and how to check the correction.

## Acceptance criteria

- After verified task lookup, a valid review has one decision: approval with zero findings or changes with at least one blocker. For changes, show the count and list all confirmed causes most severe first, grouping locations that need the same fix. Give the assigned criterion or general rule for each.
- For code, cite resulting lines by file number in reviewed diff order starting at one and explain that numbering. For a listed check without a result cite its description entry instead. For entirely absent work cite the assigned criterion instead. Invalid references, empty rejections and conflicting submissions are review errors with no new comment or verdict.
- Use fixed public wording. For a behavior defect give the situation, expected and predicted results, cause, impact, correction and expected check outcome. For weak tests identify a wrong result that would pass and what to assert. For missing evidence ask for the missing check or result without inventing one. Keep paths, excerpts, private details and agent prose out of tracked reports and logs.
- On a new revision recheck earlier concerns against the current work and review the rest independently. Never use a prior verdict as approval. Preserve rejection history, independent checks, merge rules and other review modes.
