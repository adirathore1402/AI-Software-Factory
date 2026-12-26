"""Show where an Issue is, in one comment on the Issue. Runs on GitHub only.

python factory/progress.py waiting|working|opened|stopped

The comment is built only from the fixed text below and links to the run and the PR.
"""

import os
import re
import subprocess
import sys

from github_api import BOT_LOGIN, api, api_list

MARK = "<!-- factory-progress -->"
STATES = {
    "waiting": ("⏸️ **Waiting to start**", "Add the `ready` label to start the work."),
    "working": ("⏳ **Working** in [this run]({run})", "Nothing for you to do."),
    "opened": ("✅ **PR opened**: [open PR #{number}]({pr})", "Follow the PR from here."),
    "stopped": ("⛔ **Stopped** in [this run]({run})", "Check the end of the run log for the reason."),
}
STARTED = {"ready", "in-progress", "in-review", "blocked", "done"}


def render(state, *, run="", pr=""):
    now, step = STATES[state]
    now = now.format(run=run, pr=pr, number=pr.rpartition("/")[2])
    return f"{MARK}\n### Factory progress\n\n{now}\n\n**Next:** {step}"


def own_comments(issue):
    return [
        comment["id"]
        for comment in api_list(f"issues/{issue}/comments?per_page=100")
        if comment["user"] and comment["user"]["login"] == BOT_LOGIN and comment["body"].startswith(MARK)
    ]


def publish(issue, body, *, notify=False):
    """Keep one comment. GitHub notifies people about new comments, not about edited ones."""
    old = own_comments(issue)
    if old and not notify:
        api(f"issues/comments/{old.pop()}", "--method", "PATCH", "--raw-field", f"body={body}")
    else:
        api(f"issues/{issue}/comments", "--method", "POST", "--raw-field", f"body={body}")
    for comment in old:
        path = f"repos/{os.environ['GH_REPO']}/issues/comments/{comment}"
        subprocess.run(["gh", "api", "--method", "DELETE", path], check=True)


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in STATES:
        raise SystemExit("Expected waiting, working, opened or stopped")
    state, issue = sys.argv[1], os.environ["ISSUE_NUMBER"]
    server = f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GH_REPO']}"
    pr = ""

    if state == "waiting":
        # The owner can add `ready` before this runs. Never go back to waiting.
        labels = {label["name"] for label in api(f"issues/{issue}")["labels"]}
        if labels & STARTED or own_comments(issue):
            return
    if state == "opened":
        if not re.fullmatch("[1-9][0-9]*", os.environ["PR_NUMBER"]):
            raise SystemExit("Expected a PR number")
        pr = f"{server}/pull/{os.environ['PR_NUMBER']}"

    run = f"{server}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
    publish(issue, render(state, run=run, pr=pr), notify=state == "stopped")


if __name__ == "__main__":
    main()
