"""Bind an agent branch to the Issue as it was when the owner added ready."""

import hashlib
import json
import os
import re
from pathlib import Path

from checks import Problem, check_secrets
from github_api import api


class RequestPaused(Problem):
    """The recorded request is intact, but the live Issue is closed or different."""


def require(condition, message):
    if not condition:
        raise Problem(message)


def fingerprint(issue, *, expected=None):
    identity = [issue["id"], issue["number"], issue["user"]["id"]]
    title, body = issue["title"], issue["body"]
    if body is None:
        body = ""
    require("pull_request" not in issue and all(type(n) is int and n > 0 for n in identity)
            and isinstance(title, str) and title.strip() and isinstance(body, str), "Invalid product Issue")
    content = json.dumps([*identity, title, body], ensure_ascii=False, separators=(",", ":"))
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    # Even an edit containing sensitive text must not reject the original commit.
    if expected is not None and digest != expected:
        raise RequestPaused("Product requirements changed")
    check_secrets({"Issue title": title, "Issue body": body})
    return digest


def ready_event(number):
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    issue, repo = event["issue"], event["repository"]
    require(repo["full_name"] == os.environ["GH_REPO"] and event["action"] == "labeled"
            and event["label"]["name"] == "ready" and issue["number"] == number
            and "pull_request" not in issue
            and event["sender"]["id"] == repo["owner"]["id"] == issue["user"]["id"],
            "Expected the owner's ready event for this Issue")
    return event


def ready_request(number):
    issue = ready_event(number)["issue"]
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
        issue, _, _, _ = record
        if issue["state"] != "open":
            raise RequestPaused("Expected the open product Issue")
        return issue
    return None


def request_record(branch, description, head):
    """Identify even a closed request for reporting. Only verified_issue authorizes work."""
    if not branch.startswith("agent/issue-"):
        return None
    match = re.fullmatch(r"agent/issue-([1-9][0-9]*)", branch)
    require(match, "Invalid generated branch")
    number = match[1]
    require(closing_issues(description) == [number], f"Expected exactly one Closes #{number}")

    ref = api(f"git/ref/tags/factory-request/issue-{number}")
    tag = ref["object"]
    original = tag["sha"]
    require(tag["type"] == "commit" and re.fullmatch("[0-9a-f]{40}", original),
            "Invalid original request tag")
    comparison = None
    if original != head:
        comparison = api(f"compare/{original}...{head}")
        require(comparison["status"] == "ahead" and comparison["merge_base_commit"]["sha"] == original,
                "The head does not descend from the original request")

    commit = api(f"git/commits/{original}")
    lines = commit["message"].splitlines()
    markers = [line for line in lines if line.startswith("Factory-request:")]
    require(len(markers) == 1 and markers[0] == lines[-1]
            and re.fullmatch(r"Factory-request: [0-9a-f]{64}", markers[0]), "Expected one final request record")
    issue = api(f"issues/{number}")
    require(issue["number"] == int(number) and issue["state"] in ("open", "closed"), "Wrong product Issue")
    fingerprint(issue, expected=markers[0].removeprefix("Factory-request: "))
    return issue, ref, commit, comparison
