"""Bind an agent branch to the Issue as it was when the owner added ready."""

import hashlib
import json
import os
import re
from pathlib import Path

from checks import Problem, check_secrets
from github_api import api


def require(condition, message):
    if not condition:
        raise Problem(message)


def fingerprint(issue):
    identity = [issue["id"], issue["number"], issue["user"]["id"]]
    title, body = issue["title"], issue["body"]
    if body is None:
        body = ""
    require("pull_request" not in issue and all(type(n) is int and n > 0 for n in identity)
            and isinstance(title, str) and title.strip() and isinstance(body, str), "Invalid product Issue")
    check_secrets({"Issue title": title, "Issue body": body})
    content = json.dumps([*identity, title, body], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def ready_request(number):
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    issue, repo = event["issue"], event["repository"]
    require(repo["full_name"] == os.environ["GH_REPO"] and event["action"] == "labeled"
            and event["label"]["name"] == "ready" and issue["number"] == number
            and event["sender"]["id"] == repo["owner"]["id"] == issue["user"]["id"],
            "Expected the owner's ready event for this Issue")
    digest = fingerprint(issue)
    title = " ".join(issue["title"].split())
    require(not title.startswith("Factory-request:"), "Reserved request marker in title")
    return title, digest


def closing_issues(description):
    visible = re.sub(r"<!--.*?-->", "", description, flags=re.DOTALL)
    return re.findall(r"\bcloses #(\d+)\b", visible, re.IGNORECASE)


def verified_issue(branch, description, head):
    record = request_record(branch, description, head)
    if record:
        issue, _ = record
        require(issue["state"] == "open", "Expected the open product Issue")
        return issue
    return None


def request_record(branch, description, head, *, reporting=False):
    """Historical identity for reporting, not authorization to work on a closed Issue."""
    if not branch.startswith("agent/issue-"):
        return None
    match = re.fullmatch(r"agent/issue-([1-9][0-9]*)", branch)
    require(match, "Invalid generated branch")
    number = match[1]
    require(closing_issues(description) == [number], f"Expected exactly one Closes #{number}")

    tag = api(f"git/ref/tags/factory-request/issue-{number}")["object"]
    original = tag["sha"]
    require(tag["type"] == "commit" and re.fullmatch("[0-9a-f]{40}", original),
            "Invalid original request tag")
    if original != head:
        comparison = api(f"compare/{original}...{head}")
        require(comparison["status"] == "ahead" and comparison["merge_base_commit"]["sha"] == original,
                "The head does not descend from the original request")

    lines = api(f"git/commits/{original}")["message"].splitlines()
    markers = [line for line in lines if line.startswith("Factory-request:")]
    require(len(markers) == 1 and markers[0] == lines[-1], "Expected one final request record")
    issue = api(f"issues/{number}")
    require(issue["number"] == int(number), "Expected the open product Issue")
    if reporting and "pull_request" not in issue:
        origin = f"tags/factory-origin/{number}/{issue['id']}-{issue['user']['id']}"
        if any(ref["ref"] == f"refs/{origin}" and ref["object"] == tag
               for ref in api(f"git/matching-refs/{origin}")):
            return issue, original
    require(markers[0] == f"Factory-request: {fingerprint(issue)}", "Product requirements changed")
    return issue, original
