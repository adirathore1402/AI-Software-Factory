# SPEC-053-r1

## Product ask

For the factory changes I name, show how long each of these steps took and which one took longest: spec review, Issue creation, coding, code review and release.

## Tests

- Change A: its spec PR opens at 10:00 and merges at 10:05. Its Issue is created at 10:06. Its first PR opens at 10:30 and merges at 11:10. Its only release run ends at 11:20. The report shows spec review 5 minutes, Issue creation 1, coding 24, code review 40 and release 10, and names code review as the longest.
- Change B: spec review took 3 minutes, Issue creation 1 and coding 60, and its PR is still open. The report shows the code review time so far as "Unfinished" and release as "Not started", and names coding as the longest.
- I name A and B together. The report shows both, then the totals: coding 84 minutes from 2 changes, code review 40 from 1, release 10 from 1, spec review 8 from 2 and Issue creation 2 from 2.
- I name A and a spec that is not merged. The report shows A as usual and the other spec as "Not confirmed" without times.

## Acceptance criteria

- I name one or more merged specs. Each task of a named spec is one change. For each change, show the start, end and elapsed time of the five steps in the order of the ask. Spec review is from opening to merging the spec PR. Issue creation is from that merge to the creation of the task Issue. Coding is from that creation to opening the first PR from the task's branch. Code review is from that opening to merging a PR from that branch. Release is from that merge to the end of the last release run for the merged commit, whatever its result.
- Show a step that has started but not ended as "Unfinished" with its time so far. Show a step whose previous step has not ended as "Not started". If the merged commit has no release run, show "No release run found". If a time should exist but cannot be read, show "Unavailable", never zero or a guess.
- For each change, name the finished step that took longest, or all of them if equal. For several changes, also show the total time of each step and how many changes it counts, longest total first. Use only finished steps with a known time. Count a spec review shared by several tasks once.
- Find the Issue and PRs from the factory's own task records. If a spec is not merged or its records disagree, show its name as "Not confirmed" without times, leave it out of the totals and still show the other changes.
- The report runs only when I ask, makes no changes on GitHub and calls no agent. It shows only fixed wording, spec and task numbers, step names, times, counts and links to the Issue, PRs and release runs. It never shows people's names, Issue or PR text, or log content. The README explains how to run it, what each step means and that coding includes time when nobody was working.
