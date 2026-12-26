"""Merge a pull request once the Approval bot and the tests pass and every comment is resolved.

python factory/merge_pr.py          merge, waiting for checks that are still running
python factory/merge_pr.py --check  only say what would happen

For workflow changes, GitHub Actions checks readiness but leaves the merge to a local run.
"""

import json
import os
import re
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


def newest_test(checks):
    """Only the newest run counts, so tests that failed can be run again."""
    tests = [c for c in checks if c["name"] == "test" and c["app"]["slug"] == "github-actions"]
    return max(tests, key=lambda c: c["id"], default=None)


def decide(pr, reviews, threads, statuses, checks):
    """Return ("merge", "wait" or "stop", reason). What the owner can act on is checked first."""
    requests = [review for review in reviews if review["state"] == "CHANGES_REQUESTED"]
    if any((review["author"] or {}).get("__typename") != "Bot" for review in requests):
        return "stop", "Someone asked for changes and has not approved since"
    unresolved = sum(not thread["isResolved"] for thread in threads)
    if unresolved:
        return "stop", f"Unresolved comments: {unresolved}"
    test = newest_test(checks)
    if test and test["conclusion"] in ("failure", "timed_out"):
        return "stop", "The tests did not pass"

    if rejected(statuses):
        return "stop", REJECTION

    # GitHub lists the newest status first.
    bot = next((s for s in statuses if s["context"] == "Approval bot"), None)
    if bot and bot["creator"]["login"] != BOT_LOGIN:
        return "stop", "The Approval bot check was set by someone else"
    if bot and bot["state"] in ("failure", "error"):
        return "stop", "The Approval bot's comments are not resolved"

    if test and test["status"] == "completed" and test["conclusion"] != "success":
        return "stop", "The tests were skipped or cancelled"

    if requests:
        return "stop", "A bot asked for changes and has not approved since"
    if pr["state"] != "open" or pr["draft"]:
        return "stop", "The pull request is closed or a draft"
    if pr["base"]["ref"] != pr["base"]["repo"].get("default_branch"):
        return "stop", "The pull request does not go to the default branch"
    if not pr["head"]["repo"] or pr["head"]["repo"]["id"] != pr["base"]["repo"]["id"]:
        return "stop", "The pull request comes from another copy of the repo"

    if not test or test["status"] != "completed":
        return "wait", "Waiting for the tests"
    if not bot or bot["state"] != "success":
        return "wait", "Waiting for the Approval bot"
    return "merge", "The Approval bot approved, the tests passed and no comment is unresolved"


def name_reason(reason):
    """Return a fixed name for a reason of decide(), for the progress comment on the Issue."""
    names = {"Someone asked for changes": "person", "Unresolved comments": "comment",
             "The tests did not pass": "tests"}
    return next((name for start, name in names.items() if reason.startswith(start)), "other")


def leave_reason(reason, checks, waited):
    """Pass on what stopped the attempt, because the PR can change before the Issue is updated."""
    name, test = name_reason(reason), newest_test(checks)
    if name == "other" and waited and (not test or test["status"] != "completed"):
        name = "waiting"
    if output := os.environ.get("GITHUB_OUTPUT"):
        with open(output, "a", encoding="utf-8") as results:
            print(f"blocked={name}", file=results)


def comments(number):
    """Return each reviewer's latest decision and every conversation on the changed lines."""
    owner, name = os.environ["GH_REPO"].split("/")

    def read(items):
        query = """query($owner: String!, $name: String!, $number: Int!, $endCursor: String) {
          repository(owner: $owner, name: $name) { pullRequest(number: $number) {
            found: %s pageInfo { hasNextPage endCursor } }
          } }
        }""" % items
        done = subprocess.run(
            ["gh", "api", "graphql", "--paginate", "--slurp", "-f", f"query={query}", "-f", f"owner={owner}",
             "-f", f"name={name}", "-F", f"number={number}"],
            check=True, capture_output=True, encoding="utf-8",
        )
        return [node for page in json.loads(done.stdout)
                for node in page["data"]["repository"]["pullRequest"]["found"]["nodes"]]

    return (read("latestOpinionatedReviews(first: 100, after: $endCursor) { nodes { state author { __typename } }"),
            read("reviewThreads(first: 100, after: $endCursor) { nodes { isResolved }"))


