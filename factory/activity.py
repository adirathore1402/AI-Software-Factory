"""Read-only activity preview. Never render submitted prose or agent replies."""

import argparse
import base64
import os
import re
import subprocess
import tomllib

from github_api import BOT_LOGIN, api, api_list
from merge_pr import changed_paths, rejected
from product_request import closing_issues, request_record
from spec_issues import require, tracked
from specs import FACTORY_REPO

URL = f"https://github.com/{FACTORY_REPO}"
TASK = re.compile(r"task/(SPEC-[0-9]{3}-r[1-9][0-9]{0,3})/(T[0-9]{2})")
PRODUCT = re.compile(r"agent/issue-[1-9][0-9]*")


def role(user):
    if not user:
        return "unknown"
    if user.get("type") == "Bot":
        return "automation"
    if user.get("type") != "User" or not user.get("login"):
        return "unknown"
    return "owner" if user["login"] == FACTORY_REPO.split("/")[0] else "contributor"


def outcome(run):
    if run["status"] != "completed":
        return "pending"
    return {"success": "passed", "failure": "failed", "cancelled": "cancelled", "skipped": "skipped",
            "timed_out": "timed out"}.get(run["conclusion"], "inconclusive")


def build_job(sha, jobs):
    for job in jobs:
        link = re.fullmatch(re.escape(URL) + rf"/actions/runs/([0-9]+)/job/{job['id']}", job["details_url"] or "")
        if link:
            run = api(f"actions/runs/{link[1]}")
            if run["head_sha"] == sha and run["path"] == ".github/workflows/build.yml":
                return job
    return None


def checks(sha):
    runs = api_list(f"commits/{sha}/check-runs?filter=all&per_page=100", "check_runs")
    jobs = sorted((j for j in runs if j["name"] == "test" and j["app"]["slug"] == "github-actions"
                   and j["head_sha"] == sha), key=lambda j: j["id"], reverse=True)
    job = build_job(sha, jobs)
    build = outcome(job) if job else "pending"
    # GitHub returns statuses newest first. A rejection anywhere in that
    # head's history takes precedence, as it does at merge time.
    statuses = [s for s in api_list(f"commits/{sha}/statuses?per_page=100")
                if s["context"] == "Approval bot" and s.get("sha", sha) == sha]
    trusted = [s for s in statuses if (s["creator"] or {}).get("login") == BOT_LOGIN]
    bot = next(iter(trusted), None)
    if rejected(trusted):
        bot = next(s for s in trusted if s["state"] == "failure")
    review = {"success": "approved", "failure": "changes requested", "error": "error"}.get(
        bot["state"] if bot else None, "pending")
    conflict = (statuses and statuses[0] not in trusted) or (jobs and jobs[0] != job)
    if build == "failed" or review == "changes requested":
        action = "Make corrections on a new commit."
    elif conflict or build not in ("passed", "pending") or review == "error":
        action = "Investigate interrupted or conflicting checks."
    elif "pending" in (build, review):
        action = "Wait for checks."
    else:
        action = "Await remaining merge checks."
    fallback = f"{URL}/commit/{sha}/checks"
    link = (bot or {}).get("target_url") or ""
    match = re.fullmatch(re.escape(URL) + r"/actions/runs/([0-9]+)", link)
    run = api(f"actions/runs/{match[1]}") if match else None
    if not run or run["head_sha"] != sha or run["path"] != ".github/workflows/approve.yml":
        link = fallback
    lines = [f"- [Build: factory tests, sealed product tests, Bicep]({job['details_url'] if job else fallback}): {build}",
             f"- [Approval bot / Approver gate]({link}): {review}"]
    if conflict:
        lines.append("- Conflicting latest check; do not infer merge readiness.")
    return lines, action


def release_policy(sha, merger):
    policy = sha if role(merger) in ("owner", "contributor") else None
    if merger and merger.get("login") == BOT_LOGIN:
        prefix = f"tags/factory-policy/{sha}"
        policy = next((r["object"]["sha"] for r in api(f"git/matching-refs/{prefix}")
                       if r["ref"] == f"refs/{prefix}" and r["object"]["type"] == "commit"), None)
    blob = api(f"contents/factory.toml?ref={policy or sha}")
    if blob["encoding"] != "base64":
        raise ValueError("Missing configuration")
    rules = tomllib.loads(base64.b64decode(blob["content"]).decode())["releases"]
    if not isinstance(rules, dict) or any(
            not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.ya?ml", name)
            or not isinstance(patterns, list) or not patterns
            or not all(isinstance(p, str) and p for p in patterns) for name, patterns in rules.items()):
        raise ValueError("Invalid release configuration")
    return policy, rules


