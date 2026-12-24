"""Render trusted GitHub records, never submitted prose, on both sides of a task."""

import base64
import json
import os
import re
import subprocess
import tomllib
from pathlib import Path

from checks import Problem
from github_api import BOT_LOGIN, api, api_list
from merge_pr import changed_paths, rejected
from product_request import closing_issues, request_record
from spec_issues import approved_spec, require, tracked
from specs import FACTORY_REPO

URL = f"https://github.com/{FACTORY_REPO}"
MARK = "<!-- factory-activity -->"
TASK = re.compile(r"task/(SPEC-[0-9]{3}-r[1-9][0-9]{0,3})/(T[0-9]{2})")


def branches(number, event):
    if number:
        return [(api(f"pulls/{int(number)}")["head"]["ref"], int(number))]
    run = event["workflow_run"]
    sha = run["head_sha"]
    if run["path"] == ".github/workflows/build.yml":
        return [(pr["head"]["ref"], pr["number"]) for pr in api_list(f"commits/{sha}/pulls")
                if pr["head"]["sha"] == sha and pr["head"]["ref"] == run["head_branch"]]
    if run["head_branch"] != "main":
        return []
    if run["path"] == ".github/workflows/spec-issues.yml":
        match = re.fullmatch(r"Spec handoff PR ([0-9]+)", run["display_title"])
        require(match, "Missing handoff identity")
        spec, _ = approved_spec(match[1])
        return [(f"task/{spec.key}/{task}", 0) for task in spec.tasks
                if run["conclusion"] == "success" or any(
                    "/issue-" in ref["ref"] for ref in api(f"git/matching-refs/tags/factory-task/{spec.key}/{task}/"))]
    return [(pr["head"]["ref"], pr["number"]) for pr in api_list(f"commits/{sha}/pulls")
            if pr["merge_commit_sha"] == sha]


def role(user):
    if not user:
        return "unknown"
    if user["type"] == "Bot":
        return "automation"
    return "owner" if user["login"] == FACTORY_REPO.split("/")[0] else "contributor"


def build_job(sha, runs):
    for job in sorted(runs, key=lambda r: r["id"], reverse=True):
        if job["name"] != "test" or job["app"]["slug"] != "github-actions" or job["head_sha"] != sha:
            continue
        match = re.fullmatch(re.escape(URL) + rf"/actions/runs/([0-9]+)/job/{job['id']}", job["details_url"] or "")
        if match:
            run = api("actions/runs/" + match[1])
            if run["head_sha"] == sha and run["path"] == ".github/workflows/build.yml":
                return job
    return None


def outcome(run):
    if run["status"] != "completed":
        return "pending"
    return {"success": "passed", "failure": "failed", "cancelled": "cancelled",
            "skipped": "skipped", "timed_out": "timed out"}.get(run["conclusion"], "inconclusive")


def check_history(sha, runs, trusted):
    verdicts = {"success": "approved", "failure": "changes requested", "error": "error"}
    events = {}
    for status in reversed(trusted):
        if status.get("created_at"):
            events.setdefault(status["created_at"], {})["review"] = verdicts.get(status["state"], "pending")
    for job in sorted(runs, key=lambda item: item["id"]):
        if not build_job(sha, [job]):
            continue
        if job.get("created_at"):
            events.setdefault(job["created_at"], {})["build"] = (job["id"], "pending")
        if job.get("completed_at"):
            events.setdefault(job["completed_at"], {})["build"] = (job["id"], outcome(job))
    history = []
    current, result, decision = 0, "pending", "pending"
    for _, changes in sorted(events.items()):
        if "build" in changes and changes["build"][0] >= current:
            current, result = changes["build"]
        if decision != "changes requested":
            decision = changes.get("review", decision)
        snapshot = f"Build {result}; review {decision}"
        if (history or (result, decision) != ("pending", "pending")) and (not history or history[-1] != snapshot):
            history.append(snapshot)
    return history[-8:]


