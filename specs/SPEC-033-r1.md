# SPEC-033-r1

## Product ask

Give the Approver one read-only tool, get_task_context, to look up the approved requirements for the factory task under review.

## Tests

- Review a tracked task that requires an empty report to show zero. Change the Issue text to say the report should be blank. Check that the Approver calls the tool, receives the original zero requirement and asks for changes if the report is blank.
- Give the task one of two criteria from the same spec. Check that the tool returns the approved goal, examples and only the assigned criterion. Ask for a different task and expect no data.
- Try to approve without a successful lookup, including when the task link is wrong or the lookup fails. Expect no approval.
- Review a new spec and a product change, then ask a general question. None should use this tool or need it to finish.

## Acceptance criteria

- Only the Approver can use get_task_context, and only while reviewing a tracked factory task. The review determines the task, not the model.
- The tool supplies the approved spec and task identifiers, goal, available test examples and assigned criteria instead of relying on requirements copied into the initial review request.
- A tracked task cannot pass review without a successful lookup for that review. The run shows the tool name and outcome without logging the returned requirements.
- The tool cannot change anything or grant approval. Existing checks on task identity, review decisions and merging still apply.
