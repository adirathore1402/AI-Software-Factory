"""Merge a pull request once the Approval bot and the tests pass and every comment is resolved.

python factory/merge_pr.py          merge, waiting for checks that are still running
python factory/merge_pr.py --check  only say what would happen

For workflow changes, GitHub Actions checks readiness but leaves the merge to a local run.
"""

import json
import os
import shlex
import subprocess
import sys
import time

from checks import Problem
from github_api import BOT_LOGIN, api, api_list
from product_request import closing_issues, verified_issue
from project import PROJECT
from spec_issues import task_context
from specs import FACTORY_REPO, PATH as SPEC_PATH

WAIT_MINUTES = 15
REJECTION = "The Approval bot rejected this commit. Address the feedback in a new commit."


def rejected(statuses):
    return any(
        status["context"] == "Approval bot" and status["state"] == "failure"
        and (status["creator"] or {}).get("login") == BOT_LOGIN
        for status in statuses
    )


def decide(pr, reviews, threads, statuses, checks):
    """Return ("merge", "wait" or "stop", reason)."""
    if pr["state"] != "open" or pr["draft"]:
        return "stop", "The pull request is closed or a draft"
    if pr["base"]["ref"] != pr["base"]["repo"].get("default_branch"):
        return "stop", "The pull request does not go to the default branch"
    if not pr["head"]["repo"] or pr["head"]["repo"]["id"] != pr["base"]["repo"]["id"]:
        return "stop", "The pull request comes from another copy of the repo"

    if any(review["state"] == "CHANGES_REQUESTED" for review in reviews):
        return "stop", "Someone asked for changes and has not approved since"
    unresolved = sum(not thread["isResolved"] for thread in threads)
    if unresolved:
        return "stop", f"Unresolved comments: {unresolved}"

    if rejected(statuses):
        return "stop", REJECTION

    # GitHub lists the newest status first.
    bot = next((s for s in statuses if s["context"] == "Approval bot"), None)
    if bot and bot["creator"]["login"] != BOT_LOGIN:
        return "stop", "The Approval bot check was set by someone else"
    if bot and bot["state"] in ("failure", "error"):
        return "stop", "The Approval bot's comments are not resolved"

    # Only the newest run counts, so tests that failed can be run again.
    tests = [c for c in checks if c["name"] == "test" and c["app"]["slug"] == "github-actions"]
    newest = max(tests, key=lambda c: c["id"], default=None)
    if newest and newest["status"] == "completed" and newest["conclusion"] != "success":
        return "stop", "The tests did not pass"

    if not bot or bot["state"] != "success":
        return "wait", "Waiting for the Approval bot"
    if not newest or newest["status"] != "completed":
        return "wait", "Waiting for the tests"
    return "merge", "The Approval bot approved, the tests passed and no comment is unresolved"


def comments(number):
    """Return each reviewer's latest decision and every conversation on the changed lines."""
    query = """query($owner: String!, $name: String!, $number: Int!) {
      repository(owner: $owner, name: $name) { pullRequest(number: $number) {
        latestOpinionatedReviews(first: 100) { nodes { state } pageInfo { hasNextPage } }
        reviewThreads(first: 100) { nodes { isResolved } pageInfo { hasNextPage } }
      } }
    }"""
    owner, name = os.environ["GH_REPO"].split("/")
    done = subprocess.run(
        ["gh", "api", "graphql", "-f", f"query={query}", "-f", f"owner={owner}", "-f", f"name={name}",
         "-F", f"number={number}"],
        check=True, capture_output=True, encoding="utf-8",
    )
    found = json.loads(done.stdout)["data"]["repository"]["pullRequest"]
    parts = found["latestOpinionatedReviews"], found["reviewThreads"]
    if any(part["pageInfo"]["hasNextPage"] for part in parts):
        raise SystemExit("::error::Not merged. There are too many comments to check")
    return tuple(part["nodes"] for part in parts)


def needed_releases(paths):
    """Workflow merges do not trigger push workflows. Use the default branch's rules."""
    def matches(rule):
        return any(path.startswith(rule) for path in paths) if rule.endswith("/") else rule in paths

    return [name for name, patterns in PROJECT.releases.items() if any(map(matches, patterns))]


def changed_paths(number):
    """Return every changed path. A renamed file counts under both its names."""
    files = api_list(f"pulls/{number}/files?per_page=100")
    return {file[key] for file in files for key in ("filename", "previous_filename") if file.get(key)}


def start_releases(names, branch):
    """Try each release a few times. One that fails does not stop the others."""
    failed = []
    for name in names:
        for wait in (5, 20, 60, None):
            if subprocess.run(["gh", "workflow", "run", name, "--ref", branch]).returncode == 0:
                print(f"Started {name}")
                break
            if wait:
                time.sleep(wait)
        else:
            failed.append(name)
    if failed:
        commands = ", ".join(f"gh workflow run {name} --ref {shlex.quote(branch)}" for name in failed)
        raise SystemExit(f"::error::Merged, but not every release started. Run this by hand: {commands}")


def close_issues(description):
    """Close the issues that the pull request names. GitHub does not do it when a workflow merges.

    A problem here is only a warning, so it never stops the releases.
    """
    for number in dict.fromkeys(closing_issues(description)):
        for command in (["close", number], ["edit", number, "--remove-label", "in-review", "--add-label", "done"]):
            if subprocess.run(["gh", "issue", *command]).returncode:
                print(f"::warning::Could not {command[0]} issue #{number}. Do it by hand")
                break