def checks(sha):
    runs = api_list(f"commits/{sha}/check-runs?filter=all&per_page=100", "check_runs")
    job = build_job(sha, runs)
    gate = max((r for r in runs if r["name"] == "test" and r["app"]["slug"] == "github-actions"),
               key=lambda r: r["id"], default=None)
    tests = outcome(job) if job else "pending"
    statuses = api_list(f"commits/{sha}/statuses?per_page=100")
    trusted = [s for s in statuses if s["context"] == "Approval bot"
               and (s["creator"] or {}).get("login") == BOT_LOGIN]
    bot = next(iter(trusted), None)
    review = "pending"
    if rejected(statuses):
        review = "changes requested"
        bot = next(s for s in trusted if s["state"] == "failure")
    elif bot:
        review = {"success": "approved", "error": "error"}.get(bot["state"], "pending")
    latest = next((s for s in statuses if s["context"] == "Approval bot"), None)
    blocked = latest and (latest["creator"] or {}).get("login") != BOT_LOGIN
    if blocked:
        review += " (gate blocked: untrusted latest status)"
    if tests == "failed" or review.startswith("changes requested"):
        action = "Make corrections on a new commit."
    elif tests not in ("passed", "pending"):
        action = "Investigate and rerun Build."
    elif blocked:
        action = "Investigate the conflicting approval status."
    elif review == "error":
        action = "Investigate the review run."
    elif "pending" in (tests, review):
        action = "Wait for checks."
    else:
        action = "Await merge checks and thread resolution."
    if gate and gate != job and (gate["status"] != "completed" or gate["conclusion"] != "success"):
        tests += " (gate blocked: another test check is not green)"
        action = "Investigate the conflicting test check. " + action
    fallback = f"{URL}/commit/{sha}/checks"
    build = job["details_url"] if job else fallback
    link = bot and bot.get("target_url")
    approval = link if link and re.fullmatch(re.escape(URL) + r"/actions/runs/[0-9]+", link) else fallback
    milestones = check_history(sha, runs, trusted)
    return tests, review, action, build, approval, milestones


def release(name, sha):
    runs = api_list(f"actions/workflows/{name}/runs?head_sha={sha}&branch=main", "workflow_runs")
    run = max((r for r in runs if r["head_sha"] == sha and r["head_branch"] == "main"
               and r["event"] in ("push", "workflow_dispatch")), key=lambda r: r["id"], default=None)
    if not run:
        return name, "pending"
    label = f"[{name}]({URL}/actions/runs/{run['id']})"
    return label, outcome(run)


def historical_releases(merge, paths, automated=False):
    if automated:
        prefix = f"tags/factory-policy/{merge}"
        refs = api(f"git/matching-refs/{prefix}")
        policy = next((ref["object"]["sha"] for ref in refs if ref["ref"] == f"refs/{prefix}"), None)
        if not policy:
            yield None
            return
        merge = policy or merge
    blob = api(f"contents/factory.toml?ref={merge}")
    require(blob["encoding"] == "base64", "Missing release configuration")
    rules = tomllib.loads(base64.b64decode(blob["content"]).decode()).get("releases", {})
    for name, patterns in rules.items():
        require(re.fullmatch(r"[\w.-]+\.ya?ml", name), "Unexpected release name")
        if any(path.startswith(p) if p.endswith("/") else path == p for p in patterns for path in paths):
            yield name


