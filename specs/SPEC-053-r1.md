# SPEC-053-r1

## Product ask

Show me how long each stage of a tracked factory change took, how often it was repeated and what its reviews cost, for one change or several together, so I can find where the process is slow.

## Acceptance criteria

- For each change I name by its spec, show these stages in order with their start, end and elapsed time: the spec PR, from opened to merged; the handoff, from that merge to the task Issue being created; preparing the code, from then to the first implementation PR being opened; the implementation, from then to an implementation PR being merged; and each release run of the merged commit, from created to finished. Link to the Issue, every PR and every release run. If a stage has started but not finished, show the time so far and mark it unfinished. If it has not started, say so. If no release run exists for the merged commit, say that none was found.
- Split the time of the spec PR and implementation stages into the time when at least one test or Approval bot run for those PRs was in progress, and the rest. Count overlapping runs once. Call the rest time without checks, never idle time, because someone may have been working.
- For each PR, show how many commits the Approval bot rejected and how many test runs failed. Count only results recorded by the factory's own checks, never comments.
- For the reviews of the change's PRs, show for each agent the number of calls, their total duration, their input and output tokens, and the recorded short and long context cost estimates. If a review run's record is no longer available, or a call has no token count or cost estimate, mark the affected total as incomplete and show how many runs or calls are missing from it. Never show a missing value as zero.
- For several changes, show the figures for each one, then the total time for each stage across them with the number of changes counted, longest first. Leave unfinished stages out of these totals.
- Confirm the spec, the Issue and the PRs from the factory's own task records, not from what a PR says about itself. If a change cannot be confirmed, name its spec, show no figures for it, leave it out of the totals and still show the others.
- Run on request and only read. Change nothing on GitHub and call no agent. Show only fixed wording, spec numbers, agent role names, times, counts, cost estimates and links. Never show people's names, Issue or PR text, agent replies or any other log content. Explain in the README how to run it, what each stage means and what it cannot measure.
