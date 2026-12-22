"""Turn the factory's approved files into a pull request. Runs on GitHub only.

python factory/open_pr.py result.json

This job can write to the repo, so it checks the files again and never runs them.
"""

import os
import subprocess
import sys
from pathlib import Path

from checks import check_safe_to_run, check_secrets, parse_files
from orchestrator import read_product, save


def run(*command):
    subprocess.run(command, check=True)


def main():
    number = int(os.environ["ISSUE_NUMBER"])
    title = " ".join(os.environ["ISSUE_TITLE"].split())
    branch = f"agent/issue-{number}"

    files, _ = parse_files(Path(sys.argv[1]).read_text(encoding="utf-8"))
    if not files:
        raise SystemExit("There are no files to add")
    check_secrets(files)
    check_safe_to_run({**read_product(), **files})

    run("git", "switch", "-c", branch)
    save(files)
    run("git", "add", "--", *files)
    run("git", "commit", "-m", title, "-m", f"Built by the factory for #{number}")
    run("git", "push", "origin", branch)

    listed = "\n".join(f"- `{path}`" for path in sorted(files))
    body = (
        f"Closes #{number}\n\nBuilt by the factory.\n\n{listed}\n\n"
        "The tests passed in a sealed container, and the Security-Guard and Reviewer approved it."
    )
    run("gh", "pr", "create", "--base", "main", "--head", branch, "--title", title, "--body", body)


if __name__ == "__main__":
    main()
