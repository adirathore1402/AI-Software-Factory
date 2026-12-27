import json
import subprocess
from types import SimpleNamespace

import pytest
import yaml

import product_request
import progress
import ready
from checks import Problem
from project import FACTORY

PROJECT = "https://github.com/owner/project"
LINK = f"[open PR #12]({PROJECT}/pull/12)"
AGENTS = "- ✅ Plan made\n- ✅ Tests passed\n- ✅ Approved by the Reviewer agent"
HEAD, ORIGINAL = "a" * 40, "b" * 40
BRANCH = "agent/issue-7"
DISPATCH = "actions/workflows/approve.yml/dispatches"
BOT = {"login": progress.BOT_LOGIN}


@pytest.fixture
def work(tmp_path, monkeypatch):
    """Run the entry point against a stopped product PR. Only the GitHub CLI is replaced."""
    issue = dict(number=7, id=32, user={"id": 9}, state="open", title="Private title", body="Private text",
                 labels=[{"name": "ready"}, {"name": "in-review"}])
    repo = dict(id=4, full_name="owner/project", owner={"id": 9}, default_branch="trunk")
    event = dict(action="labeled", issue=issue, repository=repo, sender={"id": 9}, label={"name": "ready"})
    pr = dict(number=12, user=BOT, state="open", draft=False, merged_at=None, merged=False, body="Closes #7",
              head=dict(ref=BRANCH, sha=HEAD, repo=repo), base=dict(ref="trunk", repo=repo))
    shown = ("<!-- factory-progress 55 -->\n<!-- factory-review 1000 -->\n### Factory progress\n\n"
             f"⛔ **Stopped**: {LINK}\n\nA comment on the PR is unresolved.\n\n{AGENTS}\n\n**Next:** Resolve it.")
    status = dict(context="Approval bot", creator=BOT, state="success", target_url=f"{PROJECT}/actions/runs/88")
    test = dict(name="test", id=1, app={"slug": "github-actions"}, status="completed", conclusion="success")
    output = tmp_path / "output"
    payload = tmp_path / "event"
    data = SimpleNamespace(issue=issue, event=event, pr=pr, status=status, older=[], test=test, shown=shown,
                           history=[pr], opened=[pr], refs=[], reviews=[], threads=[{"isResolved": True}],
                           sent=[], edits=[], output=output, active=False, receipt=99, fail="", missing=False)
    record = "Factory-request: " + product_request.fingerprint(issue)

    def answer(path, options):
        if path == data.fail:
            raise subprocess.CalledProcessError(1, "private diagnostic")
        if path == "graphql":
            items = data.threads if any("reviewThreads" in arg for arg in options) else data.reviews
            return [{"data": {"repository": {"pullRequest": {"found": {"nodes": items}}}}}]
        if path == "issues/comments/10":
            assert options[:3] == ["--method", "PATCH", "--raw-field"]
            data.shown = options[3].removeprefix("body=")
            return {}
        if path == DISPATCH:
            data.sent.append(options)
            return {"workflow_run_id": data.receipt}
        if path.startswith("git/matching-refs/"):
            prefix = "refs/" + path.removeprefix("git/matching-refs/")
            return [{"ref": name} for name in data.refs if name.startswith(prefix)]
        if path.startswith("git/ref/") and data.missing:
            raise subprocess.CalledProcessError(1, "missing tag")
        responses = {
            "issues/7": issue,
            "issues/7/comments?per_page=100": [[], [{"user": BOT, "body": data.shown, "id": 10}]],
            f"pulls?state=all&head=owner:{BRANCH}&per_page=100": [data.history],
            "pulls?state=open&per_page=100": [[], data.opened],
            "pulls/12": pr,
            f"commits/{HEAD}/statuses?per_page=100": [[status], data.older],
            f"commits/{HEAD}/check-runs?per_page=100": [{"check_runs": [test]}],
            "actions/runs/88": {"status": "in_progress" if data.active else "completed"},
            "git/ref/tags/factory-request/issue-7": {"object": {"type": "commit", "sha": ORIGINAL}},
            f"git/commits/{ORIGINAL}": {"message": record},
            f"compare/{ORIGINAL}...{HEAD}": {"status": "ahead", "merge_base_commit": {"sha": ORIGINAL}},
        }
        assert path in responses, path
        if "per_page" in path:
            assert options == ["--paginate", "--slurp"]
        return responses[path]

    def run(command, **kwargs):
        if command[:4] == ["gh", "issue", "edit", "7"]:
            data.edits.append(command[4:])
            for flag, name in zip(command[4::2], command[5::2], strict=True):
                issue["labels"] = [label for label in issue["labels"] if label["name"] != name]
                if flag == "--add-label":
                    issue["labels"].append({"name": name})
                else:
                    assert flag == "--remove-label"
            return SimpleNamespace(returncode=0)
        assert command[:2] == ["gh", "api"]
        return SimpleNamespace(stdout=json.dumps(answer(command[2].removeprefix("repos/owner/project/"), command[3:])))

    def start(order=56):
        payload.write_text(json.dumps(event), encoding="utf-8")
        monkeypatch.setenv("GITHUB_RUN_NUMBER", str(order))
        ready.main()

    for key, value in {"GH_REPO": "owner/project", "GITHUB_SERVER_URL": "https://github.com",
                       "GITHUB_EVENT_PATH": payload, "ISSUE_NUMBER": 7, "GITHUB_OUTPUT": output}.items():
        monkeypatch.setenv(key, str(value))
    monkeypatch.setattr(subprocess, "run", run)
    data.start = start
    data.names = lambda: {label["name"] for label in issue["labels"]}
    return data


