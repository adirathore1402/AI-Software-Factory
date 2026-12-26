# SPEC-054-r1

## Product ask

When a reviewer asks for changes, show me the evidence for each problem, exactly where to look and how to verify the fix.

## Tests

- A discount starts at 10 items. An ordinary PR checks `count > 10` at `pricing.py:18` and `items > 10` at `cart.py:42`. Expect one finding quoting both checks: at exactly 10 both paths would charge full price. Include 10 on both paths. Verify no discount at 9 and a discount at 10 and 11.
- Before a PR, the code correctly gives a discount of 5 for 10 items but `test_cart.py:27` checks only `isinstance(discount, int)`. The Developer should learn that returning zero for every cart would still pass. Ask for a check that 10 items give 5, not a rewrite of the working code.
- On a tracked task, AC-02 requires a numeric zero for missing input. File 2, line 14 returns blank in that case. With no test run, expect a finding like "AC-02, file 2, line 14. Missing input: expected zero, predicted blank. The early return leaves the total empty. Return zero there and check that the total is zero with no input."
- A spec says to show the starting version under Product ask at line 5 and the final version under Acceptance criteria at line 13. Expect both references and a question: if the version changes from A to B during the run, should the display show A or B? Ask for one consistent answer in both sections.
- The PR description lists a check for AC-03 but no result. Point to that entry and ask what the check returned. Do not say the check failed or invent a file location.
- A correction fixes the first discount check and moves the second to line 49 without fixing it. Only the second location should remain open, at line 49. Once both paths are correct, neither should be flagged again.

## Acceptance criteria

- Improve the existing PR comment for ordinary, tracked task and spec reviews, including when the Spec Validator stops review before the Approver runs. Before a PR exists, improve the Reviewer's private feedback to the Developer instead. Verified product PRs are outside this change and stay verdict-only.
- Start with the decision and number of blockers. Give one numbered finding per distinct cause, most harmful first. Report all confirmed blockers together. Group repeated occurrences only when the same correction resolves them, and list every affected location. Keep optional suggestions separate from blockers. Guesses and preferences cannot block.
- For each behavior problem, name the rule or assigned criterion and give a reachable example. Explain how the cited code leads to the wrong result, the expected result and the impact. Label a prediction as such. Claim an observed result only when a supplied check shows it. End with the smallest correction needed and a check with a specific expected outcome.
- For a weak or missing test, show a wrong result the current checks would allow and what the test must distinguish. Do not blame a good test for exposing broken code. For missing work or evidence, name the missing item, cite the requirement or relevant entry and say what would satisfy it. Never invent a location or result for something absent.
- For conflicting requirements, cite both sections and lines, explain how the same situation leads to incompatible answers and ask the author which outcome to keep. For an unclear or uncovered request, cite the relevant statement and ask for the missing decision or pass condition. Explain how to check the revised spec without choosing an answer for the author. A reason code alone is not enough.
- In ordinary code reviews and private Developer feedback, give the file and exact line or short range for each occurrence. Quote the smallest safe expression that proves it. In ordinary PR comments, link to the cited lines at the reviewed commit when safe. If a name or quote is sensitive, use a numbered reference and describe the problem without repeating the text. For PR metadata, name the field and relevant entry instead.
- For tracked task and spec reviews use fixed, safe wording, not submitted text or free-form agent replies. For tracked files give the file number, line or range and a safe link to those lines if available. Without a safe link, explain how to locate the numbered file in the reviewed change. For specs use section names and line numbers. Never expose restricted paths, secrets, private Issue text or diagnostics through quotes, links, comments or logs.
- Check each reference and quote against the version being reviewed. Do not present removed code as current. Recheck previous problems on the new version, point to their current locations, drop fixed ones and check independently for new defects. Accept a different fix if it meets the requirement.
- A reviewer's unsupported rejection, incorrect citation or invented quote is a review error, not a verdict against the author. Do not publish the invalid finding or allow a merge on that error. Preserve independent review, previous rejection history and all existing merge checks.
- Test the feedback the recipient actually receives using the examples above. A correct verdict with a vague explanation, missing occurrence, stale link, invented test run or unsafe disclosure fails. Include a clean correction that passes without invented findings and a bad citation that produces a review error.
