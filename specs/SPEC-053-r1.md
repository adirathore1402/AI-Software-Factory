# SPEC-053-r1

## Product ask

For the factory changes I name, show how long each of these steps took and which one took longest: spec review, Issue creation, coding, code review and release.

## Acceptance criteria

- I name one or more merged specs, such as SPEC-053-r1. The report shows the five steps for each task of those specs, in the order listed in the ask, with the start, end and elapsed time of each step.
- Spec review starts when the spec PR is opened and ends when it is merged. Issue creation starts at that merge and ends when the task Issue is created. Coding starts when the Issue is created and ends when the first PR from the task's branch is opened. Code review starts when that first PR is opened and ends when a PR from that branch is merged. Release starts at that merge and ends when the last release run for the merged commit ends, whatever its result.
- A step that has started but not ended shows its time so far and is marked "Unfinished". A step whose previous step has not ended shows "Not started". If the merged commit has no release run, the release step shows "No release run found" and no time.
- For each task, the report names the finished step with the longest elapsed time. If two or more are equal, it names all of them.
- When I name more than one task, the report also shows the total time of each step across all the tasks and how many tasks were counted, longest total first. These totals include only finished steps. A spec review shared by several tasks is counted once.
- A time that should exist but cannot be read shows "Unavailable", never zero or a guess. That step is left out of the longest step and the totals, and the report says how many were left out for this reason.
- The report finds the Issue and PRs of a spec from the factory's own task records. If a spec is not merged or its records disagree, the report shows its name with "Not confirmed" and no times, leaves it out of the totals and still shows the others.
- The report runs only when I ask for it, only reads, makes no changes on GitHub and calls no agent.
- The report contains only fixed wording, spec and task numbers, step names, times, counts, and links to the Issue, PRs and release runs. It never includes people's names, Issue or PR text, or log content.
- The README explains how to run the report, what each step means and that coding time includes any time when nobody was working.