@pytest.mark.parametrize("pause", [False, True])
def test_ready_restarts_one_review_and_follows_its_result(work, monkeypatch, pause):
    if pause:
        work.shown = work.shown.replace("⛔ **Stopped**", "⏸️ **Paused**")
        work.status["state"] = "error"
    work.start()
    assert work.sent == [["--method", "POST", "--raw-field", "ref=trunk", "--raw-field", "inputs[pr]=12",
                          "--field", "return_run_details=true"]]
    assert work.names() == {"in-review"} and not work.output.exists()
    requested = work.shown
    assert "Review requested" in requested and LINK in requested and AGENTS in requested
    assert f"{PROJECT}/actions/runs/99" in requested and "Private" not in requested
    work.issue["labels"].append({"name": "ready"})
    work.start(57)
    assert work.shown == requested and len(work.sent) == 1 and work.names() == {"in-review"}
    for key, value in {"SHA": HEAD, "REVIEW": "success", "STARTED": "1000"}.items():
        monkeypatch.setenv(key, value)
    progress.follow_pr("reviewed", "7", "12", PROJECT)
    assert work.shown == requested
    monkeypatch.setenv("STARTED", "9999999999")
    work.status["state"] = "success"
    progress.follow_pr("reviewed", "7", "12", PROJECT)
    assert "**Approved**" in work.shown and AGENTS in work.shown
    work.pr["merged"] = True
    progress.follow_pr("merged", "7", "12", PROJECT)
    assert "**Merged**" in work.shown and LINK in work.shown


@pytest.mark.parametrize("case, instruction", [
    ("changed", "restore the original"), ("closed", "Reopen"), ("rejected", "correction commit"),
    ("tests", "tests passing"), ("conversation", "Resolve it"), ("changes", "Settle"),
    ("draft", "Check the PR"), ("fork", "Check the PR"), ("wrong-base", "Check the PR"),
    ("other-pr", "Check the PR"), ("untrusted", "Check the PR"), ("wrong-link", "Check the PR"),
    ("missing-tag", "Check the PR"), ("read-error", "Check the PR"),
])
def test_no_work_when_resume_is_blocked(work, case, instruction):
    if case == "changed":
        work.issue["body"] = "Private edit"
    elif case == "closed":
        work.issue["state"] = "closed"
    elif case == "rejected":
        work.older = [{**work.status, "state": "failure"}]
    elif case == "tests":
        work.test["conclusion"] = "failure"
    elif case == "conversation":
        work.threads.append({"isResolved": False})
    elif case == "changes":
        work.reviews.append({"state": "CHANGES_REQUESTED", "author": {"__typename": "User"}})
    elif case == "draft":
        work.pr["draft"] = True
    elif case == "fork":
        work.pr["head"]["repo"] = {"id": 123}
    elif case == "wrong-base":
        work.pr["base"]["ref"] = "other"
    elif case == "other-pr":
        work.opened.append({**work.pr, "number": 21})
    elif case == "untrusted":
        work.pr["user"] = {"login": "someone"}
    elif case == "wrong-link":
        work.pr["body"] = "Closes #70"
    elif case == "missing-tag":
        work.missing = True
    else:
        work.fail = f"commits/{HEAD}/statuses?per_page=100"
    if case in ("missing-tag", "read-error"):
        with pytest.raises(SystemExit, match="could not verify"):
            work.start()
    else:
        work.start()
    assert not work.sent and not work.output.exists() and "ready" not in work.names()
    assert instruction in work.shown and LINK in work.shown and AGENTS in work.shown
    assert "private" not in work.shown.lower()


@pytest.mark.parametrize("which", ["sender", "author"])
def test_only_the_owner_can_restart_their_issue(work, which):
    if which == "sender":
        work.event["sender"]["id"] = 22
    else:
        work.issue["user"]["id"] = 22
    with pytest.raises(Problem, match="owner"):
        work.start()
    assert not work.sent and not work.edits and not work.output.exists()


