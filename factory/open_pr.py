"""Turn the factory's approved files into a pull request. Runs on GitHub only.

python factory/open_pr.py result.json

This job can write to the repo, so it checks the files again and never runs them.
Running it again finishes an interrupted pull request, or stops without changing anything.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

from activity import CLOSING_WORD
from checks import check_safe_to_run, check_secrets, parse_files
from orchestrator import read_files, save
from product_request import ready_request
from project import ROOT

PULL_FIELDS = "number,url,state,baseRefName,headRefName,isCrossRepository,author,body,closingIssuesReferences"
MISMATCH = "The {} does not match this run."


def run(*command):
    # The full command can hold Issue text, which must stay out of the log.
    if subprocess.run(command, cwd=ROOT).returncode:
        raise SystemExit(f"{' '.join(command[:2])} failed.")


def read(*command):
    return subprocess.run(command, check=True, cwd=ROOT, stdout=subprocess.PIPE, encoding="utf-8").stdout


def work(commit):
    """Return the files, starting version and message of a commit, without its author and dates."""
    header, message = read("git", "cat-file", "commit", commit).split("\n\n", 1)
    return [line for line in header.splitlines() if line.startswith(("tree ", "parent "))], message.strip()


def saved(branch, tag):
    """Return (whether both refs exist with this run's work, the names of those that do not match)."""
    refs = {"branch": branch, "request tag": tag}
    remote = dict(reversed(line.split("\t")) for line in read("git", "ls-remote", "origin", *refs.values()).splitlines())
    commits = {name: remote.get(ref) for name, ref in refs.items()}
    found = {commit for commit in commits.values() if commit}
    if not found:
        return False, []
    run("git", "fetch", "--quiet", "--no-tags", "--depth=1", "origin", *found)
    expected = work("HEAD")
    wrong = [name for name, commit in commits.items() if not commit or work(commit) != expected]
    return True, wrong or ([] if len(found) == 1 else ["request tag"])


def pulls(*filters):
    # Without a limit, gh stops at 30. This one is high enough to read them all.
    return json.loads(read("gh", "pr", "list", *filters, "--limit", "1000000", "--json", PULL_FIELDS))


def opened(number, branch, main_branch):
    """Return (the link to this Issue's pull request if there is one, whether the pull requests match)."""
    repo = os.environ["GH_REPO"]
    issues = f"https://github.com/{repo}/issues/"
    reference = rf"(?ai:(?:(?:{re.escape(repo)})?#|GH-|{re.escape(issues)}){number}\b)"

    def closes(pull):
        if any(link["url"].lower() == f"{issues}{number}".lower() for link in pull["closingIssuesReferences"]):
            return True
        # GitHub records no closing link when a workflow opens the pull request, so read its text instead.
        visible = re.sub(r"<!--.*?-->", "", pull["body"], flags=re.DOTALL)
        return pull["author"]["is_bot"] and re.search(rf"{CLOSING_WORD}\s+{reference}", visible) is not None

    own = {pull["number"]: pull for pull in pulls("--state", "all", "--head", branch) if not pull["isCrossRepository"]}
    others = {pull["number"]: pull for pull in pulls("--state", "open", "--base", main_branch) if closes(pull)}
    found = {**others, **own}
    if not found:
        return None, True
    first, *rest = found.values()
    good = (not rest and first["number"] in own and first["state"] == "OPEN"
            and first["baseRefName"] == main_branch and closes(first))
    return first["url"], good


def description(number, paths):
    """Follow the pull request template, and say only what this factory run has checked."""
    listed = "\n".join(f"- `{path}`" for path in sorted(paths))
    return f"""## What and why

Closes #{number}. Built by the factory from that issue, which says what is needed and why.

{listed}

## How it was tested

The factory ran the tests in a sealed container and they passed.

## Checks

- [x] The factory looked for secrets in these files and found none
"""


def main():
    number = int(os.environ["ISSUE_NUMBER"])
    title, digest = ready_request(number)
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    branch = f"agent/issue-{number}"

    files, _ = parse_files(Path(sys.argv[1]).read_text(encoding="utf-8"))
    if not files:
        raise SystemExit("There are no files to add")
    check_secrets(files)
    check_safe_to_run({**read_files(), **files})

    run("git", "switch", "-c", branch)
    save(files)
    run("git", "add", "--", *files)
    run("git", "commit", "--quiet", "-m", title, "-m", f"Built by the factory for #{number}",
        "-m", f"Factory-request: {digest}")

    # Nothing on GitHub changes until everything that is already there has been checked.
    head, tag = f"refs/heads/{branch}", f"refs/tags/factory-request/issue-{number}"
    done, wrong = saved(head, tag)
    main_branch = event["repository"]["default_branch"]
    link, good = opened(number, branch, main_branch)
    if not good:
        wrong.append("pull request")
    if wrong:
        raise SystemExit("\n".join(MISMATCH.format(name) for name in wrong) + "\nNothing was changed.")

    if not done:
        # An empty lease means that the ref must not exist, so nothing can be moved or overwritten.
        run("git", "push", "--atomic", f"--force-with-lease={head}:", f"--force-with-lease={tag}:",
            "origin", f"HEAD:{head}", f"HEAD:{tag}")
        # Someone can open a pull request while the branch is being saved.
        link, good = opened(number, branch, main_branch)
        if not good:
            raise SystemExit(MISMATCH.format("pull request") + "\nThe branch and tag were saved. No pull request was opened.")
    if link:
        print(link)
    else:
        # Without --base, gh uses the repo's default branch.
        run("gh", "pr", "create", "--head", branch, "--title", title, "--body", description(number, files))


if __name__ == "__main__":
    main()
