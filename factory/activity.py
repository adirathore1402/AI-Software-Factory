"""Read-only activity preview. Never render submitted prose or agent replies."""

import argparse
import base64
import json
import os
import re
import subprocess

from markdown_it import MarkdownIt

from github_api import BOT_LOGIN, api, api_list
from merge_pr import rejected
from project import parse_project
from product_request import closing_issues, request_record
from spec_issues import load_spec, require, tracked
from specs import FACTORY_REPO

URL = f"https://github.com/{FACTORY_REPO}"
TASK = re.compile(r"task/(SPEC-[0-9]{3}-r[1-9][0-9]{0,3})/(T[0-9]{2})")
PRODUCT = re.compile(r"agent/issue-[1-9][0-9]*")


def role(user):
    login = (user or {}).get("login")
    if not isinstance(login, str) or not login.strip() or login.casefold() == "ghost":
        return "unknown"
    if user.get("type") == "Bot":
        return "automation"
    if user.get("type") != "User":
        return "unknown"
    return "owner" if login.casefold() == FACTORY_REPO.split("/")[0].casefold() else "contributor"


def outcome(run):
    if run["status"] != "completed":
        return "pending"
    return {"success": "passed", "failure": "failed", "cancelled": "cancelled", "skipped": "skipped",
            "timed_out": "timed out"}.get(run["conclusion"], "inconclusive")


def workflow_run(run_id):
    try:
        return api(f"actions/runs/{run_id}")
    except subprocess.CalledProcessError:
        return None


def approval_matches(run, sha):
    if run["path"] != ".github/workflows/approve.yml":
        return False
    # factory.yml dispatches approval on main. Its trusted status, not the
    # workflow checkout, identifies the reviewed commit.
    if run.get("event") == "workflow_dispatch":
        return run.get("head_branch") == "main"
    return run["head_sha"] == sha


def build_job(sha, jobs):
    latest = None
    seen = set()
    conflict = False
    unavailable = False
    for job in jobs:
        link = re.fullmatch(re.escape(URL) + rf"/actions/runs/([0-9]+)/job/{job['id']}", job["details_url"] or "")
        if link and link[1] in seen:
            continue  # Only the newest attempt of a given run counts.
        run = workflow_run(link[1]) if link else None
        if run is None:
            if latest is None:
                unavailable = True
            continue
        seen.add(link[1])
        if run["path"] != ".github/workflows/build.yml":
            continue
        if run["head_sha"] != sha:
            conflict = True
        elif latest is None:
            latest = job
            conflict |= outcome(jobs[0]) != outcome(job)
        elif outcome(job) != outcome(latest):
            conflict = True
    return latest, conflict, unavailable


def checks(sha):
    try:
        runs = api_list(f"commits/{sha}/check-runs?filter=all&per_page=100", "check_runs")
    except subprocess.CalledProcessError:
        runs = None
    jobs = sorted((j for j in runs or [] if j["name"] == "test" and (j.get("app") or {}).get("slug") == "github-actions"
                   and j["head_sha"] == sha), key=lambda j: j["id"], reverse=True)
    job, conflict, unavailable = build_job(sha, jobs)
    build = outcome(job) if job else "pending"
    # GitHub returns statuses newest first. A rejection anywhere in that
    # head's history takes precedence, as it does at merge time.
    try:
        history = api_list(f"commits/{sha}/statuses?per_page=100")
    except subprocess.CalledProcessError:
        history = None
    statuses = [s for s in history or [] if s["context"] == "Approval bot" and s.get("sha", sha) == sha]
    trusted = [s for s in statuses if (s["creator"] or {}).get("login") == BOT_LOGIN]
    bot = next(iter(trusted), None)
    if rejected(trusted):
        bot = next(s for s in trusted if s["state"] == "failure")
    review = {"success": "approved", "failure": "changes requested", "error": "error"}.get(
        bot["state"] if bot else None, "pending")
    fallback = f"{URL}/commit/{sha}/checks"
    link = (bot or {}).get("target_url") or ""
    match = re.fullmatch(re.escape(URL) + r"/actions/runs/([0-9]+)", link)
    run = workflow_run(match[1]) if match else None
    verified = approval_matches(run, sha) if run else None
    if not verified:
        link = fallback
    elif review == "pending" and run.get("status") == "completed":
        review = "interrupted"
    conflict = conflict or verified is False or (statuses and statuses[0] not in trusted)
    if build == "failed" or review == "changes requested":
        action = "Make corrections on a new commit."
    elif conflict or build not in ("passed", "pending") or review in ("error", "interrupted"):
        action = "Investigate interrupted or conflicting checks."
    elif unavailable or "pending" in (build, review):
        action = "Wait for checks."
    else:
        action = "Await remaining merge checks."
    lines = [f"- [Build: factory tests, sealed product tests, Bicep]({job['details_url'] if job else fallback}): {build}",
             f"- [Approval bot / Approver gate]({link}): {review}"]
    if runs is None or unavailable or (jobs and not job and not conflict):
        lines.append("- Build evidence unavailable.")
    if history is None:
        lines.append("- Approval evidence unavailable.")
    if conflict:
        lines.append("- Conflicting latest check; do not infer merge readiness.")
    return lines, action


