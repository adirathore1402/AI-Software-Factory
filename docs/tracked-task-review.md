# How tracked tasks are reviewed

On tracked factory tasks the Approver calls `get_task_context` without arguments before `submit_task_review`. The normal test and merge checks still apply.

For other review modes, see [ordinary and specification reviews](review-reports.md).

## What a blocker shows

- The exact place with a quote, or what is absent and which files were searched.
- The input and result, what is required, the harm, the smallest fix and one check with its expected result.

The factory confirms each place and quote. It refuses general phrases like "a mismatch" ([the word rules](../factory/vague.py)). It cannot tell whether a claim is true.

Places with secrets or other private text are shown only by number. Files are numbered from one in the order of the diff, and line numbers refer to the new version.

## How a review ends

- `APPROVE` with no blockers passes. Up to three questions may be listed. They do not block.
- `CHANGES` lists at least one blocker, most severe first. On the next version the Approver checks each earlier blocker again and then reviews everything. If a review stops before that, for example after an edit to the description, the comment keeps the list.
- An invalid submission gets one correction. It may fix or withdraw blockers but not add any. If it is still invalid, or no blocker is left, the review ends as an error without a decision and can be run again.
