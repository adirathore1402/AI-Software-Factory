"""Show how long each step of tracked factory changes took, reading GitHub records only.

python factory/step_times.py SPEC-053-r1 [SPEC-054-r1 ...]
"""

import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from activity import CLOSING_WORD, OWNER, URL, linked_task, revision
from checks import Problem
from github_api import api, api_list
from project import FACTORY, read_project
from spec_issues import load_spec, require
from specs import FACTORY_REPO

KEY = re.compile(r"SPEC-[0-9]{3}-r[1-9][0-9]{0,3}")
STEPS = ("Spec review", "Issue creation", "Coding", "Code review", "Release")
FINISHED, UNFINISHED, UNAVAILABLE = "Finished", "Unfinished", "Unavailable"
NOT_STARTED, NO_RELEASE = "Not started", "No release run found"
RUNNING = {"queued", "in_progress", "waiting", "pending", "requested"}
# A failed read says nothing about the records. Wrong or conflicting ones raise the other errors.
NO_ANSWER = (subprocess.SubprocessError, OSError, json.JSONDecodeError)
UNREADABLE = (Problem, SystemExit, AttributeError, LookupError, TypeError, ValueError, *NO_ANSWER)


class Conflict(Problem):
    """The factory's own records disagree about a change."""


@dataclass
class Step:
    name: str
    state: str
    start: datetime | None = None
    end: datetime | None = None

    def elapsed(self, now):
        end = now if self.state == UNFINISHED else self.end
        return end - self.start if self.start and end and self.start <= end else None


@dataclass
class Change:
    key: str
    task: str
    steps: list[Step]
    links: list[str] = field(default_factory=list)


def moment(value):
    """Return the time GitHub recorded, or None if it cannot be read."""
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    except (TypeError, ValueError):
        return None


def finished(name, start, end):
    # An end before its start means that one of the records is wrong.
    known = start and end and start <= end
    return Step(name, FINISHED if known else UNAVAILABLE, start, end)


def number(item, key="number"):
    require(type(item[key]) is int and item[key] > 0, "Invalid GitHub number")
    return item[key]


def merged_spec(key):
    """Return (merge commit, spec) for the one commit that put this spec on main."""
    commits = api(f"commits?path=specs/{key}.md&sha=main&per_page=2")
    require(len(commits) == 1, "Spec not merged exactly once")
    sha = revision(commits[0]["sha"])
    return sha, load_spec(key, sha)


def spec_review(sha):
    """Return the spec review step and a link to its PR."""
    pulls = [pull for pull in api(f"commits/{sha}/pulls")
             if pull["merge_commit_sha"] == sha and pull["base"]["ref"] == "main" and pull["merged_at"]]
    require(len(pulls) == 1, "Expected one merged spec PR")
    link = f"Spec PR [#{number(pulls[0])}]({URL}/pull/{pulls[0]['number']})"
    return finished(STEPS[0], moment(pulls[0].get("created_at")), moment(pulls[0]["merged_at"])), link


def task_issue(key, part, sha):
    """Return (whether the factory began creating the Issue, the Issue or None if its link is not recorded)."""
    prefix = f"tags/factory-task/{key}/{part}/"
    refs = api(f"git/matching-refs/{prefix}")
    require(all(ref["object"]["sha"] == sha for ref in refs), "Task record points at another revision")
    if [ref["ref"] for ref in refs] in ([], [f"refs/{prefix}claim"]):
        return bool(refs), None
    pin, issue = linked_task(key, part)
    require(pin == sha, "Task record points at another revision")
    return True, issue


def task_pulls(branch, issue):
    """Return the PRs from the task's branch in this repository, oldest first."""
    pulls = []
    for pull in api_list(f"pulls?state=all&head={OWNER}:{branch}&per_page=100"):
        # A deleted fork has no source left, so its PR is not from this repository.
        source = (pull["head"]["repo"] or {"full_name": ""})["full_name"]
        if source.casefold() == FACTORY_REPO.casefold() and pull["head"]["ref"] == branch:
            visible = re.sub(r"<!--.*?-->", "", pull["body"] or "", flags=re.DOTALL)
            if set(re.findall(rf"{CLOSING_WORD}\s+#(\d+)", visible)) != {str(issue)}:
                raise Conflict("A PR from the task's branch does not close exactly the task's Issue")
            pulls.append(pull)
    return sorted(pulls, key=number)


