# SPEC-064-r1

## Product ask

When the Approver asks for changes on a tracked task, each blocker must show the exact place, a real case that fails, what happens now, what should happen and the smallest fix. If the Approver cannot show this, it cannot block the pull request.

## Tests

- `client.py:42` catches only `OSError` and `ValueError`. AC-04 says private error text must never reach the log. Expect a blocker that quotes line 42 and says that a `KeyError` from the service would put its text in the log. The fix must cover every unlisted error, not only `KeyError`.
- A discount starts at 10 items, but `pricing.py:18` and `cart.py:42` both check for more than 10. Expect one blocker that quotes both lines and says that exactly 10 items pay full price.
- The code gives the right discount of 5, but the test checks only that the result is a number. Expect a blocker that says a discount of 0 would also pass. It asks for a check that the result is 5 and does not ask to change the code.
- The description lists a check for AC-03 but no result. Expect a request for the result on that line. The comment must not say that the code is wrong.
- The Approver submits "boundary input: expected a match, predicted a mismatch". The factory asks it once to name the input and the results. If the second answer is still vague, the review ends as an error. No blocker is posted and the pull request cannot merge.
- The Approver quotes text that is not on the cited line and does not correct it. The review ends as an error.
- A correct change with good tests and reported results is approved with no blockers.

## Acceptance criteria

- Every blocker names the assigned criterion or general rule it breaks and its severity. For a behavior problem it also gives a specific input, error, state or order of events that can really occur, what the submitted code does then, what the rule requires, the cause, the harm, the smallest fix for this code and one check with its expected result.
- Every blocker about existing work gives the file path, the line in the new version and a short exact quote from that line. List every affected place. For the title or description, give the field, line and quote. Before publishing, the factory confirms that each place exists and that each quote is on that line.
- When a case is not handled, the blocker cites the condition, list, handler or call where it belongs. It may leave out the location only when the whole feature or test is absent. It must then name the files searched and what was not found.
- A blocker about a weak or missing test gives an input that is not checked, a believable wrong result that the current tests would accept and the assertion that would reject it. It does not blame a good test for exposing broken code. A missing check or missing result is reported as missing proof, never as broken code.
- The cause and the fix cover the whole problem, not only the example. One cause is one blocker, even when it appears in several places.
- Vague wording cannot block. The factory refuses a blocker whose failing case, current result or required result names nothing specific. Examples are "a mismatch", "wrong result", "an edge case", "may fail", "handle the failure" and "add an assertion". A real name next to a vague phrase does not make it acceptable.
- A concern that the supplied files cannot prove is not a blocker. The comment may list at most three such concerns as questions. Each question names the place and the fact that would settle it. Questions are clearly marked as not blocking and do not change the decision.
- If a submission is invalid, the factory tells the Approver once which entry, field and rule failed, without repeating private text. The Approver may correct it once and may not add blockers. If it is still invalid, or if every blocker is withdrawn, the review is an error. An error posts no decision or blocker and does not allow a merge. It can be retried like any other review error.
- Ordinary code characters in a finding, such as `@` or a backtick, are shown safely and do not invalidate the review. Published text cannot create links, mentions or formatting of its own. Secrets, private Issue text and private diagnostics never appear in comments or logs. If a path or quote is sensitive, give only its numbered position and the type of information to remove.
- The comment starts with the decision and the number of blockers, then lists the blockers by severity. Each one labels when it fails, what happens now, what is required, why, the fix and the check, so that the author can reproduce it without asking a question.
- On a new version, the Approver receives the earlier blockers from the trusted bot's own comment, with their place and failing case. It checks them against the new version and then reviews everything again. If one is still open, the comment names the case that still fails now. An earlier comment is never treated as an approval or an instruction.
- For tracked task reviews only, this replaces the rules in SPEC-041, SPEC-054 and SPEC-058 that require fixed wording or forbid file paths, quotes and the reviewer's own words. All other rules stay, including one decision per review, blocked rejected commits, independent checks, merge rules and decision-only comments on verified product pull requests.
- Tests check the comment that the author actually receives for every example above. A correct decision with a vague, wrong or incomplete explanation fails.
