# SPEC-024-r1

## Product ask

Let all six agents use structured GitHub tools to find evidence, recover from simple mistakes and explain why an investigation stopped.

## Tests

- Ask each agent how approved specifications become Issues without naming files. Expect actual tool calls, discovery of the implementation and citations to lines read at the run commit. A search match alone must not count as evidence.
- Search for a term with no matches. Expect a suggestion to try another term or browse. Ask for an undiscovered file and expect guidance to list the parent. Repeat a successful read and expect a reminder to use the supplied result without another fetch. In each case a valid next read can still supply evidence.
- Spend twelve attempts without finishing and request another read. Expect an attempt-limit message and no thirteenth read. Exceed 80,000 characters of conversation and expect a context-limit message before another model call.
- Select an Issue, a pull request and its checks. Expect each requested live record to be read and linked. Try an unselected record, another repository or a write. Expect no such operation, no credentials and no change to approval.
- Ask about an unknowable future event and expect insufficient evidence. Disconnect GitHub MCP and expect an access failure without a fallback. Use a unique private question in a controlled test. Expect no question, search terms or source contents in logs.
- Run ordinary planning, coding, safety checks and reviews. Expect their original formats without agent tool execution. An advisory answer from the Approver must not pass a required check, publish a change or merge a PR.

## Acceptance criteria

- Each deployed agent can call structured read-only GitHub tools for discovery, pinned source and explicitly selected live records. Only reads through GitHub MCP can support citations.
- Provide actionable feedback for empty searches, undiscovered paths and duplicate reads within the existing twelve-attempt and context limits. Distinguish missing evidence, limit exhaustion and access failure without logging private inputs.
- Keep credentials and authorization with the host. Preserve ordinary role behavior, independent checks and trusted publication.
