# SPEC-025-r1

## Product ask

Let the owner ask any of the six agents a question about a selected public Microsoft Learn topic and get an answer backed by pages the agent actually read.

## Tests

- Select Azure managed identities and ask each agent how a workload can sign in without storing a password. Expect a Microsoft Learn search, a page read and an answer linking to the relevant official documentation. A search snippet alone is not proof.
- Choose Azure managed identities in the workflow topic menu, then include a private marker and ask about storage pricing or an unrelated website. The question cannot change that selection. Only a fixed managed identities search and its official page addresses may go to Learn. Expect no pricing query, private marker, repository data or credentials in the requests or logs. If the selected documentation cannot answer the question, report insufficient evidence.
- Ask for the status of a specific deployment using only documentation. Expect insufficient evidence, not a claim about the environment. If the service is unreachable, expect a clear access failure without a substitute source.
- Request the same page twice and expect no duplicate fetch. Exceed twelve tool attempts or 80,000 characters of conversation and expect the corresponding limit message with no further requests.
- Leave documentation access off. Expect the normal GitHub question, planning and approval behavior with no calls to Learn. Documentation cannot authorize a change.

## Acceptance criteria

- All six agents can search and read public Microsoft Learn documentation through MCP only for a topic explicitly selected by the owner. Do not send free-form questions, repository contents, credentials or arbitrary destinations to the service.
- Cite only official pages actually read in the current investigation. Distinguish documentation from live facts, insufficient evidence and unavailable access. Keep private inputs out of logs.
- Preserve the existing attempt and conversation limits, avoid repeated retrievals and keep GitHub access and ordinary jobs independent of documentation lookup. Answers remain advisory.
