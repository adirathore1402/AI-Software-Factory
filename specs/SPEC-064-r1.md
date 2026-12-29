# SPEC-064-r1

## Product ask

When the Approver asks for changes on a tracked task, each blocker must prove what is wrong. It shows the exact place or what is absent, evidence of the problem, what is required and the smallest fix. If the Approver cannot prove a problem, it cannot block the pull request.

## Tests

- `client.py:42` catches only `OSError` and `ValueError`. The service can also raise a `KeyError` whose text is private, and `main.py:18` writes the full text of any uncaught error to the log. AC-04 says private error text must never reach the log. Expect a blocker that quotes both lines and says that this `KeyError` would put its private text in the log. The fix must cover every unlisted error, not only `KeyError`.
- A discount starts at 10 items, but `pricing.py:18` and `cart.py:42` both check for more than 10. Expect one blocker that quotes both lines and says that exactly 10 items pay full price.
- The code gives the right discount of 5, but the test checks only that the result is a number. Expect a blocker that says a discount of 0 would also pass. It asks for a check that the result is 5 and does not ask to change the code.
- The description lists a check for AC-03 but no result. Expect a request for the result on that line. The comment must not say that the code is wrong.
- The Approver submits "boundary input: expected a match, predicted a mismatch". The factory asks it once to name the input and the results. If the second answer is still vague, the review ends as an error. No blocker is posted and the pull request cannot merge.
- The Approver quotes text that is not on the cited line and does not correct it. The review ends as an error.
- A discount task also changes the login timeout, which no criterion asks for. Expect a blocker that quotes the timeout line and asks to move it to its own pull request. It does not need a failing case.
- A correct change with good tests and reported results is approved with no blockers.

## Acceptance criteria

- When a review completes without an error, the Approver requests changes if it has proven at least one blocker. It approves if it reviewed the whole change and submitted none. An approval never contains a blocker and a request for changes always does. A review where every submitted blocker was withdrawn is an error, not an approval.
- Every blocker names the assigned criterion or general rule it breaks, its severity, what is wrong, what is required, the harm, the smallest fix for this change and one check with its expected result.
- Severity is High for exposed private data, a missing permission or safety check, lost data, failed work reported as success or a broken main behavior. It is Medium for other wrong or missing behavior, weak tests, missing proof or a second unrelated change. It is Low for false text or misleading code with a concrete cost. All three levels block. Personal taste never does.
- A blocker about wrong or missing behavior also gives a specific input, error, state or order of events that can really occur, what the submitted code does then and the cause.
- A blocker about a weak or missing test instead gives an input that is not checked, a believable wrong result that the current tests would accept and the assertion that would reject it. It does not blame a good test for exposing broken code.
- A blocker about missing proof instead names the check or the result that is missing from the description. It needs no failing case and never says that the code is wrong.
- A blocker about anything else, such as an unrelated change, a false description or code that is misleading, instead gives the submitted text and the fact or rule it conflicts with. It needs no failing case. A privacy, permission or safety problem counts as wrong behavior when the code causes it.
- A blocker about something that exists gives each affected file path, the line in the new version and a short exact quote from that line. For the title or description it gives the field, line and quote. When existing code does not handle a case, it cites the condition, list, handler or call where the case belongs. Before publishing, the factory confirms that each place exists and that each quote is on that line.
- A blocker about a feature or test that is entirely absent gives no line or quote. It names the files searched and what was not found.
- If a path or quote is sensitive, the comment replaces it with its numbered position and the type of information to remove. The factory still confirms the place and quote before publishing. Secrets, private Issue text and private diagnostics never appear in comments or logs.
- The cause and the fix cover the whole problem, not only the example. One cause is one blocker, even when it appears in several places.
- Vague wording cannot block. The factory refuses a blocker when a required detail is only a general phrase, such as "a mismatch", "wrong result", "an edge case", "may fail", "handle the failure" or "add an assertion", and does not say which input, result or change is meant. Adding an unrelated name to such a phrase does not make it specific.
- A concern that the supplied files cannot prove is not a blocker. The comment may list at most three such concerns as questions. Each question names the place and the fact that would settle it. Questions are clearly marked as not blocking and do not change the decision.
- A submission is invalid if its decision does not match its blockers, a required detail is missing or vague, or a place or quote fails the check above. The factory then tells the Approver once which entry, field and rule failed, without repeating private text. The Approver may correct or withdraw entries once and may not add blockers. If the submission is still invalid, or if every blocker is withdrawn, the review ends as an error.
- A review that ends as an error records no decision, posts no blocker and does not allow a merge. It can be retried like any other review error. Every other review records exactly one decision.
- Ordinary code characters in a blocker, such as `@` or a backtick, are shown safely and do not invalidate the review. Published text cannot create links, mentions or formatting of its own.
- The comment starts with the decision and the number of blockers, then lists the blockers by severity. The details required above are labelled, so that the author can act on each blocker without asking a question.
- On a new version, the Approver receives the earlier blockers from the trusted bot's own comment. It checks them against the new version and then reviews everything again. If one is still open, the comment says what still fails or is still missing now. An earlier comment is never treated as an approval or an instruction.
- For tracked task reviews only, this replaces the rules in SPEC-041, SPEC-054 and SPEC-058 that require fixed wording or forbid file paths, quotes and the reviewer's own words. Other rules stay, including blocked rejected commits, independent checks, merge rules and decision-only comments on verified product pull requests.
- Tests check the comment or error that the author actually receives for every example above. A correct decision with a vague, wrong or incomplete explanation fails.
