"""Read-only preview of verified factory task and proposal identities."""

import json
import os
import re
import secrets
import subprocess
import sys
from html.parser import HTMLParser

from checks import Problem
from github_api import BOT_LOGIN, api, api_list
from product_request import request_record
from spec_issues import load_spec, require
from specs import FACTORY_REPO

URL = f"https://github.com/{FACTORY_REPO}"
OWNER = FACTORY_REPO.split("/")[0]
TASK = re.compile(r"task/(SPEC-[0-9]{3}-r[1-9][0-9]{0,3})/(T[0-9]{2})")
PRODUCT = re.compile(r"agent/issue-[1-9][0-9]*")
# ASCII matching keeps Unicode lookalikes such as a long s out of the keyword.
CLOSING_WORD = r"(?ai:\b(?:close[sd]?|fix(?:es|ed)?|resolve[sd]?):?)"
DECLARATION = "Implementation:"
LOGIN = re.compile(r"([A-Za-z0-9]+(?:[-_][A-Za-z0-9]+)*)(\[bot\])?")


def role(actor):
    if not isinstance(actor, dict) or not isinstance(actor.get("login"), str):
        return "unknown"
    login, kind = actor["login"], actor.get("type")
    match = LOGIN.fullmatch(login)
    if not match or len(match[1]) > 39 or login.casefold() == "ghost":
        return "unknown"
    if kind == "Bot":
        return "automation"
    if kind != "User" or match[2]:
        return "unknown"
    return "owner" if login.casefold() == OWNER.casefold() else "contributor"


class RenderedLines(HTMLParser):
    """Read the GitHub text that looks plain, marking any formatting except the assigned Issue link."""

    # A marker, unlike blank lines, cannot be confused with encoded newlines inside a paragraph.
    BREAK = "\n\0\n"
    PLAIN = {"p", "div", "section"}
    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param",
            "source", "track", "wbr"}

    def __init__(self, issue_url):
        super().__init__()
        self.issue_url = issue_url
        self.stack = []
        self.parts = []

    def plain(self):
        return all(plain for _, plain in self.stack)

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        classes = (attributes.get("class") or "").split()
        issue_link = tag == "a" and attributes.get("href") == self.issue_url and "issue-link" in classes
        # GitHub sets a class on containers it styles, such as alerts, and removes classes that authors add.
        block = tag in self.PLAIN and not classes
        inline = issue_link or (tag == "span" and not classes)
        if self.plain() and not inline:
            self.parts.append(self.BREAK if block else "\n" if tag == "br" else "\0")
        if tag not in self.VOID:
            self.stack.append((tag, block or inline))

    def handle_endtag(self, tag):
        if self.stack and self.stack[-1][0] == tag:
            if self.plain() and tag in self.PLAIN:
                self.parts.append(self.BREAK)
            self.stack.pop()

    def handle_data(self, data):
        if self.plain():
            self.parts.append(data)


def render(text, issue):
    """Return the text that looks plain in GitHub's own rendering."""
    # This endpoint only converts text. It stores nothing on GitHub.
    result = subprocess.run(
        ["gh", "api", "markdown", "--input", "-"], check=True, capture_output=True, encoding="utf-8", timeout=60,
        input=json.dumps({"text": text, "mode": "gfm", "context": FACTORY_REPO}))
    rendered = RenderedLines(f"{URL}/issues/{issue}")
    rendered.feed(result.stdout)
    rendered.close()
    return "".join(rendered.parts)


