"""Show where an Issue is, in one comment on the Issue. Runs on GitHub only.

python factory/progress.py waiting|working|opened|stopped   for a factory run
python factory/progress.py reviewed|merged                  for its PR, after a review or a merge attempt

release_result.py shows how the releases after the merge ended.

The comment is built only from the fixed text below, try numbers, release names from factory.toml and links.
The workflow runs the updates for an Issue one at a time. An update about the releases comes last.

The job that runs the agents cannot write to the Issue. It passes on PROGRESS, a list of fixed
names for what happened, which is checked again here.
"""

import json
import os
import re
import sys

from github_api import BOT_LOGIN, api, api_list
from merge_pr import WAIT_MINUTES, comments, decide, keep_open, name_reason, rejected, started_run
from orchestrator import MAX_RETRIES

# The hidden first line has the number of the run that wrote the comment.
MARK = re.compile(r"<!-- factory-progress ([0-9]+) -->\n")
# After a review, the second line has the time when that review started.
REVIEW_MARK = re.compile(r"<!-- factory-progress [0-9]+ -->\n<!-- factory-review ([0-9]+) -->\n")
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
NO_RESULTS = "The results are not available."

# After the PR is opened. approve.yml passes the verdict, the kind of change that the Approver agent asked
# for, and the name that leave_reason() gave to what stopped the merge.
PR_APPROVED, PR_MERGED = "- ✅ Approved by the Approver agent", "- ✅ Merged"
CHANGES = {
    "tests": "The Approver agent found the tests too weak.",
    "behavior": "The Approver agent found that the code does not do what the Issue asks.",
    "other": "The Approver agent asked for changes that a person needs to check.",
}
BLOCKS = {
    "person": ("A person asked for changes.", "Settle them on the PR."),
    "comment": ("A comment on the PR is unresolved.", "Resolve it."),
    "no-verdict": ("The review broke off without a verdict.", "Check the PR."),
    "tests": ("The tests failed.", "Fix what failed on the PR."),
    "waiting": (f"The tests gave no result within {WAIT_MINUTES} minutes.", "Wait until they finish on the PR."),
    "other": ("The merge had another problem.", "Check the PR."),
}
# After the merge. A positive ID is a receipt, null is a refusal and 0 is an uncertain start.
RELEASE_MINUTES = 40
RELEASED, NOT_ALL_RELEASED = "🚀 **Released**", "The PR is merged, but not every release worked."
FINISHING = "Updating the Issue. If this stops, re-run the failed jobs."
RELEASES = {
    "running": "- ⏳ Release running: ",
    "released": "- ✅ Released: ",
    "failed": "- ⛔ Release failed: ",
    "no-result": f"- ⛔ Release without a result {RELEASE_MINUTES} minutes after the merge: ",
    "not-started": "- ⛔ Release could not be started: ",
    "checking": "- ⏳ Checking whether the release started: ",
    "unknown": "- ⛔ No confirmation that this release started: ",
    "unverified": "- ⛔ The factory could not verify this run for the merged change: ",
}
# The result lines that results() can write. Nothing else is copied from the old comment.
RESULT = re.compile(
    "- ✅ (Plan made|Tests passed|Approved by the Reviewer agent)"
    f"|- 🔁 Try [1-9][0-9]* failed: ({'|'.join(FAILED_TRIES.values())})"
    f"|{re.escape(NO_RESULTS)}"
)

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
        return [NO_RESULTS]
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


def find_comment(issue, before=None):
    """Return the ID of the progress comment, the number of the run that wrote it and its text."""
    for comment in api_list(f"issues/{issue}/comments?per_page=100", timeout=10 if before else None):
        mark = MARK.match(comment["body"])
        if mark and comment["user"] and comment["user"]["login"] == BOT_LOGIN:
            # A failed "PR opened" update can leave the comment on a pre-PR state.
            if before and comment.get("updated_at") and comment["updated_at"] < before and "/pull/" not in comment["body"]:
                return comment["id"], int(mark[1]), ""
            return comment["id"], int(mark[1]), comment["body"]
    return 0, 0, ""


