# SPEC-053-r1

## Product ask

Show how long each factory change I name spent in spec review, Issue creation, coding, code review and release, with its rejected commits, failed test runs and AI review cost, and compare several changes to show which step is slowest.

## Acceptance criteria

- I name each change by its merged spec, such as SPEC-053-r1. For each task of that spec, show the start, end and elapsed time of five steps. Spec review starts when the spec PR is opened and ends when it is merged. Issue creation starts at that merge and ends when the task Issue is created. Coding starts when the Issue is created and ends when the first PR from the task's branch is opened. Code review starts when that first PR is opened and ends when a PR from that branch is merged. Release starts at that merge and ends when the last release run for the merged commit ends.
- If a step has started but not ended, show its time so far and mark it unfinished. If the step before it has not ended, show "Not started". If the merged commit has no release run, show "No release run found" and no release time. A failed or cancelled release run still ends the step, and its result is shown.
- For spec review and code review, also show how much of the time at least one test or Approval bot run was in progress, counting overlapping runs once. Show the rest as time without checks, and never call it idle, because someone may have been working.
- Show the number of commits the Approval bot rejected and the number of failed test runs, for the spec PR and for each PR from the task's branch, including PRs closed without merging. Count a commit once however often it was rejected, and count every failed attempt of a test run.
- Show the AI review cost of the Approval bot runs on those same PRs: for each agent, the number of calls, the input and output tokens and the estimated cost recorded by the factory. When the factory recorded both a short and a long context estimate, show both.
- For each task, name its slowest finished step. For several changes, show each one and then, for each step, the total time across all finished steps of that kind and how many were counted, slowest first. Also show the total rejected commits, failed test runs and AI review cost across them. Count a spec review or PR shared by several tasks once in every total.
- If a step has happened or a result should exist but its value cannot be read, or its log has expired, show "Unavailable", never zero or a guess. Mark every total that needs it as incomplete and show how many values are missing. "Not started" and "No release run found" are results, not missing values.
- Use the factory's own task records to find the Issue and PRs of a spec. If the spec is not merged or its records disagree, show its name with "Not confirmed" and no figures, leave it out of the totals and still show the other changes.
- The report runs only after I explicitly ask for it, only reads, makes no changes on GitHub and calls no agent.
- The report contains only fixed wording, spec and task numbers, step and agent role names, results, times, counts, costs, and links to the Issue, PRs and release runs. It never includes people's names, Issue or PR text, agent replies or other log content.
- The README explains how to run the report, what each step means and what the report cannot measure.