def release_rules(ref):
    try:
        blob = api(f"contents/factory.toml?ref={ref}")
        if blob["encoding"] == "base64" and isinstance(blob["content"], str):
            return parse_project(base64.b64decode(blob["content"]).decode()).releases
    except (subprocess.CalledProcessError, ValueError, KeyError):
        return None
    return None


def recorded_rules(sha):
    prefix = f"tags/factory-policy/{sha}"
    try:
        refs = api(f"git/matching-refs/{prefix}")
    except subprocess.CalledProcessError:
        return None
    for record in refs:
        obj = record["object"]
        if (record["ref"] == f"refs/{prefix}" and obj["type"] == "commit"
                and re.fullmatch("[0-9a-f]{40}", obj["sha"])):
            return release_rules(obj["sha"])
    return None


def release_attempts(run):
    # The list endpoint replaces the outcome on rerun, keeping the same run ID.
    path = f"actions/runs/{run['id']}"
    latest = run.get("run_attempt", 1)
    for attempt in range(1, latest):
        previous = workflow_run(f"{run['id']}/attempts/{attempt}")
        if (previous and previous.get("run_attempt") == attempt and all(
                previous.get(key) == run[key] for key in ("id", "head_sha", "head_branch", "path", "event"))):
            yield f"{URL}/{path}/attempts/{attempt}", outcome(previous)
        else:
            yield None, "attempt evidence unavailable"
    yield f"{URL}/{path}" + (f"/attempts/{latest}" if latest > 1 else ""), outcome(run)


def release_paths(pr):
    count = pr.get("changed_files")
    if type(count) is not int or not 0 <= count <= 3000:
        return None
    try:
        files = api_list(f"pulls/{pr['number']}/files?per_page=100")
    except subprocess.CalledProcessError:
        return None
    # Verify entries before including both sides of a rename.
    paths = {item.get("filename") for item in files}
    if len(files) != count or len(paths) != count or not all(paths):
        return None
    for item in files:
        if item.get("status") == "renamed" and not item.get("previous_filename"):
            return None
        if item.get("previous_filename"):
            paths.add(item["previous_filename"])
    return paths


def releases(pr):
    sha = pr["merge_commit_sha"]
    rules = recorded_rules(sha)
    # The merged configuration can identify runs, not prove what the dispatcher used.
    names = {"release.yml", "release-agents.yml"} | set(rules or {}) | set(release_rules(sha) or {})
    required = set()
    lines = []
    if rules:
        paths = release_paths(pr)
        if paths is None:
            rules = None
            lines.append("- Complete changed-file evidence unavailable.")
        else:
            for name, patterns in rules.items():
                if any(path.startswith(p) if p.endswith("/") else path == p for path in paths for p in patterns):
                    required.add(name)
    if rules is None:
        lines.append("- Release requirements unknown: verified policy unavailable.")
    elif not required:
        lines.append("- No release required.")
    try:
        runs = api_list(f"actions/runs?head_sha={sha}&branch=main&per_page=100", "workflow_runs")
    except subprocess.CalledProcessError:
        lines.extend(f"- Release {name}: required" for name in sorted(required))
        lines.append("- Release evidence unavailable.")
        return lines, "Investigate unavailable release evidence."
    seen = {}
    for run in sorted(runs, key=lambda r: r["id"]):
        if (run["head_sha"] == sha and run["head_branch"] == "main"
                and run["event"] in ("push", "workflow_dispatch")):
            seen.setdefault(run["path"], []).append(run)
    states = set()
    for name in sorted(names):
        matches = seen.pop(".github/workflows/" + name, [])
        for run in matches:
            for link, state in release_attempts(run):
                label = f"[{name}]({link})" if link else name
                lines.append(f"- Release {label}: {state}")
                states.add(state)
        if not matches and name in required:
            lines.append(f"- Release {name}: missing evidence")
            states.add("missing")
    if rules is None:
        for candidates in seen.values():
            for run in candidates:
                lines.append(f"- Unclassified [merge run]({URL}/actions/runs/{run['id']}): {outcome(run)}")
    if states - {"passed", "pending", "missing"}:
        return lines, "Investigate the linked release."
    if "missing" in states:
        return lines, "Investigate missing release evidence."
    if "pending" in states:
        return lines, "Wait for release evidence."
    return lines, "Complete." if rules is not None else "Verify release requirements."