def releases(pr):
    sha = pr["merge_commit_sha"]
    try:
        policy, rules = release_policy(sha, pr["merged_by"])
    except (subprocess.CalledProcessError, ValueError, KeyError):
        policy, rules = None, {}
    required = set()
    lines = []
    if policy:
        paths = changed_paths(pr["number"])
        for name, patterns in rules.items():
            if any(path.startswith(p) if p.endswith("/") else path == p for path in paths for p in patterns):
                required.add(name)
    else:
        lines.append("- Release requirements unknown: verified policy unavailable.")
    runs = api_list(f"actions/runs?head_sha={sha}&branch=main&per_page=100", "workflow_runs")
    seen = {}
    for run in sorted(runs, key=lambda r: r["id"]):
        if (run["head_sha"] == sha and run["head_branch"] == "main"
                and run["event"] in ("push", "workflow_dispatch")):
            seen.setdefault(run["path"], []).append(run)
    states = set()
    for name in sorted(set(rules) | {"release.yml", "release-agents.yml"}):
        matches = seen.get(".github/workflows/" + name, [])
        for run in matches:
            state = outcome(run)
            lines.append(f"- Release [{name}]({URL}/actions/runs/{run['id']}): {state}")
            states.add(state)
        if not matches and name in required:
            lines.append(f"- Release {name}: missing evidence")
            states.add("missing")
    if policy and not required:
        lines.append("- No release required.")
    if states - {"passed", "pending", "missing"}:
        return lines, "Investigate the linked release."
    if "missing" in states:
        return lines, "Investigate missing release evidence."
    if "pending" in states:
        return lines, "Wait for release evidence."
    return lines, "Complete." if policy else "Verify release requirements."


def preview(branch, number=0):
    require(os.environ["GH_REPO"] == FACTORY_REPO, "Wrong repository")
    task = TASK.fullmatch(branch)
    require(task or PRODUCT.fullmatch(branch), "Unsupported activity branch")
    pr = api(f"pulls/{int(number)}") if number else None
    if pr:
        require(pr["number"] == number and pr["base"]["ref"] == "main" and pr["head"]["ref"] == branch
                and (pr["head"]["repo"] or {}).get("full_name") == FACTORY_REPO, "Wrong PR")
        body = pr["body"] or ""
        head = pr["head"]["sha"]
    if task:
        key, part = task.groups()
        sha, issue = tracked(key, part)
        source = f"[{key}]({URL}/blob/{sha}/specs/{key}.md) / {part}"
        if pr:
            require(closing_issues(body) == [str(issue)], "Wrong task link")
            visible = re.sub(r"<!--.*?-->", "", body, flags=re.S)
            declared = re.findall(r"^Implementation: (.*)$", visible.replace("\r", ""), re.M)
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
        writer = "factory Developer (original proposal)" + ("; later edits unknown" if head != original else "")
    if pr:
        # Both factory templates put the closing directive first, not in a
        # later quoted example, pasted log or code block.
        text = re.sub(r"<!--.*?-->", "", body, flags=re.S).replace("\r", "")
        require(re.match(rf"\n*(?:## What and why\n+)?Closes #{issue}(?:\. |\.?\n|\.?$)", text, re.I),
                "Missing leading closing directive")
    lines = [f"Issue [#{issue}]({URL}/issues/{issue}) | {source}", ""]
    if not pr:
        return issue, "\n".join([*lines, "**Next:** Waiting for a PR."])
    lines.extend([f"PR [#{number}]({URL}/pull/{number}) at `{head[:8]}`",
                  f"- Opened by: {role(pr['user'])}", f"- Implementation: {writer}"])
    evidence, action = checks(head)
    lines.extend(evidence)
    if pr["merged"]:
        lines.append(f"- [Merged]({URL}/commit/{pr['merge_commit_sha']}) by: {role(pr['merged_by'])}")
        delivery, next_step = releases(pr)
        lines.extend(delivery)
        if action == "Await remaining merge checks.":
            action = next_step
        elif next_step != "Complete.":
            action += " " + next_step
    elif pr["state"] == "closed":
        action = "Closed without merge."
    return issue, "\n".join([*lines, "", "**Next:** " + action])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("branch")
    parser.add_argument("pr", type=int, nargs="?", default=0)
    args = parser.parse_args()
    print(preview(args.branch, args.pr)[1])
