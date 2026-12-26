# SPEC-058-r1

## Product ask

Give authors of tracked task PRs one numbered review comment showing where each blocker occurs, what is wrong and how to verify the fix, without publishing private details.

## Tests

- Missing input should give zero. An early return leaves it blank. The comment should identify the assigned criterion, file 2 line 14, the predicted blank, the early return and a check for zero with no input.
- A check is listed without its result. Point to the criterion entry in the PR description and ask for the result. Do not claim the check failed.

## Acceptance criteria

- After looking up the verified task, accept one decision. Approval has no blockers. A request for changes starts with the count and lists all confirmed causes in severity order, grouping locations that need the same fix. Give the assigned criterion or general rule for each.
- Cite resulting lines by file number in reviewed diff order starting at one. Explain the numbering. Use the matching description entry for missing check evidence or the assigned criterion for entirely absent work. Reject invalid references, empty rejections and conflicting submissions as review errors without publishing a verdict.
- Use fixed public wording. For a behavior defect give the situation, expected and predicted results, cause, impact, correction and expected check outcome. For weak tests identify a wrong result that would pass. Ask for missing evidence without inventing results. Keep paths, excerpts, private details and agent prose out of tracked reports and logs.
- On a new revision recheck earlier concerns against the current work and review the rest independently. Never use a prior verdict as approval. Preserve rejection history, independent checks, merge rules and other review modes.
