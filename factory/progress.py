"""Show where an Issue is, in one comment on the Issue. Runs on GitHub only.

python factory/progress.py waiting|working|opened|stopped

The comment is built only from the fixed text below, try numbers and links to the run and the PR.
The workflow runs the updates for an Issue one at a time.

The job that runs the agents cannot write to the Issue. It passes on PROGRESS, a list of fixed
names for what happened, which is checked again here.
"""

import os
import re
import sys

from github_api import BOT_LOGIN, api, api_list
from orchestrator import MAX_RETRIES

# The hidden first line has the number of the run that wrote the comment.
MARK = re.compile(r"<!-- factory-progress ([0-9]+) -->\n")
STATES = {
    "waiting": ("⏸️ **Waiting to start**", "Add the `ready` label to start the work."),
    "working": ("⏳ **Working** in [this run]({run})", "Nothing for you to do."),
    "opened": ("✅ **PR opened**: [open PR #{number}]({pr})", "Follow the PR from here."),
    "stopped": ("⛔ **Stopped** in [this run]({run})", None),
}

FAILED_TRIES = {
    "format": "it broke the file rules",
    "failed": "its tests failed",
    "changes": "the Reviewer agent asked for changes",
}
CLARIFY = "Clarify the Issue, then add the `ready` label again."
AGAIN = "Add the `ready` label again."
CHECK = "Check the end of the run log."
REASONS = {
    "blocked": ("The safety check refused the request or its code.", CLARIFY),
    "no-plan": ("The Planner agent gave no usable plan.", CLARIFY),
    "no-change": ("The Developer agent changed no code.", CLARIFY),
    "retries": ("All {tries} tries were used. On the last one, {cause}.", CLARIFY),
    "refused": ("The Reviewer agent refused the change.", CLARIFY),
    "unclear": ("An agent gave no clear decision.", AGAIN),
    "azure": ("The Azure service had a problem.", AGAIN),
    "not-opened": ("The code was approved, but its PR could not be opened.", CHECK),
    "unknown": ("The reason is not known.", CHECK),
}

# Every order orchestrator.py can record. "tested" comes before "changes", "approved" and "refused".
FAILED = "( format| failed| tested changes)"
RECORD = re.compile(
    "( stop-(blocked|no-plan|unclear|azure))?"
    f"| plan{FAILED}{{0,{MAX_RETRIES}}}( stop-(blocked|no-change|unclear|azure))?"
    f"| plan{FAILED}{{0,{MAX_RETRIES}}} tested( approved| stop-(blocked|refused|unclear|azure))?"
    f"| plan{FAILED}{{{MAX_RETRIES + 1}}}( stop-retries)?"
)


def read_record(state):
    """Return the recorded names, or None if they are missing or not possible in a run that ended so."""
    record = os.environ.get("PROGRESS", "")
    if not record or not RECORD.fullmatch(f" {record}"):
        return None
    names = record.split(" ")
    # Only an approval leads to a PR.
    return names if state == "stopped" or names[-1] == "approved" else None


def results(record):
    if record is None:
        return ["The results are not available."]
    lines = []
    for name in record:
        if name == "plan":
            lines.append("- ✅ Plan made")
        elif name in FAILED_TRIES:
            if name == "changes":
                lines.pop()
            lines.append(f"- 🔁 Try {sum('Try' in line for line in lines) + 1} failed: {FAILED_TRIES[name]}")
        elif name == "tested":
            lines.append("- ✅ Tests passed")
        elif name == "approved":
            lines.append("- ✅ Approved by the Reviewer agent")
    return lines


def stop_reason(record):
    last = record[-1] if record else ""
    if last == "approved":
        return REASONS["not-opened"]
    if not last.startswith("stop-"):
        return REASONS["unknown"]
    reason, step = REASONS[last.removeprefix("stop-")]
    tries = [FAILED_TRIES[name] for name in record if name in FAILED_TRIES]
    return reason.format(tries=len(tries), cause=tries[-1] if tries else ""), step


def find_comment(issue):
    """Return the ID of the progress comment and the number of the run that wrote it, or two zeros."""
    for comment in api_list(f"issues/{issue}/comments?per_page=100"):
        mark = MARK.match(comment["body"])
        if mark and comment["user"] and comment["user"]["login"] == BOT_LOGIN:
            return comment["id"], int(mark[1])
    return 0, 0


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in STATES:
        raise SystemExit("Expected waiting, working, opened or stopped")
    issue, order = os.environ["ISSUE_NUMBER"], int(os.environ["GITHUB_RUN_NUMBER"])
    project = f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GH_REPO']}"
    pr = os.environ.get("PR_NUMBER", "")
    if sys.argv[1] == "opened" and not re.fullmatch("[1-9][0-9]*", pr):
        raise SystemExit("Expected a PR number")

    comment, written_by = find_comment(issue)
    # Every new run has a higher number, so an update from an older run is late.
    # Waiting is always the first state. It never replaces a comment, and 0 lets any run replace it.
    waiting = sys.argv[1] == "waiting"
    if written_by > order or (waiting and comment):
        return
    now, step = STATES[sys.argv[1]]
    now = now.format(run=f"{project}/actions/runs/{os.environ['GITHUB_RUN_ID']}", pr=f"{project}/pull/{pr}", number=pr)
    parts = [f"<!-- factory-progress {0 if waiting else order} -->\n### Factory progress", now]
    if sys.argv[1] in ("opened", "stopped"):
        record = read_record(sys.argv[1])
        if sys.argv[1] == "stopped":
            reason, step = stop_reason(record or [])
            parts.append(reason)
        parts.append("\n".join(results(record)))
    body = "\n\n".join([*filter(None, parts), f"**Next:** {step}"])
    if comment:
        api(f"issues/comments/{comment}", "--method", "PATCH", "--raw-field", f"body={body}")
    else:
        api(f"issues/{issue}/comments", "--method", "POST", "--raw-field", f"body={body}")


if __name__ == "__main__":
    main()
