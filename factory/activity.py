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
CLOSING = "Closes #[0-9]"
CLOSING_WORD = r"\b(?:close[sd]?|fix(?:es|ed)?|resolve[sd]?):?\s+$"
DECLARATION = "Implementation:"


def role(actor):
    if not isinstance(actor, dict):
        return "unknown"
    login = actor.get("login")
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
        self.paragraph = 0
        self.closings = 0

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if (self.stack == ["p"] and tag == "a" and attributes.get("href") == self.issue_url
                and "issue-link" in (attributes.get("class") or "").split()):
            # GitHub reports one reference even if several directives close the same Issue.
            self.closings += bool(re.search(CLOSING_WORD, "".join(self.parts[self.paragraph:]), re.I))
            self.stack.append("issue-link")
            return
        if not self.stack:
            self.paragraph = len(self.parts)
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


def render(text, issue_url):
    """Return (top-level paragraph text, closing count) from GitHub's Markdown converter."""
    # This endpoint only converts text. It stores nothing on GitHub.
    result = subprocess.run(
        ["gh", "api", "markdown", "--input", "-"], check=True, capture_output=True, encoding="utf-8",
        input=json.dumps({"text": text, "mode": "gfm", "context": FACTORY_REPO}))
    rendered = RenderedLines(issue_url)
    rendered.feed(result.stdout)
    rendered.close()
    return "".join(rendered.parts), rendered.closings


def plain_directives(body, issue_url):
    """Return (closing count, closing line, declaration) that GitHub shows as plain text.

    A line is None unless readers see exactly one of its kind and it is genuine: when its source
    line alone is tagged, the tag appears before the same literal text and nothing else changes.
    An example therefore cannot vouch for an escaped or encoded lookalike. The tag's escaped
    underscore stays escaped inside raw HTML, which is not a Markdown paragraph.
    """
    text = body.replace("\r\n", "\n").replace("\r", "\n")
    original, count = render(text, issue_url)

    def only_line(start):
        shown = [line for line in original.split("\n") if re.match(rf"\s*{start}", line, re.I) and "\0" not in line]
        if len(shown) != 1:
            return None
        pattern = re.compile(rf"^([ \t]*)({start}.*)$", re.I | re.M)
        candidates = list(pattern.finditer(text))
        tag = f"x{secrets.token_hex(8)}"
        numbers = iter(range(len(candidates)))
        # Rendering all tags together finds the visible candidates, but can also expose a link label.
        located, _ = render(pattern.sub(lambda m: f"{m[1]}{tag}\\_{next(numbers)} {m[2]}", text), issue_url)
        for number in re.findall(rf"^\s*{tag}_([0-9]+) ", located, re.M):
            match = candidates[int(number)]
            visible, _ = render(f"{text[:match.start(2)]}{tag}\\_ {text[match.start(2):]}", issue_url)
            line = visible.partition(f"{tag}_ ")[2].split("\n")[0].strip()
            # A trailing backslash is a Markdown line break, not text.
            if (visible.replace(f"{tag}_ ", "") == original and line == shown[0].strip()
                    and match[2].rstrip() in (line, line + "\\")):
                return line
        return None

    return count, only_line(CLOSING), only_line(DECLARATION)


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
            type(refs["totalCount"]) is int and [item["url"] for item in refs["nodes"]] == [url] and
            refs["totalCount"] == 1, "GitHub closing records do not match the Issue and head")
    count, closing, declaration = plain_directives(pr["body"] or "", url)
    match = re.fullmatch(pattern, closing or "", re.I)
    require(count == 1 and match and match[1] == str(issue), "Expected one visible closing directive")
    return closing, declaration


def revision(sha):
    require(isinstance(sha, str) and re.fullmatch("[0-9a-f]{40}", sha), "Invalid revision")
    return sha


def preview(branch, number=None):
    require(os.environ.get("GH_REPO") == FACTORY_REPO, "Wrong repository")
    # Every gh call follows GH_HOST, but the report links to github.com.
    require(os.environ.get("GH_HOST", "github.com") == "github.com", "Wrong GitHub host")
    task = TASK.fullmatch(branch)
    require(task or PRODUCT.fullmatch(branch), "Unsupported activity branch")
    if number is not None:
        require(type(number) is int and number > 0, "Invalid PR number")
        pr = api(f"pulls/{number}")
        head = pr["head"]
        require(pr["number"] == number and pr["base"]["ref"] == "main" and head["ref"] == branch
                and (head["repo"] or {}).get("full_name") == FACTORY_REPO, "Wrong PR")
        require(isinstance(pr["merged"], bool), "Unknown merge state")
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
    closing, declaration = verify_links(pr, issue)
    if task:
        writer = "Chat-assisted (reported)" if declaration == "Implementation: Chat-assisted" else "unknown"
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
    except (Problem, SystemExit, subprocess.CalledProcessError, OSError, AttributeError, LookupError, TypeError,
            ValueError):
        raise SystemExit("Cannot verify factory activity. Check the branch, PR and identity records.") from None
    print(report)


if __name__ == "__main__":
    main()
