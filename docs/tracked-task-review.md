# How tracked tasks are reviewed

On tracked factory tasks the Approver calls `get_task_context` without arguments before `submit_task_review`. The normal test and merge checks still apply.

For other review modes, see [ordinary and specification reviews](review-reports.md).

## What a blocker shows

- The exact place with a quote, or what is absent and which files were searched.
- The input and result, what is required, the harm, the smallest fix and one check with its expected result.

The factory confirms each place and quote. It refuses general phrases like "a mismatch" ([the word rules](../factory/vague.py)). It cannot tell whether a claim is true.

Places with secrets or other private text are shown only by number. Files are numbered from one in the order of the diff, and line numbers refer to the new version.

## Where a blocker appears

One summary comment names the reviewed commit, the decision and every current blocker. A new blocker also gets a review thread on its first changed line that is safe to show. The thread then has the details and the summary links to it.

A blocker stays in the summary, in full, if it has no such line or GitHub refuses the threads. It needs no resolution.

A blocker keeps its number. On the next commit the bot replies in its thread that it is fixed, withdrawn or what still fails. If the thread was already resolved but the problem remains, a new thread links to it.

## How to answer

1. Fix every place that the blocker names and run its check.
2. Reply in the thread with the commit and the actual result, then resolve it. If the check fails or you disagree, say why and leave it open.
3. For a blocker without a thread, put the same in the pull request description.
4. Push the fixes together. A rejected commit stays rejected, so a correction to the title or description also needs a new commit.

Only the next review decides whether a blocker is fixed. A reply or a resolved thread does not.

## What happens to threads before a merge

After approval the merge job resolves the bot's own threads of fixed and withdrawn blockers. It never resolves a thread that a person opened. If someone replies after the bot marked a blocker, the thread stays open, or is opened again, until a person resolves it. Then choose **Re-run jobs** on the `merge` job only. The same commit needs no new review.

If posting the review is interrupted, run the failed job again. It posts only what is missing.

## How a review ends

- `APPROVE` with no blockers passes. Up to three questions may be listed. They do not block.
- `CHANGES` lists at least one blocker, most severe first. On the next version the Approver must give each earlier blocker one result, even those already marked fixed, and then reviews everything. If a review stops before that, for example after an edit to the description, the comment keeps the list.
- An invalid submission gets one correction. It may fix or withdraw blockers but not add any, except an earlier one that was left out. If it is still invalid, or no blocker is left, the review ends as an error without a decision and can be run again.
