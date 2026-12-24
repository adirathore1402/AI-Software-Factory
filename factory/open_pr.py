"""Turn the factory's approved files into a pull request. Runs on GitHub only.

python factory/open_pr.py result.json

This job can write to the repo, so it checks the files again and never runs them.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

from checks import check_safe_to_run, check_secrets, parse_files
from orchestrator import read_files, save
from product_request import ready_request
from project import ROOT


def run(*command):
    subprocess.run(command, check=True, cwd=ROOT)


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
    branch = f"agent/issue-{number}"

    files, _ = parse_files(Path(sys.argv[1]).read_text(encoding="utf-8"))
    if not files:
        raise SystemExit("There are no files to add")
    check_secrets(files)
    check_safe_to_run({**read_files(), **files})

    run("git", "switch", "-c", branch)
    save(files)
    run("git", "add", "--", *files)
    run("git", "commit", "-m", title, "-m", f"Built by the factory for #{number}", "-m", f"Factory-request: {digest}")
    tag = f"refs/tags/factory-request/issue-{number}"
    issue = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))["issue"]
    identity = f"refs/tags/factory-origin/{number}/{issue['id']}-{issue['user']['id']}"
    run("git", "push", "--atomic", f"--force-with-lease={tag}:", f"--force-with-lease={identity}:",
        "origin", branch, f"HEAD:{tag}", f"HEAD:{identity}")

    # Without --base, gh uses the repo's default branch.
    run("gh", "pr", "create", "--head", branch, "--title", title, "--body", description(number, files))


if __name__ == "__main__":
    main()
