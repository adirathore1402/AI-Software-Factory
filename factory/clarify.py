"""Clarify a draft from Git data. Only the separate publisher may update the PR."""

import base64
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import specs
from checks import Problem, check_secrets
from github_api import BOT_LOGIN, api, api_list
from spec_issues import require

MARKER = "### Factory questions\n"
DONE = MARKER + "\nClarification complete. The updated spec still needs independent review."


def plain(value):
    require(isinstance(value, str) and 0 < len(value) <= 400 and value.strip() == value
            and value.isprintable() and not re.search(r"[@<>`]|https?://", value), "Expected short plain text")
    check_secrets({"Draft answer": value})
    return value


def draft(path, text):
    missing = not re.search(r"^## Acceptance criteria\r?$", text, re.M)
    if missing:
        text += "\n## Acceptance criteria\n- Pending\n"
    request = specs.submission(path, text)
    return {"goal": request.ask, "examples": list(request.tests),
            "criteria": [] if missing else list(request.criteria.values())}


def eligible(pr, owner):
    return (pr["state"] == "open" and pr["draft"] and pr["user"]["id"] == owner
            and pr["base"]["ref"] == "main" and pr["head"]["ref"] != "main"
            and pr["head"]["repo"] and pr["head"]["repo"]["full_name"] == specs.FACTORY_REPO
            and pr["changed_files"] == 1)


def snapshot(number, event):
    repo = event["repository"]
    owner = repo["owner"]["id"]
    require(repo["full_name"] == os.environ["GH_REPO"] == specs.FACTORY_REPO, "Wrong repository")
    pr = api(f"pulls/{number}")
    if not eligible(pr, owner) or event["sender"]["id"] != owner:
        return None
    head = pr["head"]["sha"]
    if "pull_request" in event and event["pull_request"]["head"]["sha"] != head:
        return None
    files = api(f"pulls/{number}/files")
    if len(files) != 1 or files[0]["status"] != "added":
        return None
    path = files[0]["filename"]
    if not specs.PATH.fullmatch(path):
        return None
    tree = api(f"git/trees/{head}?recursive=1")
    require(not tree["truncated"] and any(entry["path"] == path and entry["mode"] == "100644"
            and entry["sha"] == files[0]["sha"] for entry in tree["tree"]), "Draft is not a regular spec")
    blob = api(f"git/blobs/{files[0]['sha']}")
    require(blob["encoding"] == "base64" and blob["size"] <= 120000, "Invalid draft blob")
    text = base64.b64decode(blob["content"]).decode("utf-8")
    comments = [c for c in api_list(f"issues/{number}/comments?per_page=100")
                if c["user"]["login"] == BOT_LOGIN and c["body"].startswith(MARKER)]
    require(len(comments) <= 1, "Multiple clarification comments")
    comment = comments[0] if comments else {}
    return {"number": number, "branch": pr["head"]["ref"], "head": head, "path": path,
            "request": draft(path, text), "comment": comment.get("id"), "body": comment.get("body", "")}


def questions(items):
    require(isinstance(items, list) and 1 <= len(items) <= 10, "Invalid question count")
    for i, item in enumerate(items):
        require(isinstance(item, dict) and item.keys() == {"kind", "question", "suggestion"}
                and (item["kind"] == "detail" or (i == 0 and item["kind"] == "goal")), "Invalid question")
        plain(item["question"])
        plain(item["suggestion"])
    return items


def render(state):
    lines = [MARKER, "Pending. Reply with this first line, then one line per answer, e.g. `1: yes` "
             "to accept a suggestion or `1: your answer`.", "", f"`/answer {state['round']}`", ""]
    for i, item in enumerate(questions(state["open"]), 1):
        lines.append(f"{i}. {item['question']} Suggested: {item['suggestion']}")
    # Keep state in the same bot-owned comment; never interpret Markdown as answers.
    data = base64.b64encode(json.dumps(state, ensure_ascii=False).encode()).decode()
    body = "\n".join(lines) + f"\n\n<!-- draft:{data} -->"
    require(len(body) < 65000, "Too many answers; revise the draft")
    return body


def conversation(current, event):
    head = current["head"]
    state = {"head": head, "goal": current["request"]["goal"], "answers": [], "open": []}
    if current["body"] and current["body"] != DONE:
        match = re.search(r"<!-- draft:([a-zA-Z0-9+/=]+) -->$", current["body"])
        require(match, "Missing question state")
        prior = json.loads(base64.b64decode(match[1], validate=True))
        if prior["head"] == head:
            state = prior
    if "comment" not in event:
        return None if state["open"] else state
    reply = event["comment"]
    lines = reply["body"].strip().splitlines()
    if (not state["open"] or reply["user"]["id"] != event["repository"]["owner"]["id"]
            or not lines or lines[0] != f"/answer {state['round']}"):
        return None
    require(len(lines) > 1, "Supply at least one numbered answer")
    answered = set()
    for line in lines[1:]:
        match = re.fullmatch(r"([1-9][0-9]?): (.+)", line)
        require(match and int(match[1]) <= len(state["open"]), "Reply with a current question number")
        index = int(match[1]) - 1
        require(index not in answered, "Answer each question once")
        answered.add(index)
        item = state["open"][index]
        value = plain(match[2].strip())
        if value.lower() == "yes":
            value = item["suggestion"]
        if item["kind"] == "goal":
            require(value.lower() != "no", "Supply a replacement goal or confirm with yes")
            state["goal"] = value
        state["answers"].append({"kind": item["kind"], "question": item["question"], "answer": value})
    state["open"] = [item for i, item in enumerate(state["open"]) if i not in answered]
    return state


