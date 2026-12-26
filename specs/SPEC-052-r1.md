# SPEC-052-r1

## Product ask

When a factory run ends, show me on the Issue what the agents finished and, if the run stopped, why it stopped and what I should do next.

## Tests

- The first try fails its tests and the second is approved. The comment lists the plan, the failed first try, the passed tests and the approval, and links to the PR.
- The Developer agent changes nothing. The comment lists the plan, says that no code was changed, asks me to clarify the Issue and links to the run.
- The run stops and its record is missing. The comment says that the results are not available and the reason is not known, links to the run and asks me to check its log.

## Acceptance criteria

- The agents' job records each result as it happens. When the run ends, the progress comment lists the recorded results in this order: the plan was made, each failed try, the tests passed, the Reviewer agent approved. A result that did not happen is left out. Each failed try shows its number and one cause: broken file rules, failed tests, or changes requested by the Reviewer agent. A try that passed its tests but needs changes is listed only as a failed try. Above the results, the comment shows how the run ended: PR opened with a link to the PR, or stopped with a link to the run.
- When a run stops, show the one recorded reason that ended it. Ask the owner to clarify the Issue and add `ready` again when the safety check refused it, there was no usable plan, no code changed, all tries were used, or the Reviewer agent refused it. For used tries, also show the cause of the last one. Ask the owner to add `ready` again when an agent gave no clear decision or the Azure service had a problem. When the code was approved but no PR was opened, ask the owner to check the run log. When no reason was recorded, say that it is not known and ask the owner to check the run log.
- If the record is missing, has an unknown entry, or has entries that cannot follow each other in one run, show none of it. Say instead that the results are not available. If that run stopped, also say that the reason is not known and ask the owner to check the run log. If it opened a PR, still show the PR as opened. A problem with the record never stops the build or the PR.
- Use only fixed wording, try numbers and links. Never show Issue text, agent replies, test output or error text. The job that runs the agents still cannot write to the Issue. Explain the results and the stop reasons in the README.
