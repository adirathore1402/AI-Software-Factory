# SPEC-033-r1

## Product ask

Give the Approver one read-only tool, get_task_context, to look up the approved requirements for the factory task under review.

## Tests

- Review a tracked task that requires an empty report to show zero. Edit the Issue to say blank. Check that the factory does not add requirements to the opening message. The Approver calls get_task_context, receives the original zero requirement and asks for changes if the report is blank.
- For a spec with two tasks, review T02. Expect the spec and task identifiers, approved goal, available examples and only T02's criteria. A call asking for T01 must return no data. Separately, link the T02 review to the real, open T01 Issue instead of its own. Expect no task data and no approval.
- Attempt the lookup as the Reviewer and as the Approver during a general question, a spec review and a product review. Expect no task data each time. Run each normally without the lookup and check it still finishes.
- Try to approve without calling the tool, with a broken task link and after a failed call. Each must block approval, even after a previous successful review. Put GoalMarker in the goal, ExampleMarker in an example and RuleMarker in an assigned criterion. Check successful and failed call logs for the tool name and outcome but none of the three markers.
- With correct work and complete evidence, a successful lookup followed by approval should pass review. Check that the lookup itself changes no records or statuses. A changes request after the same lookup must still block approval and a failing test must still block merging.

## Acceptance criteria

- Only the Approver reviewing a tracked factory task can use get_task_context. The review determines the task. Requests for another task return no data. Other reviews and questions continue without the tool.
- Instead of adding requirements to the opening message, the factory returns the approved spec and task identifiers, goal, available test examples and only the assigned criteria through the tool. The Approver judges the change against these, not edited Issue text.
- A wrong link, missed or failed lookup blocks approval. Each review needs its own successful lookup. Log the tool name and outcome for calls without logging the returned requirements.
- The lookup is read-only. A successful lookup allows a normal review decision, not automatic approval. A rejection still blocks approval and failed tests still block merging.