def proposal(current, state, ask):
    if state["open"]:
        return {"questions": state["open"]}
    data = {**current["request"], "goal": state["goal"], "answers": state["answers"]}
    return json.loads(ask("Planner", "DRAFT SPEC\n" + json.dumps(data)))


def completed(current, state, result):
    require(result.keys() in ({"criteria"}, {"tests", "criteria"}), "Invalid proposed spec")
    path = current["path"]
    lines = ["# " + Path(path).stem, "", "## Product ask", "", state["goal"]]
    for field, heading in (("tests", "Tests"), ("criteria", "Acceptance criteria")):
        entries = result.get(field, [])
        require(isinstance(entries, list) and (field == "tests" or entries), f"Missing {field}")
        original = current["request"]["examples" if field == "tests" else field]
        bullets = ["- " + entry for entry in original]
        if field == "tests":
            for item in state["answers"]:
                if item["kind"] == "detail":
                    bullets.append(f"- Owner decision: {plain(item['question'])} Answer: {plain(item['answer'])}")
        for entry in entries:
            if entry not in original:
                value = plain(entry)
                if field == "criteria":
                    bullets.append("- " + value)
        if bullets:
            lines.extend(["", "## " + heading, "", *bullets])
    text = "\n".join(lines) + "\n"
    specs.submission(path, text)
    return text


def publish(current, state, result):
    number = current["number"]
    require(isinstance(result, dict), "Invalid Planner response")
    if result.keys() == {"questions"}:
        if state["open"]:
            require(state["open"] == result["questions"], "Remaining questions changed")
        state["open"] = questions(result["questions"])
        asked = {item["question"].casefold() for item in state["answers"]}
        for item in state["open"]:
            require(item["question"].casefold() not in asked, "Repeated question")
            asked.add(item["question"].casefold())
        state["round"] = os.environ["GITHUB_RUN_ID"]
        endpoint = (f"issues/comments/{current['comment']}" if current["comment"]
                    else f"issues/{number}/comments")
        api(endpoint, "-X", "PATCH" if current["comment"] else "POST", "-f", "body=" + render(state))
        print("Waiting for the owner's answers")
        return
    require(not state["open"], "Unanswered questions")
    path = current["path"]
    text = completed(current, state, result)
    branch = current["branch"]
    # GitHub compares the branch tip atomically, not just the old file contents.
    mutation = """mutation($input:CreateCommitOnBranchInput!){
      createCommitOnBranch(input:$input){commit{oid}}}"""
    commit = {"branch": {"repositoryNameWithOwner": specs.FACTORY_REPO, "branchName": branch},
              "expectedHeadOid": current["head"], "message": {"headline": "Complete the draft product request",
              "body": "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"},
              "fileChanges": {"additions": [{"path": path, "contents": base64.b64encode(text.encode()).decode()}]}}
    response = subprocess.run(["gh", "api", "graphql", "--input", "-"], capture_output=True, check=True,
                              input=json.dumps({"query": mutation, "variables": {"input": commit}}).encode())
    head = json.loads(response.stdout)["data"]["createCommitOnBranch"]["commit"]["oid"]
    # The PR read can lag behind the branch mutation. Never repeat the commit.
    for delay in (0, 1, 3, 5):
        if delay:
            time.sleep(delay)
        pr = api(f"pulls/{number}")
        require(pr["state"] == "open" and pr["draft"] and pr["base"]["ref"] == "main"
                and pr["head"]["ref"] == branch, "Draft moved")
        if pr["head"]["sha"] == head:
            break
        require(pr["head"]["sha"] == current["head"], "Draft moved")
    else:
        raise SystemExit("Completed commit not visible on the draft. Check the PR before retrying.")
    if current["comment"]:
        api(f"issues/comments/{current['comment']}", "-X", "PATCH", "-f", "body=" + DONE)
    subprocess.run(["gh", "pr", "ready", str(number)], check=True)
    subprocess.run(["gh", "workflow", "run", "build.yml", "--ref", branch], check=True)
    subprocess.run(["gh", "workflow", "run", "approve.yml", "--ref", "main",
                    "-f", f"pr={number}", "-f", f"revision={head}"], check=True)


def main():
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    number = int(event.get("issue", event.get("pull_request"))["number"])
    current = snapshot(number, event)
    if not current or not (state := conversation(current, event)):
        print("No matching draft or current reply")
        return
    file = Path(os.environ["RESULT_FILE"])
    if sys.argv[1] == "plan":
        from azure.core.exceptions import AzureError
        from openai import OpenAIError
        from orchestrator import connect
        try:
            with connect() as ask:
                result = proposal(current, state, ask)
        except (AzureError, OpenAIError):
            raise SystemExit("Planner unavailable") from None
        check_secrets({"Proposal": json.dumps(result, ensure_ascii=False)})
        file.write_text(json.dumps({"draft": current, "result": result}), encoding="utf-8")
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            print("proposed=true", file=output)
    elif sys.argv[1] == "publish":
        data = json.loads(file.read_text(encoding="utf-8"))
        require(data["draft"] == current, "Draft or questions changed while planning")
        publish(current, state, data["result"])
    else:
        raise SystemExit("Expected plan or publish")


if __name__ == "__main__":
    try:
        main()
    except (Problem, ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        raise SystemExit("Clarification stopped. Check the draft, answer format and workflow access.") from None