@pytest.mark.parametrize("case", ["building", "reviewing", "merging", "merged", "stale", "consumed"])
def test_active_completed_or_newer_work_is_left_alone(work, case):
    if case == "building":
        work.issue["labels"].append({"name": "in-progress"})
    elif case == "reviewing":
        work.status["state"] = "pending"
        work.active = True
    elif case == "merging":
        work.active = True
    elif case == "merged":
        work.pr.update(state="closed", merged_at="2026-01-01T00:00:00Z")
    elif case == "consumed":
        work.issue["labels"] = []
    before = work.shown
    work.start(54 if case == "stale" else 56)
    assert work.shown == before and not work.sent and not work.output.exists()


def test_unconfirmed_start_is_reported_without_dispatching_twice(work):
    work.receipt = None
    with pytest.raises(SystemExit, match="could not confirm"):
        work.start()
    work.start()
    assert len(work.sent) == 1 and not work.output.exists()
    assert "could not confirm" in work.shown and "Check the approval workflow before" in work.shown
    assert LINK in work.shown and AGENTS in work.shown and "ready" not in work.names()


def test_no_second_dispatch_if_the_receipt_cannot_be_shown(work, monkeypatch):
    write = ready.write_comment

    def refuse_receipt(*args):
        if work.sent:
            raise subprocess.CalledProcessError(1, "gh")
        write(*args)

    monkeypatch.setattr(ready, "write_comment", refuse_receipt)
    with pytest.raises(subprocess.CalledProcessError):
        work.start()
    monkeypatch.setattr(ready, "write_comment", write)
    # GitHub accepted the dispatch, but the new review has not posted its pending status yet.
    work.issue["labels"].append({"name": "ready"})
    work.start(57)
    assert len(work.sent) == 1 and LINK in work.shown and AGENTS in work.shown


def test_a_working_run_still_counts_after_the_label_is_removed(work):
    work.history.clear()
    work.opened.clear()
    work.issue["labels"] = [{"name": "ready"}]
    work.active = True
    before = work.shown = (f"<!-- factory-progress 55 -->\n### Factory progress\n\n"
                           f"⏳ **Working** in [this run]({PROJECT}/actions/runs/88)")
    work.start()
    assert work.shown == before and not work.sent and not work.output.exists()


def test_a_pending_review_without_a_verifiable_run_is_not_restarted(work):
    work.status.update(state="pending", target_url="https://example.org/actions/runs/88")
    work.start()
    assert not work.sent and not work.output.exists() and "ready" not in work.names()


def test_another_pr_for_the_issue_is_not_a_clean_start(work):
    work.history.clear()
    work.shown = "<!-- factory-progress 0 -->\n### Factory progress\n\nWaiting"
    work.opened[0]["head"]["ref"] = "another-branch"
    work.start()
    assert not work.sent and not work.output.exists() and "Check the PR" in work.shown


def test_a_restart_keeps_a_verified_approval_and_never_copies_free_text(work):
    work.shown += "\n- ✅ Approved by the Approver agent\n- private text"
    work.start()
    assert progress.PR_APPROVED in work.shown and "private" not in work.shown


@pytest.mark.parametrize("old", [None, "heads/agent", "tags/factory-request"])
def test_only_a_clean_start_reaches_generation(work, old):
    work.history.clear()
    work.opened.clear()
    work.shown = "<!-- factory-progress 0 -->\n### Factory progress\n\nWaiting"
    work.issue["labels"] = [{"name": "ready"}]
    work.refs = ["refs/tags/factory-request/issue-70", "refs/heads/agent/issue-701"]
    if old:
        work.refs.append(f"refs/{old}/issue-7")
    work.start()
    assert not work.sent
    if old:
        assert not work.output.exists() and "failed jobs" in work.shown
    else:
        assert work.output.read_text(encoding="utf-8") == "generate=true\n" and work.names() == {"in-progress"}


def test_only_a_new_start_can_run_the_agents_or_publish_their_outcome():
    jobs = yaml.safe_load((FACTORY.parent / ".github/workflows/factory.yml").read_text(encoding="utf-8"))["jobs"]
    start = jobs["start"]
    assert start["concurrency"] == jobs["finished"]["concurrency"]
    assert start["outputs"]["generate"] == "${{ steps.start.outputs.generate }}"
    assert start["steps"][-1]["id"] == "start" and "ready.py" in start["steps"][-1]["run"]
    for job in ("working", "build", "stopped", "finished"):
        assert "needs.start.outputs.generate == 'true'" in jobs[job]["if"]
    assert jobs["open-pr"]["needs"] == "build" and "if" not in jobs["open-pr"]
