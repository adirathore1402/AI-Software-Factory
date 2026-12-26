"""Wait for the releases of a merged factory PR, then finish its Issue. Runs on GitHub only.

python factory/release_result.py

merge_pr.py starts the releases and passes on RELEASES, the ID of each run or null if it did not start.
This only reads them. It never stops or starts a release.
"""

import json
import os
import subprocess
import time
from datetime import datetime

from github_api import api
from progress import RELEASE_MINUTES, releases_unfinished, show_releases


def wait_for(releases, deadline):
    """Return how each release ended: released, failed, not-started or no-result."""
    results = {name: "not-started" for name, run in releases.items() if not run}
    while True:
        left = deadline - time.time()
        for name, run in releases.items():
            if name in results:
                continue
            try:
                found = api(f"actions/runs/{run}")
            except subprocess.CalledProcessError:
                continue  # GitHub can answer the next time.
            # This can be read after the deadline, so the time when the run ended counts.
            if found["status"] == "completed" and datetime.fromisoformat(found["updated_at"]).timestamp() <= deadline:
                results[name] = "released" if found["conclusion"] == "success" else "failed"
        if len(results) == len(releases):
            return results
        if left <= 0:
            return {name: results.get(name, "no-result") for name in releases}
        time.sleep(min(15, left))


def keep_open(issue):
    """GitHub can close the Issue by itself after the merge."""
    if api(f"issues/{issue}")["state"] == "closed":
        subprocess.run(["gh", "issue", "reopen", issue], check=True)


def finish_issue(issue, released):
    if released:
        subprocess.run(["gh", "issue", "close", issue], check=True)
        label = "done"
    else:
        keep_open(issue)
        label = "blocked"
    subprocess.run(["gh", "issue", "edit", issue, "--remove-label", "in-review", "--add-label", label], check=True)


def main():
    issue, number = os.environ["ISSUE_NUMBER"], os.environ["PR_NUMBER"]
    releases = json.loads(os.environ["RELEASES"])
    if not releases_unfinished(issue, number):
        print("The Issue already shows how the releases ended, or newer work")
        return
    merged = datetime.fromisoformat(api(f"pulls/{number}")["merged_at"])
    try:
        keep_open(issue)
    except subprocess.CalledProcessError:
        print("::warning::Could not check that the Issue is open. It is checked again after the releases")
    results = wait_for(releases, merged.timestamp() + RELEASE_MINUTES * 60)
    if not releases_unfinished(issue, number):
        print("Newer work started on the Issue")
        return
    try:
        show_releases(issue, number, releases, results)
    finally:
        finish_issue(issue, set(results.values()) == {"released"})


if __name__ == "__main__":
    main()
