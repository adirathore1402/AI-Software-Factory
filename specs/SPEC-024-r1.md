# SPEC-024-r1

## Product ask

Let all six agents use structured GitHub tools to find evidence, recover from simple mistakes and explain why an investigation stopped.

## Tests

- Ask each agent how approved specifications become Issues without naming files. Expect actual tool calls, discovery of the implementation and citations to lines read at the run commit. A search match alone must not count as evidence.
- Search for a term that has no matches, or request a file before discovering its parent. Expect useful feedback and a chance to choose another read. Repeat a read and expect no duplicate fetch. After twelve attempts expect no further calls and an explicit limit message.
- Select an Issue, a pull request and its checks. Expect each requested live record to be read and linked. Try an unselected record, another repository or a write. Expect no such operation, no credentials and no change to approval.
- Ask about an unknowable future event. Expect insufficient evidence, distinct from an unavailable connection or an exhausted budget. Run ordinary jobs and expect their original formats without any GitHub operations requested by the agents.

## Acceptance criteria

- Each deployed agent can call structured read-only GitHub tools for discovery, pinned source and explicitly selected live records. Only reads through GitHub MCP can support citations.
- Provide actionable feedback for empty searches, undiscovered paths and duplicate reads within the existing twelve-attempt and context limits. Distinguish missing evidence, limit exhaustion and access failure without logging private inputs.
- Keep credentials and authorization with the host. Preserve ordinary role behavior, independent checks and trusted publication.