def needed_releases(paths):
    """Workflow merges do not trigger push workflows. Use the default branch's rules."""
    def matches(rule):
        return any(path.startswith(rule) for path in paths) if rule.endswith("/") else rule in paths

    return [name for name, patterns in PROJECT.releases.items() if any(map(matches, patterns))]


def changed_paths(number):
    """Return every changed path. A renamed file counts under both its names."""
    files = api_list(f"pulls/{number}/files?per_page=100")
    return {file[key] for file in files for key in ("filename", "previous_filename") if file.get(key)}


def matches_release(run, name, branch, sha):
    return (run.get("path") == f".github/workflows/{name}" and run.get("event") == "workflow_dispatch"
            and run.get("head_sha") == sha and run.get("head_branch") == branch
            and (run.get("actor") or {}).get("login") == BOT_LOGIN)


def started_run(name, branch, sha):
    """Recover a lost answer only for one unambiguous dispatch of this workflow on this merge."""
    try:
        page = api(f"actions/workflows/{name}/runs?head_sha={sha}&event=workflow_dispatch&per_page=2", timeout=10)
    except (subprocess.SubprocessError, OSError, json.JSONDecodeError):
        print(f"::warning::Could not look up {name}")
        return 0
    runs = page.get("workflow_runs", [])
    if page.get("total_count") == len(runs) == 1 and matches_release(runs[0], name, branch, sha):
        return runs[0]["id"]
    return 0


def dispatch(name, branch):
    """Return a run ID, None for a refusal, or 0 when the start cannot be confirmed."""
    try:
        answer = api(f"actions/workflows/{name}/dispatches", "--method", "POST", "--raw-field",
                     f"ref={branch}", "--field", "return_run_details=true", timeout=10)
        if isinstance(answer, dict):
            run = answer.get("workflow_run_id")
            if type(run) is int and run > 0:
                return run
    except subprocess.CalledProcessError as error:
        # Even a server error can hide a successful dispatch.
        if re.search(r"\(HTTP (400|401|403|404|409|422|429)\)\s*$", error.stderr or ""):
            return None
    except (OSError, json.JSONDecodeError, subprocess.TimeoutExpired):
        print(f"::warning::No readable answer for {name}")
    return 0


def receipts(names, branch, sha):
    """Try every start before retrying refusals. For uncertain starts only repeat reads."""
    deadline = time.monotonic() + 120
    # The retry budget must not prevent another workflow's first dispatch.
    runs = {name: dispatch(name, branch) for name in names}
    for attempt, wait in enumerate((5, 10, 20, 10, 10, 10), 1):
        if all(runs.values()) or (attempt >= 4 and 0 not in runs.values()) or time.monotonic() + wait >= deadline:
            break
        time.sleep(wait)
        for name, run in runs.items():
            if time.monotonic() + 10 > deadline:
                return runs
            if run == 0:
                runs[name] = started_run(name, branch, sha)
            elif run is None and attempt < 4:
                runs[name] = dispatch(name, branch)
    return runs


def untracked_releases(names, branch):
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
    return failed


def start_releases(names, branch, sha=None):
    """Only a verified product PR passes a merge SHA and needs a receipt for each release."""
    if sha is None:
        failed = untracked_releases(names, branch)
    else:
        runs = receipts(names, branch, sha)
        # An empty map means a verified product merge that needs no releases.
        if output := os.environ.get("GITHUB_OUTPUT"):
            with open(output, "a", encoding="utf-8") as results:
                print(f"releases={json.dumps(runs)}", file=results)
        uncertain = [name for name, run in runs.items() if run == 0]
        if uncertain:
            missing = ", ".join(uncertain)
            raise SystemExit(f"::error::Merged, but could not confirm {missing}. Check Actions before retrying.")
        failed = [name for name, run in runs.items() if run is None]
    if failed:
        commands = ", ".join(f"gh workflow run {name} --ref {shlex.quote(branch)}" for name in failed)
        raise SystemExit(f"::error::Merged, but not every release started. Run this by hand: {commands}")


