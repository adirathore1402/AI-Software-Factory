"""Wait without holding up other progress, then publish the saved result under the Issue's lock."""

import json
import os
import subprocess
import sys
import time
from datetime import datetime

from github_api import api
from merge_pr import matches_release, started_run
from progress import NOT_ALL_RELEASED, RELEASE_MINUTES, RELEASED, find_comment, show_releases


def wait_for(releases, pr):
    """Watch only the original dispatch. A later rerun belongs to the owner."""
    merged = datetime.fromisoformat(pr["merged_at"]).timestamp()
    deadline = merged + RELEASE_MINUTES * 60
    sha, branch = pr["merge_commit_sha"], pr["base"]["ref"]
    results = {name: "not-started" for name, run in releases.items() if run is None}
    while True:
        left = deadline - time.time()
        for name, run in releases.items():
            if name in results:
                continue
            if run == 0:
                # The merge update already tried to recover the receipt. Make one final check
                # at the deadline so a late listing can still give the owner a link and result.
                if left > 0:
                    continue
                releases[name] = run = started_run(name, branch, sha)
                if not run:
                    continue
            try:
                found = api(f"actions/runs/{run}/attempts/1", timeout=10)
            except (subprocess.SubprocessError, OSError, json.JSONDecodeError):
                continue  # GitHub can answer the next time.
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
        if left <= 0:
            return {name: results.get(name, "no-result" if run else "unknown") for name, run in releases.items()}
        time.sleep(max(0, min(15, deadline - time.time())))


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


def main():
    issue, number = os.environ["ISSUE_NUMBER"], os.environ["PR_NUMBER"]
    watching = sys.argv[1:] == ["watch"]
    if not watching and sys.argv[1:] != ["finish"]:
        raise SystemExit("Expected watch or finish")
    if watching:
        pr = read(api, f"pulls/{number}")
        opened = pr["created_at"]
    else:
        report = json.loads(os.environ["REPORT"])
        opened = report["opened"]
    previous = read(find_comment, issue, opened)
    shown = previous[2]
    current = read(api, f"issues/{issue}")
    labels = {label["name"] for label in current["labels"]}
    if (shown and f"/pull/{number})" not in shown) or labels & {"ready", "in-progress"}:
        print("Newer work on the Issue")
        return
    reported = RELEASED in shown or NOT_ALL_RELEASED in shown
    if reported and (watching or "in-review" not in labels):
        return
    if watching:
        releases = json.loads(os.environ["RELEASES"])
        results = wait_for(releases, pr)
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            print("report=" + json.dumps({"releases": releases, "results": results, "opened": opened}), file=output)
        return
    # Re-running failed jobs reuses the read-only job's report, even if the owner reran a release.
    releases, results = report["releases"], report["results"]
    if not releases or releases.keys() != results.keys():
        raise SystemExit("Missing release results")
    label = "done" if set(results.values()) == {"released"} else "blocked"
    finished = (label in labels and "in-review" not in labels and
                (current["state"] == "closed" if label == "done" else "done" not in labels))
    try:
        if not reported:
            show_releases(issue, number, previous, releases, results)
    finally:
        if not finished:
            finish_issue(issue, current["state"], labels, label)


if __name__ == "__main__":
    main()