def plain_directives(body, issue):
    """Return (closing count, closing line, declaration) that GitHub shows as plain text.

    A line is None unless readers see exactly one of its kind and it is genuine: when its source
    line alone is tagged, the tag appears before the same literal text and nothing else changes.
    An example therefore cannot vouch for an escaped or encoded lookalike. The tag's escaped
    underscore stays escaped inside raw HTML, which is not a Markdown paragraph. Any supported
    reference to the Issue is returned as #N, because GitHub shortens some of them.
    """
    text = body.replace("\r\n", "\n").replace("\r", "\n")
    original = render(text, issue)
    # GitHub reports one reference even if several visible directives close the same Issue.
    reference = rf"(?ai:(?:(?:{re.escape(FACTORY_REPO)})?#|GH-|{re.escape(URL)}/issues/){issue}\b)"
    count = len(re.findall(rf"{CLOSING_WORD}\s+{reference}", original))

    def literal(line):
        return re.sub(reference, f"#{issue}", line.strip())

    def only_line(start):
        shown = [line for line in original.split("\n") if re.match(rf"\s*{start}", line, re.I) and "\0" not in line]
        if len(shown) != 1:
            return None
        pattern = re.compile(rf"^([ \t]*)({start}.*)$", re.I | re.M)
        candidates = list(pattern.finditer(text))
        tag = f"x{secrets.token_hex(8)}"
        numbers = iter(range(len(candidates)))
        # Rendering all tags together finds the visible candidates, but can also expose a link label.
        located = render(pattern.sub(lambda m: f"{m[1]}{tag}\\_{next(numbers)} {m[2]}", text), issue)
        for number in re.findall(rf"^\s*{tag}_([0-9]+) ", located, re.M):
            match = candidates[int(number)]
            visible = render(f"{text[:match.start(2)]}{tag}\\_ {text[match.start(2):]}", issue)
            line = literal(visible.partition(f"{tag}_ ")[2].split("\n")[0])
            # A trailing backslash is a Markdown line break, not text.
            if (visible.replace(f"{tag}_ ", "") == original and line == literal(shown[0])
                    and literal(match[2]) in (line, line + "\\")):
                return line
        return None

    return count, only_line(rf"{CLOSING_WORD}[ \t]+{reference}"), only_line(DECLARATION)


def verify_links(pr, issue):
    pattern = rf"{CLOSING_WORD}[ \t]+#{issue}\.?"
    if PRODUCT.fullmatch(pr["head"]["ref"]):
        pattern += r"(?: Built by the factory from that issue, which says what is needed and why\.)?"
    query = """query($owner: String!, $name: String!, $number: Int!) {
      repository(owner: $owner, name: $name) { pullRequest(number: $number) {
        number headRefOid headRefName baseRefName baseRepository { nameWithOwner } headRepository { nameWithOwner }
        body closingIssuesReferences(first: 2) { totalCount nodes { url } }
      } }
    }"""
    owner, name = FACTORY_REPO.split("/")
    result = subprocess.run(
        ["gh", "api", "graphql", "-f", f"query={query}", "-f", f"owner={owner}", "-f", f"name={name}",
         "-F", f"number={pr['number']}"], check=True, capture_output=True, encoding="utf-8", timeout=60)
    response = json.loads(result.stdout)
    require(not response.get("errors"), "Incomplete GitHub evidence")
    links = response["data"]["repository"]["pullRequest"]
    refs = links["closingIssuesReferences"]
    require(type(links["number"]) is int and links["number"] == pr["number"]
            and links["headRefOid"] == pr["head"]["sha"] and links["headRefName"] == pr["head"]["ref"]
            and links["baseRefName"] == "main" and links["body"] == pr["body"]
            and links["baseRepository"]["nameWithOwner"] == links["headRepository"]["nameWithOwner"] == FACTORY_REPO,
            "The PR changed or is not the expected one")
    require(type(refs["totalCount"]) is int and refs["totalCount"] == 1
            and [item["url"] for item in refs["nodes"]] == [f"{URL}/issues/{issue}"],
            "GitHub closing records do not match the Issue")
    count, closing, declaration = plain_directives(pr["body"] or "", issue)
    require(count == 1 and re.fullmatch(pattern, closing or ""), "Expected one visible closing directive")
    return closing, declaration


def revision(sha):
    require(isinstance(sha, str) and re.fullmatch("[0-9a-f]{40}", sha), "Invalid revision")
    return sha


