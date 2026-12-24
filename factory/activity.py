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


class HtmlContext(HTMLParser):
    """Track raw HTML containers that can span multiple Markdown paragraphs."""

    def __init__(self):
        super().__init__()
        self.stack = []

    def handle_starttag(self, tag, attrs):
        if tag not in ("area", "base", "br", "col", "embed", "hr", "img", "input", "link",
                       "meta", "param", "source", "track", "wbr"):
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()


def paragraphs(body):
    # Recognize hard breaks but keep escaped punctuation separate from plain text.
    parser = MarkdownIt().enable(["table", "strikethrough"]).disable(["entity", "text_join"])
    html = HtmlContext()
    lines = []
    tokens = parser.parse(body)
    for i, token in enumerate(tokens):
        if token.type == "html_block" and token.level == 0:
            html.feed(token.content)
        if token.type != "inline" or token.level != 1 or tokens[i - 1].type != "paragraph_open":
            continue
        # GitHub renders a $$-delimited paragraph as math, not literal evidence.
        if token.content.startswith("$$") and token.content.endswith("$$"):
            continue
        # Only Markdown breaks can separate lines. HTML tags cannot create a directive.
        line = []
        for child in token.children:
            if child.type in ("softbreak", "hardbreak"):
                lines.append("".join(line))
                line.clear()
            elif child.type == "text" and child.level == 0 and not html.stack:
                line.append(child.content)
            else:
                if child.type == "html_inline":
                    html.feed(child.content)
                line.append("\0")
        lines.append("".join(line))
    return lines


class RenderedLines(HtmlContext):
    """Read top-level GitHub paragraphs, allowing its automatic Issue markup only."""

    def __init__(self, issue_url):
        super().__init__()
        self.issue_url = issue_url
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if self.stack == ["p"]:
            attributes = dict(attrs)
            classes = attributes.get("class", "").split()
            if ((tag == "span" and "issue-keyword" in classes) or
                    (tag == "a" and "issue-link" in classes and attributes.get("href") == self.issue_url)):
                self.stack.append("issue:" + tag)
                return
            self.parts.append("\n" if tag == "br" else "\0")
        super().handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if self.stack == ["p", "issue:" + tag]:
            self.stack.pop()
            return
        if tag == "p" and self.stack == ["p"]:
            self.parts.append("\n")
        super().handle_endtag(tag)

    def handle_data(self, data):
        if self.stack in (["p"], ["p", "issue:span"], ["p", "issue:a"]):
            self.parts.append(data)


def plain_closings(lines):
    # GitHub counts linked Issues, not directives: two lines can close the same Issue.
    return [line for line in lines if "\0" not in line and re.match(
        r"(?:close[sd]?|fix(?:es|ed)?|resolve[sd]?):?\s+"
        r"(?:(?:[\w.-]+/[\w.-]+)?#|https://github\.com/[\w.-]+/[\w.-]+/issues/)[0-9]+\b", line, re.I)]


def verify_links(pr, issue, lines):
    pattern = r"Closes #([0-9]+)\.?"
    if PRODUCT.fullmatch(pr["head"]["ref"]):
        pattern += r"(?: Built by the factory from that issue, which says what is needed and why\.)?"
    query = """query($owner: String!, $name: String!, $number: Int!) {
      repository(owner: $owner, name: $name) { pullRequest(number: $number) {
        headRefOid body bodyHTML closingIssuesReferences(first: 2) { totalCount nodes { url } }
      } }
    }"""
    owner, name = FACTORY_REPO.split("/")
    result = subprocess.run(
        ["gh", "api", "graphql", "-f", f"query={query}", "-f", f"owner={owner}", "-f", f"name={name}",
         "-F", f"number={pr['number']}"], check=True, capture_output=True, encoding="utf-8")
    response = json.loads(result.stdout)
    require(not response.get("errors"), "Incomplete GitHub evidence")
    links = response["data"]["repository"]["pullRequest"]
    refs = links["closingIssuesReferences"]
    url = f"{URL}/issues/{issue}"
    require(links["headRefOid"] == pr["head"]["sha"] and links["body"] == pr["body"] and
            refs["totalCount"] == 1 and [item["url"] for item in refs["nodes"]] == [url],
            "GitHub closing records do not match the Issue and head")
    rendered = RenderedLines(url)
    rendered.feed(links["bodyHTML"])
    rendered.close()
    visible = "".join(rendered.parts).splitlines()
    closing = plain_closings(visible)
    match = re.fullmatch(pattern, closing[0], re.I) if len(closing) == 1 else None
    require(match and match[1] == str(issue) and plain_closings(lines) == closing,
            "Expected one visible closing directive")
    return visible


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
    else:
        require(number is not None, "Missing generated PR")
        issue = int(branch.split("-")[-1])
    visible = verify_links(pr, issue, lines)
    if task:
        reported = all(
            [line for line in group if "\0" not in line and line.startswith("Implementation:")]
            == ["Implementation: Chat-assisted"] for group in (lines, visible)
        )
        writer = "Chat-assisted (reported)" if reported else "unknown"
    else:
        _, original = request_record(branch, "\n".join(plain_closings(visible)), sha)
        source = f"[Original proposal]({URL}/commit/{original})"
        writer = "factory Developer (original proposal)"
        if sha != original:
            writer += "; later edits unknown"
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
