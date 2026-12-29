"""Handle the owner's ready event under the Issue's progress lock, before starting any agents."""

import json
import os
import re
import subprocess
import time

from checks import Problem
from github_api import BOT_LOGIN, api, api_list
from merge_pr import comments, newest_test, rejected
from product_request import RequestPaused, closing_issues, ready_event, verified_issue
from progress import PR_APPROVED, RESULT, REVIEW_MARK, approvals, find_comment, write_comment

STOPS = {
    "request": ("The Issue is closed or changed.",
                "Reopen it if closed, restore the original title and body and add `ready` again."),
    "rejected": ("The Approval bot rejected this commit.", "Push a correction commit to the PR."),
    "tests": ("The current commit has no passing test result.",
              "Get the tests passing on this commit, then add `ready` again."),
    "changes": ("A reviewer requested changes.", "Settle the request on the PR, then add `ready` again."),
    "comment": ("A PR conversation is unresolved.", "Resolve it, then add `ready` again."),
    "pr": ("The factory could not verify one open PR for this Issue.",
           "Check the PR, its branch and its Issue link before retrying."),
    "publication": ("There is earlier work without a matching open PR.",
                    "Check the original run. If publication failed, re-run its failed jobs."),
    "lookup": ("The factory could not verify the current work.",
               "Check the PR and the latest run before adding `ready` again."),
    "uncertain": ("The factory could not confirm that review started.",
                  "Check the approval workflow before adding `ready` again."),
}
READ_ERRORS = (subprocess.SubprocessError, OSError, json.JSONDecodeError, KeyError, TypeError)


def labels(number, *changes):
    subprocess.run(["gh", "issue", "edit", str(number), "--remove-label", "ready", *changes],
                   check=True, capture_output=True)


def has_ref(path):
    # GitHub matches prefixes, including issue-70 when looking for issue-7.
    return any(ref["ref"] == f"refs/{path}" for ref in api(f"git/matching-refs/{path}"))


def running(project, url):
    run = re.fullmatch(re.escape(project) + r"/actions/runs/([1-9][0-9]*)", url)
    if not run:
        raise Problem("Unverified run link")
    return api(f"actions/runs/{run[1]}")["status"] != "completed"


def review_status(pr, project):
    head = pr["head"]["sha"]
    history = approvals(head)
    if history:
        latest = history[0]
        url = latest.get("target_url") or ""
        if (url and running(project, url)) or (not url and latest["state"] == "pending"):
            return "busy"
    if rejected(history):
        return "rejected"
    test = newest_test(api_list(f"commits/{head}/check-runs?per_page=100", "check_runs"))
    if not test or test["status"] != "completed" or test["conclusion"] != "success":
        return "tests"
    reviews, threads = comments(pr["number"])
    if any(review["state"] == "CHANGES_REQUESTED" for review in reviews):
        return "changes"
    if any(not thread["isResolved"] for thread in threads):
        return "comment"
    return "previously-approved" if any(s["state"] == "success" for s in history) else "review"


def decide(event, current, previous, project):
    repo, issue = event["repository"], event["issue"]
    number = issue["number"]
    branch = f"agent/issue-{number}"
    owner = repo["full_name"].split("/")[0]
    history = api_list(f"pulls?state=all&head={owner}:{branch}&per_page=100")
    if any(pr["merged_at"] for pr in history):
        return "merged"
    if current["state"] != "open":
        return "request"
    default = repo["default_branch"]
    for other in api_list("pulls?state=open&per_page=100"):
        if (other["number"] != previous and other["base"]["ref"] == default
                and str(number) in closing_issues(other["body"] or "")):
            return "pr"
    if not history:
        if previous or has_ref(f"tags/factory-request/issue-{number}") or has_ref(f"heads/{branch}"):
            return "publication"
        return "generate"
    if len(history) != 1 or history[0]["number"] != previous or history[0]["state"] != "open":
        return "pr"

    pr = api(f"pulls/{previous}")
    head = pr["head"]
    if (pr["number"] != previous or pr["state"] != "open" or pr["draft"]
            or pr["user"]["login"] != BOT_LOGIN or pr["base"]["ref"] != default
            or not head["repo"] or head["repo"]["id"] != repo["id"] or pr["base"]["repo"]["id"] != repo["id"]
            or head["ref"] != branch or not re.fullmatch("[0-9a-f]{40}", head["sha"])):
        return "pr"
    status = review_status(pr, project)
    if status in ("busy", "rejected"):
        return status
    # Re-read the request and the head after the checks. The approval run checks them independently.
    latest = api(f"pulls/{previous}")
    if (latest["state"] != "open" or latest["draft"] or latest["base"]["ref"] != default
            or latest["head"]["sha"] != head["sha"] or latest["head"]["ref"] != branch):
        return "pr"
    live = verified_issue(branch, latest["body"] or "", head["sha"])
    if live["id"] != issue["id"] or live["user"]["id"] != repo["owner"]["id"]:
        return "request"
    return status


