"""Replay a verified factory spec merge without repeating uncertain Issue writes."""

import base64
import os
import re
import subprocess
import time

from merge_pr import BOT_LOGIN, api, api_list
from specs import FACTORY_REPO, PATH, parse


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def approved_spec(number):
    require(re.fullmatch(r"[1-9][0-9]*", number), "Expected a PR number")
    pr = api(f"pulls/{number}")
    require(pr["merged"] and pr["base"]["ref"] == "main" and pr["merged_by"]["login"] == BOT_LOGIN
            and pr["head"]["repo"]["full_name"] == FACTORY_REPO, "Expected an automated factory merge")
    head = pr["head"]["sha"]
    statuses = api_list(f"commits/{head}/statuses?per_page=100")
    bot = next((s for s in statuses if s["context"] == "Approval bot"), None)
    require(bot and bot["creator"]["login"] == BOT_LOGIN and bot["state"] == "success", "Missing approval")
    run = re.fullmatch(rf"https://github.com/{FACTORY_REPO}/actions/runs/([0-9]+)", bot["target_url"] or "")
    require(run, "Missing review run")
    review = api(f"actions/runs/{run[1]}")
    require(review["path"] == ".github/workflows/approve.yml" and review["event"] == "pull_request_target"
            and review["head_sha"] == head, "Untrusted review run")
    sha = pr["merge_commit_sha"]
    files = api(f"commits/{sha}")["files"]
    require(len(files) == 1 and files[0]["status"] == "added", "Expected a single new file")
    path = files[0]["filename"]
    require(PATH.fullmatch(path), "Not a spec")
    blob = api(f"contents/{path}?ref={head}")
    require(blob["sha"] == files[0]["sha"] and blob["encoding"] == "base64", "Spec changed after review")
    return parse(path, base64.b64decode(blob["content"]).decode("utf-8")), sha


def active(spec, sha):
    tree = api("git/trees/main?recursive=1")
    require(not tree["truncated"], "Cannot verify the complete tree")
    key, revision = spec.key.split("-r")
    revisions = [int(m[2]) for entry in tree["tree"] if (m := PATH.fullmatch(entry["path"])) and m[1] == key]
    require(revisions and max(revisions) == int(revision), "Missing or superseded specification")
    path = f"specs/{spec.key}.md"
    require(api(f"contents/{path}?ref=main")["sha"] == api(f"contents/{path}?ref={sha}")["sha"],
            "Spec on main differs from approved version")


def records(prefix, sha):
    refs = api(f"git/matching-refs/tags/{prefix}")
    require(all(ref["object"]["sha"] == sha for ref in refs), "Task record points at another revision")
    return {ref["ref"].removeprefix(f"refs/tags/{prefix}") for ref in refs}


def reserve(prefix, name, sha):
    """Only a successful create (not an already existing ref) grants the right to write."""
    try:
        api("git/refs", "-X", "POST", "-f", f"ref=refs/tags/{prefix}{name}", "-f", f"sha={sha}")
    except subprocess.CalledProcessError:
        if name not in records(prefix, sha):
            raise
        return False
    return True


def linked(refs):
    require("claim" in refs and len(refs) == 2, "Inconsistent task records")
    match = re.fullmatch(r"issue-([0-9]+)-([0-9]+)", next(iter(refs - {"claim"})))
    require(match, "Invalid task link")
    issue = api(f"issues/{match[1]}")
    require("pull_request" not in issue and issue["id"] == int(match[2]) and issue["user"]["login"] == BOT_LOGIN,
            "Linked Issue identity changed")
    return issue["number"]


def handoff(spec, sha, task):
    prefix = f"factory-task/{spec.key}/{task}/"
    marker = f"<!-- {prefix}{sha} -->"
    refs = records(prefix, sha)
    if refs and refs != {"claim"}:
        return linked(refs)
    if not refs and reserve(prefix, "claim", sha):
        lines = [f"- {key}: {spec.criteria[key]}" for key in spec.tasks[task]]
        url = f"https://github.com/{FACTORY_REPO}/blob/{sha}/specs/{spec.key}.md"
        body = "\n".join([marker, "", spec.ask, "", f"[{spec.key}]({url}) / {task}", "", *lines])
        issue = api("issues", "-X", "POST", "-f", f"title={spec.key} / {task}", "-f", f"body={body}")
    else:
        # A concurrent writer or a lost response. Never retry the Issue POST here.
        for delay in (1, 3, 5):
            time.sleep(delay)
            refs = records(prefix, sha)
            if refs != {"claim"}:
                return linked(refs)
            matches = [
                item for item in api_list("issues?state=all&per_page=100")
                if "pull_request" not in item and item["user"]["login"] == BOT_LOGIN
                and (item["body"] or "").split("\n", 1)[0].strip() == marker
            ]
            require(len(matches) <= 1, "Blocked: more than one matching Issue")
            if matches:
                issue = matches[0]
                break
        else:
            raise SystemExit("Blocked: uncertain creation. Reconcile the claim before proceeding.")
    reserve(prefix, f"issue-{issue['number']}-{issue['id']}", sha)
    return linked(records(prefix, sha))


def main():
    require(os.environ["GH_REPO"] == FACTORY_REPO and os.environ["GITHUB_REF"] == "refs/heads/main",
            "Expected a factory workflow on main")
    spec, sha = approved_spec(os.environ["PR_NUMBER"])
    for task in spec.tasks:
        active(spec, sha)
        number = handoff(spec, sha, task)
        print(f"{spec.key} {task}: Issue #{number}")


if __name__ == "__main__":
    main()
