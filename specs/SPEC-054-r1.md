# SPEC-054-r1

## Product ask

When a reviewer asks for changes, show me exactly where each problem is, what goes wrong and how to tell when it is fixed.

## Tests

- A discount starts at 10 items. In an ordinary PR, `pricing.py:18` says `count > 10` and `cart.py:42` says `items > 10`. Expect one finding quoting both comparisons: at 10, neither path applies the required discount. Include 10 and verify that 9 gets no discount and 10 gets the discount on both paths.
- A tracked task returns blank instead of zero for missing input. The comment points directly to the return line in the reviewed change, says the blank result is predicted, and asks for a missing-input check expecting zero. "File 2: correct the behavior" fails.
- A spec promises the starting version on line 5 but requires the final version on line 13. Expect both lines and a request to settle which version to show when it changes, not just "CONTRADICTION".
- A task reports a check for AC-03 without its result. Expect a reference to the AC-03 entry in the PR description and a request for the observed result, not a made-up code location.

## Acceptance criteria

- Put the findings together in the PR review comment from the Approver or Spec Validator. For the Reviewer before a PR exists, give the same level of detail to the Developer in the existing private feedback. Keep verified product PR comments verdict-only.
- Give each distinct problem its own numbered finding. Group repeated occurrences of the same problem and cite every affected location in the reviewed material. Do not add comments for unaffected files or duplicate a finding for each occurrence.
- For code and tests, identify the file and exact line or short range, and quote the smallest relevant expression where disclosure is allowed. For tracked tasks, keep the safe wording and numbered locations of SPEC-041-r1 and make each location open the corresponding lines of the reviewed change without publishing raw paths or excerpts.
- For a spec, name the section and line of each affected statement. For a title or description, identify the field and relevant entry. When something is absent, name what is missing and point to the requirement or nearest relevant section instead of inventing a line.
- State the rule or criterion, the concrete situation, what should happen, what happens instead and why that matters. Distinguish a prediction from a recorded result. End with the correction or decision needed and a check that would distinguish the fix from the current behavior.
- Verify citations and any quotes against the reviewed version. Never present removed lines as current code. On a new revision, update moved references and drop resolved findings. An invalid citation or a generic rejection without supporting evidence is a review error, not an approval or a rejection.
- Keep existing privacy and approval rules. Never repeat secrets, private Issue text or private diagnostics. Keep raw submitted text and model prose out of tracked task and spec validation reports. A location must not reveal restricted text through its label or link.
- Check the actual comment or private feedback the recipient gets. A correct verdict alone fails the examples if a location is missing or wrong, the explanation is generic, a prediction is reported as a test run, or restricted material appears.