def visible_text(body):
    """Only top-level paragraph text can declare a link or reported authorship."""
    lines = []
    tokens = MarkdownIt().parse(body)
    for index, token in enumerate(tokens):
        if token.type == "inline" and token.level == 1 and tokens[index - 1].type == "paragraph_open":
            lines.append("".join(child.content if child.type == "text" and child.level == 0 else
                                 "\n" if child.type in ("softbreak", "hardbreak") else "\0"
                                 for child in token.children))
    return "\n".join(lines)


def preview(branch, number=0):
    require(os.environ["GH_REPO"] == FACTORY_REPO, "Wrong repository")
    task = TASK.fullmatch(branch)
    require(task or PRODUCT.fullmatch(branch), "Unsupported activity branch")
    pr = api(f"pulls/{int(number)}") if number else None
    if number:
        require(pr and pr["number"] == number and pr["base"]["ref"] == "main" and pr["head"]["ref"] == branch
                and (pr["head"]["repo"] or {}).get("full_name") == FACTORY_REPO, "Wrong PR")
        body = pr["body"] or ""
        visible = visible_text(body)
        head = pr["head"]["sha"]
    if task:
        key, part = task.groups()
        sha, issue = tracked(key, part)
        require(part in load_spec(key, sha).tasks, "Task not assigned in recorded specification")
        source = f"[{key}]({URL}/blob/{sha}/specs/{key}.md) / {part}"
        if pr:
            require(closing_issues(body) == [str(issue)], "Wrong task link")
            declared = re.findall(r"^Implementation: (.*)$", visible, re.M)
            writer = "Chat-assisted (reported)" if declared == ["Chat-assisted"] else "unknown"
        else:
            owner = FACTORY_REPO.split("/")[0]
            pulls = api_list(f"pulls?state=all&head={owner}:{branch}&base=main&per_page=100")
            require(not any(p["head"]["ref"] == branch and (p["head"]["repo"] or {}).get("full_name")
                            == FACTORY_REPO for p in pulls), "Specify the existing PR")
            require(api(f"issues/{issue}")["state"] == "open", "Task already closed")
    else:
        require(pr, "Missing generated PR")
        request, original = request_record(branch, body, head)
        issue = request["number"]
        source = f"[Original proposal]({URL}/commit/{original})"
        writer = "factory Developer (original proposal)"
        if head != original:
            writer += "; later edits unknown"
    if pr:
        require(re.findall(r"^Closes #([0-9]+)(?=\.?(?:\s|$))", visible, re.M | re.I) == [str(issue)],
                "Missing visible closing directive")
        references = re.findall(
            r"\b(?:close[sd]?|fix(?:es|ed)?|resolve[sd]?):?\s+"
            r"(?:(?:[\w.-]+/[\w.-]+)?#|https?://github\.com/[\w.-]+/[\w.-]+/issues/)[0-9]+\b",
            re.sub(r"<!--.*?-->", "", body, flags=re.S), re.I)
        require(len(references) == 1, "Conflicting closing directives")
        result = subprocess.run(
            ["gh", "pr", "view", str(number), "--repo", FACTORY_REPO, "--json",
             "headRefOid,closingIssuesReferences"], check=True, capture_output=True, encoding="utf-8")
        links = json.loads(result.stdout)
        require(links["headRefOid"] == head and
                [item["url"] for item in links["closingIssuesReferences"]] == [f"{URL}/issues/{issue}"],
                "GitHub closing records do not match the linked Issue and head")
    lines = [f"Issue [#{issue}]({URL}/issues/{issue}) | {source}", ""]
    if not pr:
        return issue, "\n".join([*lines, "**Next:** Waiting for a PR."])
    lines.extend([f"PR [#{number}]({URL}/pull/{number}) at `{head[:8]}`",
                  f"- Opened by: {role(pr['user'])}", f"- Implementation: {writer}"])
    evidence, action = checks(head)
    lines.extend(evidence)
    if pr["merged"]:
        lines.append(f"- [Merged]({URL}/commit/{pr['merge_commit_sha']}) by: {role(pr['merged_by'])}")
        delivery, action = releases(pr)
        lines.extend(delivery)
    elif pr["state"] == "closed":
        action = "Closed without merge."
    return issue, "\n".join([*lines, "", "**Next:** " + action])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("branch")
    parser.add_argument("pr", type=int, nargs="?", default=0)
    args = parser.parse_args()
    print(preview(args.branch, args.pr)[1])