def progress(pr, writer):
    n, sha = pr["number"], pr["head"]["sha"]
    tests, review, action, build, approval, milestones = checks(sha)
    lines = [f"PR [#{n}]({URL}/pull/{n}) at `{sha[:8]}`",
             f"- Opened by: {role(pr['user'])}",
             f"- Implementation: {writer}",
             f"- [Build: factory tests, sealed product tests, Bicep]({build}): {tests}",
             f"- [Approval bot / Approver gate]({approval}): {review}"]
    if milestones:
        lines.append("- Check history: " + " → ".join(milestones))
    if pr["merged"]:
        merge = pr["merge_commit_sha"]
        if pr.get("merged_at"):
            before = pr["merged_at"]
            evidence = api_list(f"commits/{sha}/statuses?per_page=100")
            history = [s for s in evidence if s["context"] == "Approval bot" and s["created_at"] <= before]
            verdict = history[0] if history and not rejected(history) else None
            jobs = api_list(f"commits/{sha}/check-runs?filter=all&per_page=100", "check_runs")
            # Without a queue timestamp a newer attempt might already have been waiting.
            prior = build_job(sha, [j for j in jobs if not j.get("created_at") or j["created_at"] <= before])
            if any(j.get("created_at", "") > before for j in jobs if j["name"] == "test"):
                lines.append("- Latest checks include a post-merge rerun; see earlier evidence below.")
            if (verdict and verdict["state"] == "success" and (verdict["creator"] or {}).get("login") == BOT_LOGIN
                    and prior and prior.get("completed_at") and prior["completed_at"] <= before
                    and prior["conclusion"] == "success"):
                link = verdict.get("target_url") or ""
                if not re.fullmatch(re.escape(URL) + r"/actions/runs/[0-9]+", link):
                    link = f"{URL}/commit/{sha}/checks"
                lines.append(f"- Before merge: [Build passed]({prior['details_url']}); [Approval bot approved]({link}).")
            elif prior and not prior.get("created_at") and not prior.get("completed_at"):
                earlier = build_job(sha, [j for j in jobs if j.get("completed_at") and j["completed_at"] <= before])
                if earlier:
                    lines.append(f"- [Earlier completed Build]({earlier['details_url']}): {outcome(earlier)}. "
                                 "Rerun queue time unknown.")
        lines.append(f"- [Merged]({URL}/commit/{merge}) by: {role(pr['merged_by'])}")
        states = set()
        automated = (pr["merged_by"] or {}).get("login") == BOT_LOGIN
        for name in historical_releases(merge, changed_paths(n), automated):
            if name is None:
                lines.append("- Release requirements unknown: missing policy record")
                states.add("unknown")
                for known in ("release.yml", "release-agents.yml"):
                    link, state = release(known, merge)
                    if link != known:
                        lines.append(f"- Release {link}: {state}")
                        states.add(state)
                continue
            link, state = release(name, merge)
            lines.append(f"- Release {link}: {state}")
            states.add(state)
        action = ""
        if "failed" in states:
            action += " Release failed. Investigate the linked run."
        elif states - {"passed", "pending", "unknown"}:
            action += " Release incomplete. Check the run before retrying."
        elif "pending" in states:
            action += " Wait for release evidence for this merge."
        elif "unknown" in states:
            action += " Verify release requirements."
        action = action.strip() or "Complete."
        if not states:
            action += " No release required."
            if tests == "failed" or review.startswith("changes requested"):
                action = "Investigate failed checks for follow-up corrections. No release required."
    elif pr["state"] == "closed":
        action = "Closed without merge."
    transitions = []
    if tests != "pending" or review != "pending":
        for state in ["Build pending; review pending", *(milestones if pr["merged"] else milestones[:-1])]:
            transitions.append("\n".join([*lines[:3], f"- Check history: {state}",
                                          f"- [Check evidence]({URL}/commit/{sha}/checks)"]))
    return "\n".join([*lines, "", "**Next:** " + action]), transitions


def existing(number):
    comments = api_list(f"issues/{number}/comments?per_page=100")
    own = [c for c in comments if c["user"]["login"] == BOT_LOGIN and c["body"].startswith(MARK + "\n")]
    require(len(own) <= 1, "Duplicate activity reports")
    return own[0] if own else None


def write(number, comment, body):
    if not comment:
        return api(f"issues/{number}/comments", "-X", "POST", "-f", "body=" + body)
    if comment["body"] != body:
        api(f"issues/comments/{comment['id']}", "-X", "PATCH", "-f", "body=" + body)
        comment["body"] = body
    return comment


def publish(number, body, *, existing_only=False):
    comment = existing(number)
    if comment or not existing_only:
        write(number, comment, body)


def paired(pages, transitions, report):
    comments = {page: existing(page) for page in pages}
    if transitions:
        revision = transitions[0].split("\n- Opened by:", 1)[0]
        for index, snapshot in enumerate(transitions):
            for page, comment in comments.items():
                if comment and comment["body"].startswith(revision):
                    old = comment["body"]
                    if old in transitions and transitions.index(old) >= index:
                        continue
                    if old not in transitions and (not index or old.count("): pending") != 2):
                        continue
                comments[page] = write(page, comment, snapshot)
    for page, comment in comments.items():
        write(page, comment, report)