def write_comment(issue, comment, order, parts, step, review=None):
    marks = f"<!-- factory-progress {order} -->\n" + (f"<!-- factory-review {review} -->\n" if review else "")
    title = f"{marks}### Factory progress"
    body = "\n\n".join([title, *filter(None, parts), f"**Next:** {step}"])
    if comment:
        api(f"issues/comments/{comment}", "--method", "PATCH", "--raw-field", f"body={body}")
        return comment
    return api(f"issues/{issue}/comments", "--method", "POST", "--raw-field", f"body={body}")["id"]


def approvals(sha):
    """Return the Approval bot's own results for a commit, newest first."""
    return [status for status in api_list(f"commits/{sha}/statuses?per_page=100")
            if status["context"] == "Approval bot" and (status["creator"] or {}).get("login") == BOT_LOGIN]


def blocker(pr, statuses, sha):
    """Return the fixed name for what stops the PR now, for an attempt or a review that broke off."""
    reviews, threads = comments(pr["number"])
    checks = api_list(f"commits/{sha}/check-runs?per_page=100", "check_runs")
    return name_reason(decide(pr, reviews, threads, statuses, checks)[1])


def release_lines(project, releases, results):
    """List each release with a link to its run, or to its workflow if it did not start."""
    lines = []
    for name, run in releases.items():
        result = results.get(name, "running" if run else "checking" if run == 0 else "not-started")
        page = f"runs/{run}" if run else f"workflows/{name}"
        lines.append(f"{RELEASES[result]}[{name}]({project}/actions/{page})")
    return lines


def show_releases(issue, number, previous, releases, results, *, review=None, finishing=False):
    """Update the checked comment with running links or the original attempt's saved results."""
    project = f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GH_REPO']}"
    comment, order, shown = previous
    link = f"[open PR #{number}]({project}/pull/{number})"
    if not results:
        now, reason, step = f"🎉 **Merged**: {link}", "The release is running.", "Nothing for you to do while it runs."
        if not any(releases.values()):
            reason = "Checking for a release." if 0 in releases.values() else "No release could be started."
            step = "Wait for the next update of this comment."
    elif set(results.values()) == {"released"}:
        now, reason, step = f"{RELEASED}: {link}", "", "Nothing is left to do."
    else:
        now, reason = f"⛔ **Stopped**: {link}", NOT_ALL_RELEASED
        step = "Run each release marked ⛔ again. When all of them work, close this Issue."
        if "unknown" in results.values() or "unverified" in results.values():
            step = "Check for an existing run of the merged change before starting another. " + step
    lines = [line for line in shown.splitlines() if RESULT.fullmatch(line) or line == PR_APPROVED]
    lines += [PR_MERGED, *release_lines(project, releases, results)]
    mark = REVIEW_MARK.match(shown)
    return write_comment(issue, comment, order, [now, reason, "\n".join(lines)],
                         FINISHING if finishing else step, review or (mark and mark[1]))