def release(start, sha):
    """Return the release step and a link to each release run of the merged commit."""
    # PROJECT_DIR can point at another project, but this report is about the factory's own repository.
    workflows = {f".github/workflows/{name}" for name in read_project(FACTORY.parent).releases}
    runs = [run for run in api_list(f"actions/runs?head_sha={revision(sha)}&per_page=100", "workflow_runs")
            if run["path"].split("@")[0] in workflows]
    if not runs:
        return Step(STEPS[4], NO_RELEASE, start), []
    runs.sort(key=lambda run: number(run, "id"))
    links = [f"Release run [{run['id']}]({URL}/actions/runs/{run['id']})" for run in runs]
    states = {run.get("status") for run in runs}
    if states & RUNNING:
        return Step(STEPS[4], UNFINISHED, start), links
    if states != {"completed"}:
        return Step(STEPS[4], UNAVAILABLE, start), links
    ends, limits = [], []
    for run in runs:
        # A run's own update time can change later. Its jobs keep the time they ended.
        # Naming the attempt keeps a re-run that starts now out of this result.
        try:
            jobs = api_list(f"actions/runs/{run['id']}/attempts/{number(run, 'run_attempt')}/jobs?per_page=100", "jobs")
            times = [moment(job["completed_at"]) for job in jobs]
        except UNREADABLE:
            times = []
        if times and None not in times:
            ends.append(max(times))
        else:
            limits.append(moment(run.get("updated_at")))
    last = max(ends, default=None)
    # A run cannot end after its last update, so one with an unknown end matters only if that is later.
    if last and any(limit is None or limit > last for limit in limits):
        last = None
    return finished(STEPS[4], start, last), links


def measure(key, part, sha, review, spec_link):
    links = [spec_link] if spec_link else []
    try:
        claimed, issue = task_issue(key, part, sha)
    except NO_ANSWER:
        claimed, issue = True, None
    if issue is None:
        # Once claimed, the Issue can exist before its link does, so its time is not known.
        first, rest = (UNAVAILABLE, UNAVAILABLE) if claimed else (UNFINISHED, NOT_STARTED)
        return Change(key, part, [review, Step(STEPS[1], first, review.end),
                                  *(Step(name, rest) for name in STEPS[2:])], links)
    links.insert(0, f"Issue [#{issue['number']}]({URL}/issues/{issue['number']})")
    created = moment(issue.get("created_at"))
    steps = [review, finished(STEPS[1], review.end, created)]
    try:
        pulls = task_pulls(f"task/{key}/{part}", issue["number"])
    except Conflict:
        raise
    except UNREADABLE:
        return Change(key, part, [*steps, Step(STEPS[2], UNAVAILABLE, created),
                                  *(Step(name, UNAVAILABLE) for name in STEPS[3:])], links)
    if not pulls:
        return Change(key, part, [*steps, Step(STEPS[2], UNFINISHED, created),
                                  *(Step(name, NOT_STARTED) for name in STEPS[3:])], links)
    links.extend(f"PR [#{pull['number']}]({URL}/pull/{pull['number']})" for pull in pulls)
    opened = moment(pulls[0].get("created_at"))
    steps.append(finished(STEPS[2], created, opened))
    # A PR merged into another branch has not put the change on main.
    merged = [pull for pull in pulls if pull["merged_at"] and pull["base"]["ref"] == "main"]
    if not merged:
        return Change(key, part, [*steps, Step(STEPS[3], UNFINISHED, opened), Step(STEPS[4], NOT_STARTED)], links)
    first = min(merged, key=lambda pull: pull["merged_at"])
    landed = moment(first["merged_at"])
    steps.append(finished(STEPS[3], opened, landed))
    try:
        step, runs = release(landed, first["merge_commit_sha"])
    except UNREADABLE:
        step, runs = Step(STEPS[4], UNAVAILABLE, landed), []
    return Change(key, part, [*steps, step], [*links, *runs])


