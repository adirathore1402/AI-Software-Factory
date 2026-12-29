"""Repository-scoped GitHub requests shared by review, merge and spec handoff."""

import json
import os
import subprocess

BOT_LOGIN = "github-actions[bot]"


def api(path, *options):
    command = ["gh", "api", f"repos/{os.environ['GH_REPO']}/{path}", *options]
    done = subprocess.run(command, check=True, capture_output=True, encoding="utf-8")
    return json.loads(done.stdout)


def post(path, data):
    """Send text as JSON, so that none of it is read as an option or a file name."""
    command = ["gh", "api", f"repos/{os.environ['GH_REPO']}/{path}", "--input", "-"]
    done = subprocess.run(command, check=True, capture_output=True, encoding="utf-8", input=json.dumps(data))
    return json.loads(done.stdout)


def pull_items(number, items):
    """Read every page of one GraphQL list of a pull request."""
    owner, name = os.environ["GH_REPO"].split("/")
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


def api_list(path, key=None):
    pages = api(path, "--paginate", "--slurp")
    return [item for page in pages for item in (page[key] if key else page)]