def dispatch(default, number):
    """One request only. A missing receipt does not mean GitHub refused the dispatch."""
    try:
        answer = api("actions/workflows/approve.yml/dispatches", "--method", "POST", "--raw-field",
                     f"ref={default}", "--raw-field", f"inputs[pr]={number}", "--field", "return_run_details=true")
        run = answer["workflow_run_id"]
        if type(run) is int and run > 0:
            return run
    except READ_ERRORS:
        pass
    return None


def main():
    number = int(os.environ["ISSUE_NUMBER"])
    event = ready_event(number)
    order = int(os.environ["GITHUB_RUN_NUMBER"])
    project = f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GH_REPO']}"
    try:
        comment, written, shown = find_comment(number)
    except READ_ERRORS:
        labels(number)
        raise SystemExit("Could not read progress. Check the Issue before retrying.") from None
    if written >= order:
        return
    link = re.search(r"\[open PR #([1-9][0-9]*)\]\(" + re.escape(project) + r"/pull/\1\)", shown)
    previous = int(link[1]) if link else None
    working = re.search(r"\*\*Working\*\* in \[this run\]\(([^)]+)\)", shown)
    try:
        current = api(f"issues/{number}")
        if ("pull_request" in current or current["number"] != number or current["id"] != event["issue"]["id"]
                or current["user"]["id"] != event["repository"]["owner"]["id"]):
            raise SystemExit("Not the owner's product Issue")
        names = {label["name"] for label in current["labels"]}
        if "ready" not in names:
            return
        if (names & {"in-progress", "done"} or any(label["name"] == "in-progress" for label in event["issue"]["labels"])
                or (working and running(project, working[1]))
                or (link and not any(state in shown for state in ("**Paused**:", "**Stopped**:")))):
            return labels(number)
        action = decide(event, current, previous, project)
    except RequestPaused:
        action = "request"
    except Problem:
        action = "pr"
    except READ_ERRORS:
        action = "lookup"

    if action == "generate":
        labels(number, "--remove-label", "blocked", "--add-label", "in-progress")
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            print("generate=true", file=output)
        return
    if action in ("busy", "merged"):
        return labels(number)

    keep_approval = action == "previously-approved"
    lines = "\n".join(line for line in shown.splitlines()
                      if RESULT.fullmatch(line) or (keep_approval and line == PR_APPROVED))
    mark = REVIEW_MARK.match(shown)
    started = int(mark[1]) if mark else None
    if action in ("review", "previously-approved"):
        labels(number, "--remove-label", "blocked", "--add-label", "in-review")
        started = int(time.time())
        # Reserve the restart before dispatch: its receipt can be lost before the first pending status.
        write_comment(number, comment, order, [f"⏳ **Starting review**: {link[0]}", lines],
                      "Check the approval workflow before retrying if this does not update.", started)
        run = dispatch(event["repository"]["default_branch"], previous)
        if run:
            now = f"⏳ **Review requested**: {link[0]} in [this run]({project}/actions/runs/{run})"
            return write_comment(number, comment, order, [now, lines], "Nothing for you to do while it runs.", started)
        action = "uncertain"
    else:
        labels(number)
    reason, step = STOPS[action]
    now = "⛔ **Stopped**" + (f": {link[0]}" if link else "")
    write_comment(number, comment, order, [now, reason, lines], step, started)
    if action in ("lookup", "uncertain"):
        raise SystemExit(reason)


if __name__ == "__main__":
    main()
