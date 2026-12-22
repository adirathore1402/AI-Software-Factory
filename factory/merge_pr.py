"""Merge a pull request once the owner, the Approval bot and the tests have all approved it.

Runs on GitHub only. It waits for checks that are still running.
"""

import json
import os
import subprocess
import time

OWNER_ID = 150662857  # The owner's permanent GitHub ID.
BOT_LOGIN = "github-actions[bot]"
WAIT_MINUTES = 15

# A merge made by a workflow does not start the Release workflow, so this script starts it.
# Keep this the same as the paths in release.yml.
RELEASED = ("product/", "factory/agents/", "factory/deploy_agents.py", ".github/workflows/release.yml")


def decide(pr, reviews, statuses, checks):
    """Return ("merge", "wait" or "stop", reason)."""
    sha = pr["head"]["sha"]
    if pr["state"] != "open" or pr["draft"]:
        return "stop", "The pull request is closed or a draft"
    if pr["base"]["ref"] != "main":
        return "stop", "The pull request does not go to main"

    # Plain comments do not change an earlier approval.
    decisions = [r for r in reviews if r["user"] and r["user"]["id"] == OWNER_ID and r["state"] != "COMMENTED"]
    if not decisions or decisions[-1]["state"] != "APPROVED":
        return "stop", "The owner has not approved"
    if decisions[-1]["commit_id"] != sha:
        return "stop", "There are new commits since the owner approved"

    # GitHub lists the newest status first.
    bot = next((s for s in statuses if s["context"] == "Approval bot"), None)
    if bot and bot["creator"]["login"] != BOT_LOGIN:
        return "stop", "The Approval bot check was set by someone else"
    if bot and bot["state"] in ("failure", "error"):
        return "stop", "The Approval bot did not approve"

    # Only the newest run counts, so tests that failed can be run again.
    tests = [c for c in checks if c["name"] == "test" and c["app"]["slug"] == "github-actions"]
    newest = max(tests, key=lambda c: c["id"], default=None)
    if newest and newest["status"] == "completed" and newest["conclusion"] != "success":
        return "stop", "The tests did not pass"

    if not bot or bot["state"] != "success":
        return "wait", "Waiting for the Approval bot"
    if not newest or newest["status"] != "completed":
        return "wait", "Waiting for the tests"
    return "merge", "The owner, the Approval bot and the tests approved"


def needs_release(paths):
    return any(path.startswith(RELEASED) for path in paths)


def changes_workflows(paths):
    return any(path.startswith(".github/workflows/") for path in paths)


def api(path, *options):
    command = ["gh", "api", f"repos/{os.environ['GH_REPO']}/{path}", *options]
    done = subprocess.run(command, check=True, capture_output=True, encoding="utf-8")
    return json.loads(done.stdout)


def api_list(path, key=None):
    pages = api(path, "--paginate", "--slurp")
    return [item for page in pages for item in (page[key] if key else page)]


def main():
    number = int(os.environ["PR_NUMBER"])
    # A renamed file counts under both its names.
    paths = {
        path
        for file in api_list(f"pulls/{number}/files?per_page=100")
        for path in (file["filename"], file.get("previous_filename"))
        if path
    }
    if changes_workflows(paths):
        raise SystemExit("::error::GitHub does not let a workflow merge changes to workflows. Merge this one by hand.")

    deadline = time.monotonic() + WAIT_MINUTES * 60
    while True:
        pr = api(f"pulls/{number}")
        sha = pr["head"]["sha"]
        action, reason = decide(
            pr,
            api_list(f"pulls/{number}/reviews?per_page=100"),
            api_list(f"commits/{sha}/statuses?per_page=100"),
            api_list(f"commits/{sha}/check-runs?per_page=100", "check_runs"),
        )
        print(reason, flush=True)
        if action == "stop" or time.monotonic() > deadline:
            raise SystemExit(f"::error::Not merged. {reason}")
        if action == "merge":
            break
        time.sleep(15)

    # GitHub refuses this if a new commit arrived after the check above.
    api(
        f"pulls/{number}/merge", "-X", "PUT", "-f", "merge_method=squash", "-f", f"sha={sha}",
        "-f", f"commit_title={pr['title']} (#{number})", "-f", f"commit_message={pr['body'] or ''}",
    )
    print(f"Merged #{number}")
    if needs_release(paths):
        subprocess.run(["gh", "workflow", "run", "release.yml", "--ref", "main"], check=True)


if __name__ == "__main__":
    main()
