"""Read-only preview of verified factory task and proposal identities."""

import json
import os
import re
import subprocess
import sys
from html.parser import HTMLParser

from markdown_it import MarkdownIt

from checks import Problem
from github_api import api, api_list
from product_request import request_record
from spec_issues import load_spec, require, tracked
from specs import FACTORY_REPO

URL = f"https://github.com/{FACTORY_REPO}"
OWNER = FACTORY_REPO.split("/")[0]
TASK = re.compile(r"task/(SPEC-[0-9]{3}-r[1-9][0-9]{0,3})/(T[0-9]{2})")
PRODUCT = re.compile(r"agent/issue-[1-9][0-9]*")


def role(actor):
    login = (actor or {}).get("login")
    if not isinstance(login, str) or not login.strip() or login.casefold() == "ghost":
        return "unknown"
    if actor.get("type") == "Bot":
        return "automation"
    if actor.get("type") != "User":
        return "unknown"
    return "owner" if login.casefold() == OWNER.casefold() else "contributor"


class PlainLines(HTMLParser):
    """Keep only text directly inside top-level paragraphs, across Markdown and raw HTML."""

    def __init__(self):
        super().__init__()
        self.stack = []
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if self.stack == ["p"]:
            self.parts.append("\n" if tag == "br" else "\0")
        if tag not in ("area", "base", "br", "col", "embed", "hr", "img", "input", "link",
                       "meta", "param", "source", "track", "wbr"):
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()
            self.parts.append("\0" if self.stack == ["p"] else "\n")

    def handle_data(self, data):
        if self.stack == ["p"]:
            self.parts.append(data)

    def handle_comment(self, data):
        self.handle_data("\0")


def paragraphs(body):
    parser = MarkdownIt().enable(["table", "strikethrough"]).disable(["entity", "escape"])
    plain = PlainLines()
    plain.feed(parser.render(body))
    plain.close()
    return "".join(plain.parts).split("\n")


def verify_links(pr, issue, lines):
    pattern = r"Closes #([0-9]+)\.?"
    if PRODUCT.fullmatch(pr["head"]["ref"]):
        pattern += r"(?: Built by the factory from that issue, which says what is needed and why\.)?"
    closing = [match[1] for line in lines if (match := re.fullmatch(pattern, line, re.I))]
    require(closing == [str(issue)], "Expected one visible closing directive")
    result = subprocess.run(
        ["gh", "pr", "view", str(pr["number"]), "--repo", FACTORY_REPO, "--json",
         "headRefOid,body,closingIssuesReferences"], check=True, capture_output=True, encoding="utf-8")
    links = json.loads(result.stdout)
    require(links["headRefOid"] == pr["head"]["sha"] and links["body"] == pr["body"] and
            [item["url"] for item in links["closingIssuesReferences"]] == [f"{URL}/issues/{issue}"],
            "GitHub closing records do not match the Issue and head")


def revision(sha):
    require(isinstance(sha, str) and re.fullmatch("[0-9a-f]{40}", sha), "Invalid revision")
    return sha


def preview(branch, number=None):
    require(os.environ.get("GH_REPO") == FACTORY_REPO, "Wrong repository")
    task = TASK.fullmatch(branch)
    require(task or PRODUCT.fullmatch(branch), "Unsupported activity branch")
    if number is not None:
        require(type(number) is int and number > 0, "Invalid PR number")
        pr = api(f"pulls/{number}")
        head = pr["head"]
        require(pr["number"] == number and pr["base"]["ref"] == "main" and head["ref"] == branch
                and (head["repo"] or {}).get("full_name") == FACTORY_REPO, "Wrong PR")
        sha = revision(head["sha"])
        lines = paragraphs(pr["body"] or "")
    if task:
        key, part = task.groups()
        pinned, issue = tracked(key, part)
        require(part in load_spec(key, revision(pinned)).tasks, "Missing assigned task")
        source = f"[{key}]({URL}/blob/{pinned}/specs/{key}.md) / {part}"
        if number is None:
            require(api(f"issues/{issue}")["state"] == "open", "Task already closed")
            pulls = api_list(f"pulls?state=all&head={OWNER}:{branch}&per_page=100")
            require(not any(p["head"]["ref"] == branch and (p["head"]["repo"] or {}).get("full_name")
                            == FACTORY_REPO for p in pulls), "Specify the existing PR")
            return issue, f"Issue [#{issue}]({URL}/issues/{issue}) | {source}\n\n**Next:** Waiting for a PR."
        declarations = [line for line in lines if line.startswith("Implementation:")]
        writer = "Chat-assisted (reported)" if declarations == ["Implementation: Chat-assisted"] else "unknown"
    else:
        require(number is not None, "Missing generated PR")
        request, original = request_record(branch, "\n".join(lines), sha)
        issue = request["number"]
        source = f"[Original proposal]({URL}/commit/{original})"
        writer = "factory Developer (original proposal)"
        if sha != original:
            writer += "; later edits unknown"
    verify_links(pr, issue, lines)
    report = [f"Issue [#{issue}]({URL}/issues/{issue}) | {source}", "",
              f"PR [#{number}]({URL}/pull/{number}) at [{sha[:8]}]({URL}/commit/{sha})",
              f"- Opened by: {role(pr.get('user'))}", f"- Implementation: {writer}"]
    if pr["merged"]:
        merge = revision(pr["merge_commit_sha"])
        report.append(f"- [Merged]({URL}/commit/{merge}) by: {role(pr.get('merged_by'))}")
    return issue, "\n".join(report)


def main():
    args = sys.argv[1:]
    if len(args) not in (1, 2) or (len(args) == 2 and not re.fullmatch("[1-9][0-9]*", args[1])):
        raise SystemExit("Usage: python factory/activity.py BRANCH [PR_NUMBER]")
    try:
        _, report = preview(args[0], int(args[1]) if len(args) == 2 else None)
    except (Problem, SystemExit, subprocess.CalledProcessError, OSError, KeyError, TypeError, ValueError):
        raise SystemExit("Cannot verify factory activity. Check the branch, PR and identity records.") from None
    print(report)


if __name__ == "__main__":
    main()
