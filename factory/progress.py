"""Show where an Issue is, in one comment on the Issue. Runs on GitHub only.

python factory/progress.py waiting|working|opened|stopped

The comment is built only from the fixed text below and links to the run and the PR.
The workflow runs the updates for an Issue one at a time.
"""

import os
import re
import sys

from github_api import BOT_LOGIN, api, api_list

# The hidden first line has the number of the run that wrote the comment.
MARK = re.compile(r"<!-- factory-progress ([0-9]+) -->\n")
STATES = {
    "waiting": ("⏸️ **Waiting to start**", "Add the `ready` label to start the work."),
    "working": ("⏳ **Working** in [this run]({run})", "Nothing for you to do."),
    "opened": ("✅ **PR opened**: [open PR #{number}]({pr})", "Follow the PR from here."),
    "stopped": ("⛔ **Stopped** in [this run]({run})", "Check the end of the run log for the reason."),
}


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
    body = f"<!-- factory-progress {0 if waiting else order} -->\n### Factory progress\n\n{now}\n\n**Next:** {step}"
    if comment:
        api(f"issues/comments/{comment}", "--method", "PATCH", "--raw-field", f"body={body}")
    else:
        api(f"issues/{issue}/comments", "--method", "POST", "--raw-field", f"body={body}")


if __name__ == "__main__":
    main()