def follow_pr(state, issue, number, project):
    """Show how a review or a merge attempt ended. Reads the PR again, so a late update is still right."""
    receipt = os.environ.get("RELEASES") if state == "merged" else None
    releases = json.loads(receipt or "{}")
    pr = api(f"pulls/{number}") if receipt else None
    comment, order, shown = find_comment(issue, pr and pr["created_at"])
    link = f"[open PR #{number}]({project}/pull/{number})"
    # The comment names the PR that belongs to this Issue. A newer run or another PR leaves it alone.
    # Only a verified product merge passes a receipt and may replace a missing comment.
    if link not in shown and (shown or not receipt):
        return
    # Once the releases are shown, any other update about this PR is late.
    if any(line.startswith(tuple(RELEASES.values())) for line in shown.splitlines()):
        return
    if releases:
        keep_open(issue)
        if 0 in releases.values():
            for name, run in releases.items():
                if run == 0:
                    releases[name] = started_run(name, pr["base"]["ref"], pr["merge_commit_sha"])
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
                print(f"releases={json.dumps(releases)}", file=output)

    verdict, reviewed, started = os.environ["REVIEW"], os.environ["SHA"], int(os.environ["STARTED"])
    pr = pr or api(f"pulls/{number}")
    if pr["merged"] and state == "reviewed":
        # The merge job runs alongside this review update. Only it knows which releases are needed.
        return
    head = pr["head"]["sha"]
    mark = REVIEW_MARK.match(shown)
    shown_review = int(mark[1]) if mark else 0
    if not pr["merged"]:
        # A newer review reports itself, so this update is late.
        if started < shown_review:
            return
        if head != reviewed and any(status["state"] != "pending" for status in approvals(head)):
            return
    found = approvals(head if pr["merged"] else reviewed)

    reason, step = "", "Nothing for you to do while it runs."
    if pr["merged"]:
        now, step = f"🎉 **Merged**: {link}", "Nothing is left to do."
    elif verdict == "success" and state == "reviewed":
        now = f"✅ **Approved**: {link}. The merge attempt has started."
    elif verdict == "failure":
        now, step = f"⛔ **Stopped**: {link}", "Push a correction to the PR."
        reason = CHANGES.get(os.environ["REPAIR"], CHANGES["other"])
    else:
        # A merge attempt says itself what stopped it, because the PR can have changed since then.
        cause = os.environ.get("BLOCKED") or blocker(pr, found, reviewed)
        if state == "reviewed" and cause not in ("person", "comment"):
            cause = "no-verdict"
        now, (reason, fix) = f"⛔ **Stopped**: {link}", BLOCKS.get(cause, BLOCKS["other"])
        step = (f"{fix} Then start the [approval workflow]({project}/actions/workflows/approve.yml) again "
                f"with PR number {number}.")

    # After a merge this can be a late update about another commit, so its verdict does not count.
    approved = ((pr["merged"] or verdict != "failure") and not rejected(found)
                and any(status["state"] == "success" for status in found))
    lines = [line for line in shown.splitlines() if RESULT.fullmatch(line)]
    lines += [PR_APPROVED] * approved
    review = max(started, shown_review)
    if pr["merged"] and releases:
        return show_releases(issue, number, (comment, order, "\n".join(lines)), releases, {}, review=review)
    lines += [PR_MERGED] * pr["merged"]
    write_comment(issue, comment, order, [now, reason, "\n".join(lines)], step, review)


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in (*STATES, "reviewed", "merged"):
        raise SystemExit("Expected waiting, working, opened, stopped, reviewed or merged")
    state, issue, pr = sys.argv[1], os.environ["ISSUE_NUMBER"], os.environ.get("PR_NUMBER", "")
    project = f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GH_REPO']}"
    if state in ("opened", "reviewed", "merged") and not re.fullmatch("[1-9][0-9]*", pr):
        raise SystemExit("Expected a PR number")
    if state not in STATES:
        return follow_pr(state, issue, pr, project)

    order = int(os.environ["GITHUB_RUN_NUMBER"])
    comment, written_by, shown = find_comment(issue)
    # Every new run has a higher number, so an update from an older run is late.
    # Waiting is always the first state. It never replaces a comment, and 0 lets any run replace it.
    waiting = state == "waiting"
    if written_by > order or (waiting and comment):
        return
    if state == "opened" and f"/pull/{pr})" in shown and (REVIEW_MARK.match(shown) or PR_MERGED in shown):
        return  # The review or merge was already reported before this job arrived.
    now, step = STATES[state]
    parts = [now.format(
        run=f"{project}/actions/runs/{os.environ['GITHUB_RUN_ID']}", pr=f"{project}/pull/{pr}", number=pr)]
    if state in ("opened", "stopped"):
        record = read_record(state)
        if state == "stopped":
            reason, step = stop_reason(record or [])
            parts.append(reason)
        parts.append("\n".join(results(record)))
    write_comment(issue, comment, 0 if waiting else order, parts, step)


if __name__ == "__main__":
    main()
