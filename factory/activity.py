"""Read-only preview of verified factory task and proposal identities."""

import json
import os
import re
import secrets
import subprocess
import sys
from html.parser import HTMLParser

from checks import Problem
from github_api import api, api_list
from product_request import request_record
from spec_issues import load_spec, require, tracked
from specs import FACTORY_REPO

URL = f"https://github.com/{FACTORY_REPO}"
OWNER = FACTORY_REPO.split("/")[0]
TASK = re.compile(r"task/(SPEC-[0-9]{3}-r[1-9][0-9]{0,3})/(T[0-9]{2})")
PRODUCT = re.compile(r"agent/issue-[1-9][0-9]*")
CLOSING = (r"(?:close[sd]?|fix(?:es|ed)?|resolve[sd]?):?\s+"
           r"(?:(?:[\w.-]+/[\w.-]+)?#|https://github\.com/[\w.-]+/[\w.-]+/issues/)[0-9]+\b")
DECLARATION = "Implementation:"


def role(actor):
    login = (actor or {}).get("login")
    if not isinstance(login, str) or not login.strip() or login.casefold() == "ghost":
        return "unknown"
    if actor.get("type") == "Bot":
        return "automation"
    if actor.get("type") != "User":
        return "unknown"
    return "owner" if login.casefold() == OWNER.casefold() else "contributor"


class RenderedLines(HTMLParser):
    """Read top-level GitHub paragraphs, marking any formatting except the assigned Issue link."""

    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param",
            "source", "track", "wbr"}

    def __init__(self, issue_url):
        super().__init__()
        self.issue_url = issue_url
        self.stack = []
        self.parts = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if (self.stack == ["p"] and tag == "a" and attributes.get("href") == self.issue_url
                and "issue-link" in (attributes.get("class") or "").split()):
            self.stack.append("issue-link")
            return
        if self.stack == ["p"]:
            self.parts.append("\n" if tag == "br" else "\0")
        if tag not in self.VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if self.stack == ["p", "issue-link"] and tag == "a":
            self.stack.pop()
        elif self.stack and self.stack[-1] == tag:
            if self.stack == ["p"]:
                self.parts.append("\n")
            self.stack.pop()

    def handle_data(self, data):
        if self.stack in (["p"], ["p", "issue-link"]):
            self.parts.append(data)


def plain_directives(body, issue_url):
    """Return (closings, declarations) that GitHub shows as plain top-level lines.

    Each candidate source line is tagged before GitHub renders it. The tag proves which source
    line produced a visible line, so an example cannot vouch for an escaped or encoded lookalike.
    Each result is (text, literal), where literal means the source line has exactly that text.
    """
    tag = "x" + secrets.token_hex(8)
    source = []

    def mark(match):
        source.append(match[2].rstrip())
        return f"{match[1]}{tag}n{len(source) - 1} {match[2]}"

    text = body.replace("\r\n", "\n").replace("\r", "\n")
    tagged = re.sub(rf"^( {{0,3}})((?:{CLOSING}|{DECLARATION}).*)$", mark, text, flags=re.I | re.M)
    # This endpoint only converts text. It stores nothing on GitHub.
    result = subprocess.run(
        ["gh", "api", "markdown", "--input", "-"], check=True, capture_output=True, encoding="utf-8",
        input=json.dumps({"text": tagged, "mode": "gfm", "context": FACTORY_REPO}))
    rendered = RenderedLines(issue_url)
    rendered.feed(result.stdout)
    rendered.close()
    closings, declarations = [], []
    for line in "".join(rendered.parts).split("\n"):
        match = re.fullmatch(rf"(?:{tag}n([0-9]+) )?(.*)", line.strip())
        if not match or "\0" in line:
            continue
        number, shown = match.groups()
        # A trailing backslash is a Markdown line break, not text.
        literal = number is not None and source[int(number)] in (shown, shown + "\\")
        if re.match(CLOSING, shown, re.I):
            closings.append((shown, literal))
        elif re.match(DECLARATION, shown, re.I):
            declarations.append((shown, literal))
    return closings, declarations


def verify_links(pr, issue):
    pattern = r"Closes #([0-9]+)\.?"
    if PRODUCT.fullmatch(pr["head"]["ref"]):
        pattern += r"(?: Built by the factory from that issue, which says what is needed and why\.)?"
    query = """query($owner: String!, $name: String!, $number: Int!) {
      repository(owner: $owner, name: $name) { pullRequest(number: $number) {
        headRefOid body closingIssuesReferences(first: 2) { totalCount nodes { url } }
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
    # GitHub counts linked Issues, not directives: two lines can close the same Issue.
    closings, declarations = plain_directives(pr["body"] or "", url)
    require(len(closings) == 1 and closings[0][1], "Expected one visible closing directive")
    closing = closings[0][0]
    match = re.fullmatch(pattern, closing, re.I)
    require(match and match[1] == str(issue), "Expected one visible closing directive")
    return closing, declarations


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
    closing, declarations = verify_links(pr, issue)
    if task:
        reported = declarations == [("Implementation: Chat-assisted", True)]
        writer = "Chat-assisted (reported)" if reported else "unknown"
    else:
        _, original = request_record(branch, closing, sha)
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
