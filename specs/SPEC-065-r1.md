# SPEC-065-r1

## Product ask

If I close or edit a product Issue by mistake, pause its factory PR instead of rejecting the commit. Tell me on the Issue how to restore the request and retry the same commit.

## Tests

- I close the Issue before review. The review stops without a verdict. I reopen the unchanged Issue and start the approval workflow again. The same commit goes to the Approver.
- I edit the Issue after approval. The merge stops. The progress comment tells me how to restore the request and retry. A retry before I restore it does not reach the Approver.
- The Approver rejected the commit before I edited the Issue. Restoring the request does not clear that rejection.

## Acceptance criteria

- When review checks a factory-built product PR against its recorded request, pause if the Issue is closed or no longer matches that request. A match requires the same Issue, author, title and body. A pause stops before the Approver is called and records a review error, not an approval or a rejection.
- Check again before merging, even after approval. A closed or mismatched Issue prevents the merge. At either check, update the existing progress comment for that PR to explain the pause. Tell me to reopen the Issue if closed, restore the original title and body and restart the linked approval workflow with the PR number. Never quote the request or replace progress for newer work.
- Once the original Issue is open and matches again, restarting the approval workflow can review the same commit without a code change. Restoring the Issue does not itself approve or merge anything.
- A previous rejection still blocks that commit. A missing or invalid request record, wrong PR link or unrelated commit still blocks review and merge. Keep all existing safety, test and approval requirements.