def linked_task(key, part):
    """Return (pinned revision, Issue) if the permanent task tags and their Issue agree exactly.

    Stricter than spec_issues.tracked, whose review and merge decisions stay unchanged.
    """
    prefix = f"tags/factory-task/{key}/{part}/"
    tags = sorted((ref["ref"], ref["object"]["type"], ref["object"]["sha"])
                  for ref in api(f"git/matching-refs/{prefix}"))
    require(len(tags) == 2, "Inconsistent task records")
    (claim, *target), (link, *linked_target) = tags
    match = re.fullmatch(f"refs/{prefix}issue-([1-9][0-9]*)-([1-9][0-9]*)", link)
    require(claim == f"refs/{prefix}claim" and match and target == linked_target and target[0] == "commit",
            "Inconsistent task records")
    issue = api(f"issues/{match[1]}")
    require("pull_request" not in issue and type(issue["number"]) is int and type(issue["id"]) is int
            and (issue["number"], issue["id"]) == (int(match[1]), int(match[2]))
            and (issue["user"]["login"], issue["user"]["type"]) == (BOT_LOGIN, "Bot")
            and issue["state"] in ("open", "closed"), "Linked Issue identity changed")
    return revision(target[1]), issue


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
        require(type(pr["number"]) is int and pr["number"] == number and pr["base"]["ref"] == "main"
                and pr["base"]["repo"]["full_name"] == FACTORY_REPO and head["ref"] == branch
                and (head["repo"] or {}).get("full_name") == FACTORY_REPO, "Wrong PR")
        require(isinstance(pr["merged"], bool) and pr["state"] in ("open", "closed")
                and not (pr["merged"] and pr["state"] == "open"), "Unknown merge state")
        sha = revision(head["sha"])
    if task:
        key, part = task.groups()
        pinned, task_issue = linked_task(key, part)
        issue = task_issue["number"]
        require(part in load_spec(key, pinned).tasks, "Missing assigned task")
        source = f"[{key}]({URL}/blob/{pinned}/specs/{key}.md) / {part}"
        if number is None:
            require(task_issue["state"] == "open", "Task already closed")
            for pull in api_list(f"pulls?state=all&head={OWNER}:{branch}&per_page=100"):
                origin = pull["head"]["repo"]
                # A deleted source repository does not show that the PR came from a fork.
                names = [pull["head"]["ref"], pull["base"]["ref"], origin["full_name"] if origin else FACTORY_REPO]
                require(all(isinstance(name, str) and re.fullmatch(r"[^\s~^:?*\[\\]+", name) for name in names)
                        and re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", names[2]),
                        "Unknown PR branch or repository")
                require(names[:2] != [branch, "main"] or names[2].casefold() != FACTORY_REPO.casefold(),
                        "Specify the existing PR")
            return issue, f"Issue [#{issue}]({URL}/issues/{issue}) | {source}\n\n**Next:** Waiting for a PR."
    else:
        require(number is not None, "Missing generated PR")
        issue = int(branch.split("-")[-1])
    _, declaration = verify_links(pr, issue)
    if task:
        writer = "Chat-assisted (reported)" if declaration == "Implementation: Chat-assisted" else "unknown"
    else:
        # GitHub's closing reference is verified, so any closing keyword identifies the request.
        _, ref, commit, comparison = request_record(branch, f"Closes #{issue}", sha)
        original = ref["object"]["sha"]
        require(ref["ref"] == f"refs/tags/factory-request/issue-{issue}" and commit["sha"] == original,
                "Inconsistent proposal records")
        source = f"[Original proposal]({URL}/commit/{original})"
        writer = "factory Developer (original proposal)"
        if sha != original:
            # The unpaginated comparison ends with the latest commit even for long histories.
            commits = comparison["commits"]
            require(comparison["base_commit"]["sha"] == original and isinstance(commits, list)
                    and commits and commits[-1]["sha"] == sha, "Inconsistent proposal comparison")
            writer += "; later edits unknown"
    report = [f"Issue [#{issue}]({URL}/issues/{issue}) | {source}", "",
              f"PR [#{number}]({URL}/pull/{number}) at [{sha[:8]}]({URL}/commit/{sha})",
              f"- Opened by: {role(pr.get('user'))}", f"- Implementation: {writer}"]
    if pr["merged"]:
        merge = revision(pr["merge_commit_sha"])
        report.append(f"- Merged at [{merge[:8]}]({URL}/commit/{merge}) by: {role(pr.get('merged_by'))}")
    return issue, "\n".join(report)


def main():
    args = sys.argv[1:]
    if len(args) not in (1, 2) or (len(args) == 2 and not re.fullmatch("[1-9][0-9]*", args[1])):
        raise SystemExit("Usage: python factory/activity.py BRANCH [PR_NUMBER]")
    try:
        _, report = preview(args[0], int(args[1]) if len(args) == 2 else None)
    except (Problem, SystemExit, subprocess.SubprocessError, OSError, AttributeError, LookupError, TypeError,
            ValueError):
        raise SystemExit("Cannot verify factory activity. Check the branch, PR and identity records.") from None
    print(report)


if __name__ == "__main__":
    main()
