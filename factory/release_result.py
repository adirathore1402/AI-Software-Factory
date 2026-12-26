"""Wait without holding up other progress, then publish the saved result under the Issue's lock."""

import json
import os
import subprocess
import sys
import time
from datetime import datetime

from github_api import api
from merge_pr import matches_release, started_run
from progress import FINISHING, NOT_ALL_RELEASED, RELEASE_MINUTES, RELEASED, find_comment, show_releases


def locate(issue, number, releases, pr):
    """Publish late receipts under the merge writer's lock. Never wait here for a run to finish."""
    deadline = datetime.fromisoformat(pr["merged_at"]).timestamp() + RELEASE_MINUTES * 60
    while 0 in releases.values() and time.time() < deadline:
        before = releases.copy()
        for name, run in before.items():
            if run == 0 and time.time() < deadline:
                releases[name] = started_run(name, pr["base"]["ref"], pr["merge_commit_sha"])
        if releases != before:
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
                print("releases=" + json.dumps(releases), file=output)
        previous, _, _ = current_issue(issue, number, pr["created_at"])
        if not previous or reported(previous):
            return
        if before != releases:
            show_releases(issue, number, previous, releases, {})
        if 0 in releases.values():
            time.sleep(max(0, min(15, deadline - time.time())))


def wait_for(releases, pr):
    """Watch only the original dispatch. A later rerun belongs to the owner."""
    merged = datetime.fromisoformat(pr["merged_at"]).timestamp()
    deadline = merged + RELEASE_MINUTES * 60
    # All final reads share one allowance, including when the job started after the deadline.
    stop = max(time.time(), deadline) + 120
    retries = iter((2, 5, 15))
    sha, branch = pr["merge_commit_sha"], pr["base"]["ref"]
    results = {name: "not-started" for name, run in releases.items() if run is None}
    while True:
        left = deadline - time.time()
        unavailable = False
        for name, run in releases.items():
            if time.time() >= stop:
                break
            if name in results:
                continue
            if run == 0:
                releases[name] = run = started_run(name, branch, sha)
                if not run:
                    continue
            try:
                found = api(f"actions/runs/{run}/attempts/1", timeout=10)
            except (subprocess.SubprocessError, OSError, json.JSONDecodeError):
                unavailable = True
                continue
            if (found.get("id") != run or found.get("run_attempt") != 1
                    or not matches_release(found, name, branch, sha)):
                results[name] = "unverified"
                continue
            if found["status"] != "completed":
                continue
            # Count the time of completion, even if we only read it after the deadline.
            if merged <= datetime.fromisoformat(found["updated_at"]).timestamp() <= deadline:
                results[name] = "released" if found["conclusion"] == "success" else "failed"
            else:
                results[name] = "no-result"
        if len(results) == len(releases):
            return results
        delay = min(15, deadline - time.time())
        if left <= 0:
            delay = next(retries, 0) if unavailable else 0
            if not delay or time.time() + delay >= stop:
                break
        time.sleep(max(0, delay))
    return {name: results.get(name, "no-result" if run else "unknown") for name, run in releases.items()}


def finish_issue(issue, state, labels, label):
    if label == "done" and state == "open":
        subprocess.run(["gh", "issue", "close", issue], check=True)
    if label == "blocked" and state == "closed":
        subprocess.run(["gh", "issue", "reopen", issue], check=True)
    edit = ["gh", "issue", "edit", issue, "--remove-label", "in-review", "--add-label", label]
    opposite = "blocked" if label == "done" else "done"
    if opposite in labels:
        edit.extend(["--remove-label", opposite])
    subprocess.run(edit, check=True)


def read(function, *args):
    for delay in (2, 5, 15, 0):
        try:
            return function(*args)
        except (subprocess.SubprocessError, OSError, json.JSONDecodeError):
            if not delay:
                raise
            time.sleep(delay)


def reported(previous):
    return RELEASED in previous[2] or NOT_ALL_RELEASED in previous[2]


def current_issue(issue, number, opened):
    previous = read(find_comment, issue, opened)
    shown = previous[2]
    current = read(lambda: api(f"issues/{issue}", timeout=10))
    labels = {label["name"] for label in current["labels"]}
    if (shown and f"/pull/{number})" not in shown) or labels & {"ready", "in-progress"}:
        print("Newer work on the Issue")
        return None, None, None
    return previous, current["state"], labels


def main():
    issue, number = os.environ["ISSUE_NUMBER"], os.environ["PR_NUMBER"]
    if sys.argv[1:] in (["locate"], ["watch"]):
        releases = json.loads(os.environ["RELEASES"])
        locating = sys.argv[1] == "locate"
        if locating and 0 not in releases.values():
            return
        pr = read(lambda: api(f"pulls/{number}", timeout=10))
        opened = pr["created_at"]
        previous, state, _ = current_issue(issue, number, opened)
        if not previous or reported(previous):
            return
        if locating:
            return locate(issue, number, releases, pr)
        results = wait_for(releases, pr)
        report = {"releases": releases, "results": results, "opened": opened, "state": state}
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            print("report=" + json.dumps(report), file=output)
        return
    if sys.argv[1:] != ["finish"]:
        raise SystemExit("Expected locate, watch or finish")
    # Re-running failed jobs reuses the read-only job's report, even if the owner reran a release.
    report = json.loads(os.environ["REPORT"])
    previous, state, labels = current_issue(issue, number, report["opened"])
    if not previous or (reported(previous) and FINISHING not in previous[2]):
        return
    releases, results = report["releases"], report["results"]
    if not releases or releases.keys() != results.keys():
        raise SystemExit("Missing release results")
    label = "done" if set(results.values()) == {"released"} else "blocked"
    if label == "done":
        finished = state == "closed" and "done" in labels and not labels & {"in-review", "blocked"}
    else:
        # Repair a closure already present at merge, but don't undo an owner's later closure on replay.
        finished = (state == "open" or report["state"] == "open") and "blocked" in labels and not labels & {
            "in-review", "done"}
    if not finished:
        # Report the result first, but don't announce the handoff until the Issue edit succeeds.
        try:
            if not reported(previous):
                comment = show_releases(issue, number, previous, releases, results, finishing=True)
                previous = comment, previous[1], previous[2]
        finally:
            finish_issue(issue, state, labels, label)
    show_releases(issue, number, previous, releases, results)


if __name__ == "__main__":
    main()