def changes(key):
    """Return one change per task, or None if the spec is not merged or its records disagree."""
    try:
        sha, spec = merged_spec(key)
        try:
            review, link = spec_review(sha)
        except NO_ANSWER:
            review, link = Step(STEPS[0], UNAVAILABLE), None
        return [measure(key, part, sha, review, link) for part in spec.tasks]
    except NO_ANSWER:
        # Without the spec its tasks are not known, so it is shown once.
        return [Change(key, "", [Step(name, UNAVAILABLE) for name in STEPS])]
    except UNREADABLE:
        return None


def minutes(elapsed):
    whole, seconds = divmod(int(elapsed.total_seconds()), 60)
    return f"{whole} min {seconds} s" if seconds else f"{whole} min"


def row(step, now):
    if step.state == NOT_STARTED:
        return f"| {step.name} | - | - | {step.state} |"
    start = f"{step.start:%Y-%m-%d %H:%M:%S}" if step.start else UNAVAILABLE
    if step.state == NO_RELEASE:
        return f"| {step.name} | {start} | - | {step.state} |"
    end = f"{step.end:%Y-%m-%d %H:%M:%S}" if step.end else UNAVAILABLE
    elapsed = step.elapsed(now)
    time = minutes(elapsed) if elapsed is not None and step.state != UNAVAILABLE else UNAVAILABLE
    if step.state == UNFINISHED:
        end = UNFINISHED
        time += " so far" if elapsed is not None else ""
    return f"| {step.name} | {start} | {end} | {time} |"


def longest(steps, now):
    done = [step for step in steps if step.state == FINISHED]
    if not done:
        return "Longest finished step: none yet"
    top = max(step.elapsed(now) for step in done)
    names = ", ".join(step.name for step in done if step.elapsed(now) == top)
    return f"Longest finished step: {names} ({minutes(top)})"


def totals(measured, now):
    rows = []
    for index, name in enumerate(STEPS):
        # Tasks of one spec share its review.
        steps = {(change.key, index and change.task): change.steps[index] for change in measured}
        times = [step.elapsed(now) for step in steps.values() if step.state == FINISHED]
        rows.append((sum(times, timedelta()), len(times), name))
    rows.sort(key=lambda item: (item[1] == 0, -item[0]))
    return ["## Totals of finished steps", "", "| Step | Total time | Changes counted |", "| --- | --- | --- |",
            *(f"| {name} | {minutes(total) if count else '-'} | {count} |" for total, count, name in rows)]


def report(keys, now=None):
    found = {key: changes(key) for key in keys}
    now = now or datetime.now(UTC)
    lines = []
    for key, measured in found.items():
        if measured is None:
            lines += [f"## {key}", "", "Not confirmed", ""]
        for change in measured or []:
            lines += ["## " + " / ".join(filter(None, (change.key, change.task))), "",
                      *([" | ".join(change.links), ""] if change.links else []),
                      "| Step | Start (UTC) | End (UTC) | Time |", "| --- | --- | --- | --- |",
                      *(row(step, now) for step in change.steps), "", longest(change.steps, now), ""]
    measured = [change for group in found.values() for change in group or []]
    if len(measured) > 1:
        lines += totals(measured, now)
    return "\n".join(lines).strip()


def main():
    keys = list(dict.fromkeys(sys.argv[1:]))
    if not keys or not all(KEY.fullmatch(key) for key in keys):
        raise SystemExit("Usage: python factory/step_times.py SPEC-001-r1 [SPEC-002-r1 ...]")
    if os.environ.get("GH_REPO") != FACTORY_REPO or os.environ.get("GH_HOST", "github.com") != "github.com":
        raise SystemExit(f"Set GH_REPO to {FACTORY_REPO} on github.com.")
    try:
        # Without this, a failed sign-in would look like unconfirmed specs.
        api("git/ref/heads/main")
    except UNREADABLE:
        raise SystemExit("Cannot read the repository. Check that gh is signed in with access to it.") from None
    print(report(keys))


if __name__ == "__main__":
    main()