def keep_open(issue):
    """GitHub may close the Issue itself. Try again when showing the merge, without blocking dispatch."""
    try:
        found = api(f"issues/{issue}", timeout=10)
        if found["state"] == "closed":
            subprocess.run(["gh", "issue", "reopen", issue], check=True, timeout=15)
        if any(label["name"] == "done" for label in found["labels"]):
            subprocess.run(["gh", "issue", "edit", issue, "--remove-label", "done"], check=True, timeout=15)
    except (subprocess.SubprocessError, OSError, json.JSONDecodeError):
        print(f"::warning::Could not keep issue #{issue} open without done")


def close_issues(description):
    """Close the issues that the pull request names.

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


def main():
    number = int(os.environ["PR_NUMBER"])
    only_check = "--check" in sys.argv
    on_github = "GITHUB_ACTIONS" in os.environ
    deadline = time.monotonic() + WAIT_MINUTES * 60
    while True:
        pr = api(f"pulls/{number}")
        sha = pr["head"]["sha"]
        statuses = api_list(f"commits/{sha}/statuses?per_page=100")
        checks = api_list(f"commits/{sha}/check-runs?per_page=100", "check_runs")
        paths = changed_paths(number)
        if os.environ["GH_REPO"] == FACTORY_REPO:
            task_context(pr["head"]["ref"], pr["body"] or "", paths)
        try:
            # An attempt is only for the commit that was approved. A newer commit gets its own review.
            if os.environ.get("SHA", sha) != sha:
                raise Problem("The pull request has another commit now")
            built_for = verified_issue(pr["head"]["ref"], pr["body"] or "", sha)
        except Problem as reason:
            leave_reason(decide(pr, *comments(number), statuses, checks)[1], checks, time.monotonic() > deadline)
            raise SystemExit(f"Not merged. {reason}") from None
        # Read last, because GitHub's merge request cannot refuse a comment added after this.
        # Only the branch rule "Require conversation resolution" closes that last moment.
        reviews, threads = comments(number)
        action, reason = decide(pr, reviews, threads, statuses, checks)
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
        waited = time.monotonic() > deadline
        if action == "stop" or waited:
            leave_reason(reason, checks, waited)
            raise SystemExit(f"::error::Not merged. {reason}")
        time.sleep(15)

    # GitHub refuses this if a new commit arrived after the check above.
    result = api(
        f"pulls/{number}/merge", "-X", "PUT", "-f", "merge_method=squash", "-f", f"sha={sha}",
        "-f", f"commit_title={pr['title']} (#{number})", "-f", f"commit_message={pr['body'] or ''}",
    )
    if result.get("merged") is not True:
        raise SystemExit("::error::Not merged. GitHub did not confirm the merge")
    print(f"Merged #{number}")
    try:
        if on_github:
            releases = needed_releases(paths)
            # release_result.py closes the Issue of a factory PR after its releases.
            if built_for and releases:
                keep_open(str(built_for["number"]))
            else:
                close_issues(pr["body"] or "")
            if os.environ["GH_REPO"] == FACTORY_REPO and len(paths) == 1 and SPEC_PATH.fullmatch(next(iter(paths))):
                subprocess.run(
                    ["gh", "workflow", "run", "spec-issues.yml", "--ref", "main", "-f", f"pr={number}"],
                    check=True,
                )
            start_releases(releases, pr["base"]["ref"], result["sha"] if built_for else None)
    finally:
        try:
            clean_up_branch(pr)
        except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as error:
            print(f"::warning::Merged #{number}, but check the source branch cleanup ({type(error).__name__})")


if __name__ == "__main__":
    main()