def refresh(branch, requested=0):
    owner = FACTORY_REPO.split("/")[0]
    task = TASK.fullmatch(branch)
    if task:
        key, part = task.groups()
        sha, number = tracked(key, part)
    else:
        number = int(branch.split("-")[-1])
    pulls = api_list(f"pulls?state=all&head={owner}:{branch}&base=main&per_page=100")
    pulls = [p for p in pulls if p["head"]["ref"] == branch
             and (p["head"]["repo"] or {}).get("full_name") == FACTORY_REPO]
    if not task:
        bound = []
        for item in pulls:
            try:
                request_record(branch, f"Closes #{number}", item["head"]["sha"], merged=bool(item.get("merged_at")))
            except (Problem, subprocess.CalledProcessError):
                print("::warning::Excluded unverified product candidate")
            else:
                bound.append(item)
        require(bound, "No verified product PR")
        pulls = bound
    linked = [p for p in pulls if closing_issues(p["body"] or "") == [str(number)]]
    for old in pulls:
        if (old not in linked and old["head"]["ref"] == branch
                and (old["head"]["repo"] or {}).get("full_name") == FACTORY_REPO):
            publish(old["number"], MARK + "\n### Factory activity\n\nLink invalid. Check the closing reference.",
                    existing_only=True)
    if pulls and not linked:
        if task:
            publish(number, f"{MARK}\n### Factory activity\n\n[{key}]({URL}/blob/{sha}/specs/{key}.md)"
                    " | Waiting for a correctly linked PR.", existing_only=bool(requested))
            if not requested:
                return
        else:
            publish(number, MARK + "\n### Factory activity\n\nWaiting for a verified PR.", existing_only=True)
        raise SystemExit("Wrong task link")
    if requested and not any(p["number"] == requested for p in linked):
        refresh(branch)
        return
    current = max(linked, key=lambda p: (p["state"] == "open", bool(p.get("merged_at")),
                                        p.get("closed_at") or "", p["number"]), default=None)
    latest = current["number"] if current else None
    target = requested or latest
    pr = api(f"pulls/{target}") if target else None
    if pr:
        require(pr["number"] == target and pr["base"]["ref"] == "main" and pr["head"]["ref"] == branch
                and pr["head"]["repo"]["full_name"] == FACTORY_REPO, "PR changed")
        body = pr["body"] or ""
    if task:
        source = f"[{key}]({URL}/blob/{sha}/specs/{key}.md) / {part}"
        if pr:
            require(closing_issues(body) == [str(number)], "Wrong task link")
            visible = re.sub(r"<!--.*?-->", "", body, flags=re.S)
            declared = re.findall(r"^Implementation: (.*)$", visible.replace("\r", ""), re.M)
            writer = "Chat-assisted (reported)" if declared == ["Chat-assisted"] else "unknown"
    else:
        require(pr, "Missing generated PR")
        issue, original = request_record(branch, body, pr["head"]["sha"], merged=pr["merged"])
        number = issue["number"]
        source = f"[Original proposal]({URL}/commit/{original})"
        writer = "factory Developer (original proposal)"
        if original != pr["head"]["sha"]:
            writer += "; later edits unknown"
    result, first = progress(pr, writer) if pr else ("**Next:** Waiting for a PR.", [])
    header = f"{MARK}\n### Factory activity\n\nIssue [#{number}]({URL}/issues/{number}) | {source}\n\n"
    report = header + result
    transitions = [header + item for item in first]
    pages = [number] if target == latest else []
    if target != latest:
        refresh(branch)
    if pr:
        pages.append(pr["number"])
    paired(pages, transitions, report)


def main():
    require(os.environ["GH_REPO"] == FACTORY_REPO and os.environ["GITHUB_REF"] == "refs/heads/main",
            "Report only from main")
    if branch := os.getenv("ACTIVITY_BRANCH"):
        require(supported(branch), "Invalid activity branch")
        refresh(branch, int(os.environ["TARGET_PR"]))
    else:
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
        targets = [dict(branch=b, number=n) for b, n in branches(os.getenv("PR_NUMBER"), event) if supported(b)]
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            print("branches=" + json.dumps(targets), file=output)


def supported(branch):
    return TASK.fullmatch(branch) or re.fullmatch(r"agent/issue-[1-9][0-9]*", branch)


if __name__ == "__main__":
    main()
