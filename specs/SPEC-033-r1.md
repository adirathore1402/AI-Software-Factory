# SPEC-033-r1

## Product ask

Give the Approver one read-only tool, get_task_context, to look up the approved requirements for the factory task under review.

## Tests

- Review a tracked task that requires an empty report to show zero. Edit the Issue to say blank. Check that the factory does not add requirements to the opening message. The Approver calls get_task_context, receives the original zero requirement and asks for changes if the report is blank.
- For a spec with two tasks, review the second. Expect the spec and task identifiers, approved goal, available examples and only the second task's criteria. A call asking for the first task must return no data.
- Try the lookup as the Reviewer and during an Approver question. Expect no task data. A normal question, a spec review and a product review must still finish without this lookup.
- Try to approve without calling the tool, with a broken task link and after a failed call. Each must block approval, even after a previous successful review. Check successful and failed call logs for the tool name and outcome but not a distinctive phrase in the approved goal.
- With correct work and complete evidence, a successful lookup followed by approval should pass review. Check that the lookup itself changes no records or statuses. A changes request after the same lookup must still block approval and a failing test must still block merging.

## Acceptance criteria

- Only the Approver reviewing a tracked factory task can use get_task_context. The review determines the task. Requests for another task return no data. Other reviews and questions continue without the tool.
- Instead of adding requirements to the opening message, the factory returns the approved spec and task identifiers, goal, available test examples and only the assigned criteria through the tool. The Approver judges the change against these, not edited Issue text.
- A wrong link, missed or failed lookup blocks approval. Each review needs its own successful lookup. Log the tool name and outcome for calls without logging the returned requirements.
- The lookup is read-only. A successful lookup allows a normal review decision, not automatic approval. A rejection still blocks approval and failed tests still block merging.
