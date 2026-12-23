"""Render trusted GitHub records, never submitted prose, on both sides of a task."""

import json
import os
import re
from pathlib import Path

from github_api import BOT_LOGIN, api, api_list
from merge_pr import changed_paths, needed_releases, rejected
from product_request import closing_issues, request_record
from spec_issues import load_spec, require, tracked
from specs import FACTORY_REPO, PATH

URL = f"https://github.com/{FACTORY_REPO}"
MARK = "<!-- factory-activity -->"
TASK = re.compile(r"task/(SPEC-[0-9]{3}-r[1-9][0-9]{0,3})/(T[0-9]{2})")


def branches(number, event):
    if number:
        return [api(f"pulls/{int(number)}")["head"]["ref"]]
    run = event["workflow_run"]
    sha = run["head_sha"]
    if run["path"] == ".github/workflows/build.yml":
        return [run["head_branch"]]
    if run["head_branch"] != "main":
        return []
    if run["path"] == ".github/workflows/spec-issues.yml":
        if run["conclusion"] != "success":
            return []
        return [f"task/{key}/{task}" for file in api("commits/" + sha)["files"]
                if PATH.fullmatch(file["filename"])
                for key in [Path(file["filename"]).stem] for task in load_spec(key, sha).tasks]
    return [pr["head"]["ref"] for pr in api_list(f"commits/{sha}/pulls")
            if pr["merge_commit_sha"] == sha]


def role(user):
    if not user:
        return "unknown"
    if user["type"] == "Bot":
        return "automation"
    return "owner" if user["login"] == FACTORY_REPO.split("/")[0] else "contributor"


def checks(sha):
    runs = api_list(f"commits/{sha}/check-runs?per_page=100", "check_runs")
    job = max((r for r in runs if r["name"] == "test" and r["app"]["slug"] == "github-actions"),
              key=lambda r: r["id"], default=None)
    tests = "pending"
    if job and job["status"] == "completed":
        tests = "passed" if job["conclusion"] == "success" else "failed"
    statuses = api_list(f"commits/{sha}/statuses?per_page=100")
    bot = next((s for s in statuses if s["context"] == "Approval bot"), None)
    review = "pending"
    if rejected(statuses):
        review = "changes requested"
    elif bot and (bot["creator"] or {}).get("login") == BOT_LOGIN:
        review = {"success": "approved", "error": "error"}.get(bot["state"], "pending")
    if tests == "failed" or review == "changes requested":
        action = "Make corrections on a new commit."
    elif review == "error":
        action = "Investigate the review run."
    elif "pending" in (tests, review):
        action = "Wait for checks."
    else:
        action = "Await merge checks and thread resolution."
    return tests, review, action


def release(name, sha):
    runs = api_list(f"actions/workflows/{name}/runs?head_sha={sha}&branch=main", "workflow_runs")
    run = max((r for r in runs if r["head_sha"] == sha and r["head_branch"] == "main"
               and r["event"] in ("push", "workflow_dispatch")), key=lambda r: r["id"], default=None)
    if not run:
        return name, "pending"
    label = f"[{name}]({URL}/actions/runs/{run['id']})"
    if run["status"] != "completed":
        return label, "pending"
    return label, "passed" if run["conclusion"] == "success" else "failed"


def progress(pr, writer):
    n, sha = pr["number"], pr["head"]["sha"]
    tests, review, action = checks(sha)
    lines = [f"PR [#{n}]({URL}/pull/{n}) at `{sha[:8]}`",
             f"- Opened by: {role(pr['user'])}",
             f"- Implementation: {writer}",
             f"- [Build: factory tests, sealed product tests, Bicep]({URL}/pull/{n}/checks): {tests}",
             f"- [Approval bot / Approver gate]({URL}/commit/{sha}/checks): {review}"]
    if pr["merged"]:
        merge = pr["merge_commit_sha"]
        lines.append(f"- [Merged]({URL}/commit/{merge}) by: {role(pr['merged_by'])}")
        states = set()
        for name in needed_releases(changed_paths(n)):
            link, state = release(name, merge)
            lines.append(f"- Release {link}: {state}")
            states.add(state)
        action = "Complete." if states else "Complete. No release required."
        if "failed" in states:
            action = "Release failed. Investigate the linked run."
        elif "pending" in states:
            action = "Wait for release evidence for this merge."
    elif pr["state"] == "closed":
        action = "Closed without merge."
    return "\n".join([*lines, "", "**Next:** " + action])


def publish(number, body):
    comments = api_list(f"issues/{number}/comments?per_page=100")
    own = [c for c in comments if c["user"]["login"] == BOT_LOGIN and c["body"].startswith(MARK + "\n")]
    require(len(own) <= 1, "Duplicate activity reports")
    if not own:
        api(f"issues/{number}/comments", "-X", "POST", "-f", "body=" + body)
    elif own[0]["body"] != body:
        api(f"issues/comments/{own[0]['id']}", "-X", "PATCH", "-f", "body=" + body)


def refresh(branch):
    owner = FACTORY_REPO.split("/")[0]
    pulls = api_list(f"pulls?state=all&head={owner}:{branch}&base=main&per_page=100")
    latest = max((p["number"] for p in pulls if p["head"]["ref"] == branch
                  and (p["head"]["repo"] or {}).get("full_name") == FACTORY_REPO), default=None)
    pr = api(f"pulls/{latest}") if latest else None
    if pr:
        require(pr["base"]["ref"] == "main" and pr["head"]["ref"] == branch
                and pr["head"]["repo"]["full_name"] == FACTORY_REPO, "PR changed")
        body = pr["body"] or ""
    task = TASK.fullmatch(branch)
    if task:
        key, part = task.groups()
        sha, number = tracked(key, part)
        source = f"[{key}]({URL}/blob/{sha}/specs/{key}.md) / {part}"
        if pr:
            require(closing_issues(body) == [str(number)], "Wrong task link")
            visible = re.sub(r"<!--.*?-->", "", body, flags=re.S)
            declared = re.findall(r"^Implementation: (.*)$", visible.replace("\r", ""), re.M)
            writer = "Chat-assisted (reported)" if declared == ["Chat-assisted"] else "unknown"
    else:
        require(pr, "Missing generated PR")
        issue, original = request_record(branch, body, pr["head"]["sha"])
        number = issue["number"]
        source = f"[Original proposal]({URL}/commit/{original})"
        writer = "factory Developer (original proposal)"
        if original != pr["head"]["sha"]:
            writer += "; later edits unknown"
    result = progress(pr, writer) if pr else "**Next:** Waiting for a PR."
    report = f"{MARK}\n### Factory activity\n\nIssue [#{number}]({URL}/issues/{number}) | {source}\n\n{result}"
    publish(number, report)
    if pr:
        publish(pr["number"], report)


def main():
    require(os.environ["GH_REPO"] == FACTORY_REPO and os.environ["GITHUB_REF"] == "refs/heads/main",
            "Report only from main")
    if branch := os.getenv("ACTIVITY_BRANCH"):
        require(supported(branch), "Invalid activity branch")
        refresh(branch)
    else:
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
        targets = [b for b in branches(os.getenv("PR_NUMBER"), event) if supported(b)]
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            print("branches=" + json.dumps(targets), file=output)


def supported(branch):
    return TASK.fullmatch(branch) or re.fullmatch(r"agent/issue-[1-9][0-9]*", branch)


if __name__ == "__main__":
    main()