def clean_up_branch(pr):
    """GitHub sometimes leaves a branch behind after an automated squash merge."""
    name, sha = pr["head"]["ref"], pr["head"]["sha"]
    if name in (pr["base"]["ref"], pr["base"]["repo"]["default_branch"]):
        return

    branches = api_list("branches?per_page=100")
    branch = next((item for item in branches if item["name"] == name), None)
    if not branch:
        print("Source branch already gone")
        return
    if branch["protected"] or branch["commit"]["sha"] != sha:
        print("Kept the source branch: protected or changed")
        return
    pulls = api_list("pulls?state=open&per_page=100")
    if any(name in (other["base"]["ref"], other["head"]["ref"]) for other in pulls):
        print("Kept the source branch: still used by an open pull request")
        return

    # Unlike the REST delete endpoint, a lease refuses a push that raced with these checks.
    ref = f"refs/heads/{name}"
    subprocess.run(
        ["git", "-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential",
         "push", f"--force-with-lease={ref}:{sha}", f"https://github.com/{os.environ['GH_REPO']}.git", f":{ref}"],
        check=True, capture_output=True, timeout=30,
    )
    print("Deleted the merged source branch")


def publish_ready(branch, number):
    try:
        subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), "activity.py")],
                       env={**os.environ, "ACTIVITY_BRANCH": branch, "TARGET_PR": str(number)},
                       check=True, timeout=45)
    except (subprocess.SubprocessError, OSError):
        print("::warning::Activity refresh failed; the merge gate will recheck independently")


def main():
    number = int(os.environ["PR_NUMBER"])
    only_check = "--check" in sys.argv
    wait_only = "--wait-only" in sys.argv
    on_github = "GITHUB_ACTIONS" in os.environ
    deadline = time.monotonic() + WAIT_MINUTES * 60
    published = None
    while True:
        pr = api(f"pulls/{number}")
        sha = pr["head"]["sha"]
        if os.getenv("EXPECTED_HEAD") and os.environ["EXPECTED_HEAD"] != sha:
            raise SystemExit("::error::Revision changed during review")
        statuses = api_list(f"commits/{sha}/statuses?per_page=100")
        checks = api_list(f"commits/{sha}/check-runs?per_page=100", "check_runs")
        paths = changed_paths(number)
        if os.environ["GH_REPO"] == FACTORY_REPO:
            task_context(pr["head"]["ref"], pr["body"] or "", paths)
        try:
            verified_issue(pr["head"]["ref"], pr["body"] or "", sha)
        except Problem as reason:
            raise SystemExit(f"Not merged. {reason}") from None
        # Read last, because GitHub's merge request cannot refuse a comment added after this.
        # Only the branch rule "Require conversation resolution" closes that last moment.
        reviews, threads = comments(number)
        action, reason = decide(pr, reviews, threads, statuses, checks)
        if wait_only and action == "merge":
            return
        if (action == "merge" and not only_check and on_github and os.environ["GH_REPO"] == FACTORY_REPO
                and pr["head"]["ref"].startswith(("task/", "agent/issue-"))):
            evidence = (sha, max(c["id"] for c in checks if c["name"] == "test"
                                 and c["app"]["slug"] == "github-actions"),
                        next(s.get("id") for s in statuses if s["context"] == "Approval bot"))
            if evidence != published:
                published = evidence
                started = time.monotonic()
                publish_ready(pr["head"]["ref"], number)
                deadline += time.monotonic() - started
                continue
        if action == "merge" and on_github and any(path.startswith(".github/workflows/") for path in paths):
            message = (
                f"PR #{number} not merged: the checks passed, but workflow changes require a local merge. "
                f"Run `python factory/merge_pr.py` locally with GH_REPO set to the target repo and PR_NUMBER={number}."
            )
            print(f"::notice::{message}")
            if not only_check and (summary := os.environ.get("GITHUB_STEP_SUMMARY")):
                with open(summary, "a", encoding="utf-8") as report:
                    print(message, file=report)
            return
        print(f"{action}: {reason}", flush=True)
        if only_check:
            return
        if action == "merge":
            break
        if action == "stop" or time.monotonic() > deadline:
            raise SystemExit(f"::error::Not merged. {reason}")
        time.sleep(15)

    # GitHub refuses this if a new commit arrived after the check above.
    releases = needed_releases(paths)
    result = api(
        f"pulls/{number}/merge", "-X", "PUT", "-f", "merge_method=squash", "-f", f"sha={sha}",
        "-f", f"commit_title={pr['title']} (#{number})", "-f", f"commit_message={pr['body'] or ''}",
    )
    if result.get("merged") is not True:
        raise SystemExit("::error::Not merged. GitHub did not confirm the merge")
    print(f"Merged #{number}")
    try:
        if on_github:
            if os.environ["GH_REPO"] == FACTORY_REPO and pr["head"]["ref"].startswith(("task/", "agent/issue-")):
                try:
                    policy = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
                    api("git/refs", "-f", f"ref=refs/tags/factory-policy/{result['sha']}", "-f", f"sha={policy}")
                except (subprocess.SubprocessError, OSError, ValueError, KeyError):
                    print("::warning::Could not record release policy")
            close_issues(pr["body"] or "")
            if os.environ["GH_REPO"] == FACTORY_REPO and len(paths) == 1 and SPEC_PATH.fullmatch(next(iter(paths))):
                subprocess.run(
                    ["gh", "workflow", "run", "spec-issues.yml", "--ref", "main", "-f", f"pr={number}"],
                    check=True,
                )
            start_releases(releases, pr["base"]["ref"])
    finally:
        try:
            clean_up_branch(pr)
        except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as error:
            print(f"::warning::Merged #{number}, but check the source branch cleanup ({type(error).__name__})")


if __name__ == "__main__":
    main()
