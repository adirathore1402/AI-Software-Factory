import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

import progress
import release_result
from project import FACTORY

PROJECT = "https://github.com/owner/project"


class Issue:
    """Keeps an Issue's comments instead of calling GitHub."""

    def __init__(self):
        self.refuse = False
        self.updated = "2030-01-01T10:00:01Z"
        self.others = {
            1: ("owner", "<!-- factory-progress 99 -->\nCopied by a person"),
            2: (progress.BOT_LOGIN, "Another bot comment"),
        }
        self.comments = dict(self.others)

    def shown(self):
        """The text of the only added comment. Every other comment must be as it was."""
        assert self.others.items() <= self.comments.items()
        [(login, body)] = [comment for number, comment in self.comments.items() if number not in self.others]
        assert login == progress.BOT_LOGIN
        return body

    def api(self, path, *options):
        if self.refuse:
            raise subprocess.CalledProcessError(1, "gh")
        flag, method, field, body = options
        assert (flag, field) == ("--method", "--raw-field")
        if method == "POST":
            assert path == "issues/7/comments"
            number = max(self.comments) + 1
        else:
            assert method == "PATCH"
            number = int(path.removeprefix("issues/comments/"))
            assert number in self.comments
        self.comments[number] = (progress.BOT_LOGIN, body.removeprefix("body="))
        return {"id": number}

    def api_list(self, path, *, timeout=None):
        assert path == "issues/7/comments?per_page=100"
        return [{"id": number, "user": {"login": login}, "body": body, "updated_at": self.updated}
                for number, (login, body) in self.comments.items()]


@pytest.fixture
def issue(monkeypatch, tmp_path):
    issue = Issue()
    monkeypatch.setattr(progress, "api", issue.api)
    monkeypatch.setattr(progress, "api_list", issue.api_list)
    monkeypatch.setattr(progress, "keep_open", lambda _: None)
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "output"))
    monkeypatch.delenv("REPORT", raising=False)
    for name, value in {"ISSUE_NUMBER": "7", "GH_REPO": "owner/project",
                        "GITHUB_SERVER_URL": "https://github.com"}.items():
        monkeypatch.setenv(name, value)
    return issue


def show(monkeypatch, state, run, pr="12", record=""):
    # GitHub leaves an output empty when nothing was recorded.
    monkeypatch.setenv("PROGRESS", record)
    monkeypatch.setenv("GITHUB_RUN_NUMBER", str(run))
    # IDs are not in order, unlike run numbers.
    monkeypatch.setenv("GITHUB_RUN_ID", str(1000 - run))
    # As in the workflow, only an opened PR has a number.
    monkeypatch.delenv("PR_NUMBER", raising=False)
    if state in ("opened", "stopped"):
        monkeypatch.setenv("PR_NUMBER", pr if state == "opened" else "")
    monkeypatch.setattr(sys, "argv", ["progress.py", state])
    progress.main()


def text(run, now, step, review=None):
    marks = f"<!-- factory-progress {run} -->\n" + (f"<!-- factory-review {review} -->\n" if review else "")
    return f"{marks}### Factory progress\n\n{now}\n\n**Next:** {step}"


WORKING = text(55, f"⏳ **Working** in [this run]({PROJECT}/actions/runs/945)", "Nothing for you to do.")
STOPPED = f"⛔ **Stopped** in [this run]({PROJECT}/actions/runs/945)\n\n"
OPENED = f"✅ **PR opened**: [open PR #12]({PROJECT}/pull/12)\n\n"
FOLLOW = "Follow the PR from here."
CLARIFY = "Clarify the Issue, then add the `ready` label again."
AGAIN = "Add the `ready` label again."
CHECK = "Check the end of the run log."
PLAN, TESTED = "- ✅ Plan made", "- ✅ Tests passed"
APPROVED = "- ✅ Approved by the Reviewer agent"
MISSING = "The results are not available."


@pytest.mark.parametrize("end, expected", [
    ("stopped", text(55, f"{STOPPED}The reason is not known.\n\n{MISSING}", CHECK)),
    ("opened", text(55, f"{OPENED}{MISSING}", FOLLOW)),
])
def test_one_comment_follows_the_issue(issue, monkeypatch, end, expected):
    show(monkeypatch, "waiting", 54)
    assert issue.shown() == text(0, "⏸️ **Waiting to start**", "Add the `ready` label to start the work.")
    show(monkeypatch, "working", 55)
    assert issue.shown() == WORKING
    show(monkeypatch, end, 55)
    assert issue.shown() == expected


@pytest.mark.parametrize("names, lines", [
    ("plan failed tested approved", [PLAN, "- 🔁 Try 1 failed: its tests failed", TESTED, APPROVED]),
    ("plan format tested changes tested approved",
     [PLAN, "- 🔁 Try 1 failed: it broke the file rules",
      "- 🔁 Try 2 failed: the Reviewer agent asked for changes", TESTED, APPROVED]),
])
def test_an_opened_pr_lists_what_the_agents_finished(issue, monkeypatch, names, lines):
    show(monkeypatch, "opened", 55, record=names)
    assert issue.shown() == text(55, OPENED + "\n".join(lines), FOLLOW)


@pytest.mark.parametrize("names, reason, lines, step", [
    ("stop-blocked", "The safety check refused the request or its code.", [], CLARIFY),
    ("stop-no-plan", "The Planner agent gave no usable plan.", [], CLARIFY),
    ("plan stop-no-change", "The Developer agent changed no code.", [PLAN], CLARIFY),
    ("plan failed failed format tested changes stop-retries",
     "All 4 tries were used. On the last one, the Reviewer agent asked for changes.",
     [PLAN, "- 🔁 Try 1 failed: its tests failed", "- 🔁 Try 2 failed: its tests failed",
      "- 🔁 Try 3 failed: it broke the file rules", "- 🔁 Try 4 failed: the Reviewer agent asked for changes"],
     CLARIFY),
    ("plan tested stop-refused", "The Reviewer agent refused the change.", [PLAN, TESTED], CLARIFY),
    ("plan stop-unclear", "An agent gave no clear decision.", [PLAN], AGAIN),
    ("stop-azure", "The Azure service had a problem.", [], AGAIN),
    ("plan tested approved", "The code was approved, but its PR could not be opened.",
     [PLAN, TESTED, APPROVED], CHECK),
    ("plan", "The reason is not known.", [PLAN], CHECK),
])
def test_a_stop_shows_its_reason_and_next_step(issue, monkeypatch, names, reason, lines, step):
    show(monkeypatch, "stopped", 55, record=names)
    assert issue.shown() == text(55, "\n\n".join([STOPPED.strip(), reason, *filter(None, ["\n".join(lines)])]), step)


@pytest.mark.parametrize("record", [
    "plan <b>private</b>", "plan  tested", "plan\n", "tested", "plan approved", "plan changes",
    "stop-azure plan", "plan stop-retries", "plan stop-refused", "plan stop-not-opened",
    "plan tested stop-no-change", "plan failed failed failed failed tested",
])
def test_nothing_from_an_impossible_record_is_shown(issue, monkeypatch, record):
    show(monkeypatch, "stopped", 55, record=record)
    assert issue.shown() == text(55, f"{STOPPED}The reason is not known.\n\n{MISSING}", CHECK)


@pytest.mark.parametrize("record", ["plan", "plan tested stop-refused", "unexpected"])
def test_a_pr_is_shown_without_a_record_that_does_not_fit(issue, monkeypatch, record):
    show(monkeypatch, "opened", 55, record=record)
    assert issue.shown() == text(55, f"{OPENED}{MISSING}", FOLLOW)


@pytest.mark.parametrize("late", ["waiting", "opened", "stopped"])
def test_an_older_run_never_replaces_a_newer_one(issue, monkeypatch, late):
    show(monkeypatch, "working", 55)
    show(monkeypatch, late, 9)
    assert issue.shown() == WORKING


@pytest.mark.parametrize("states", [["waiting", "working"], ["working", "waiting"]])
def test_waiting_never_blocks_or_hides_started_work(issue, monkeypatch, states):
    # The waiting run can get the higher number when both events arrive together.
    for state in states:
        show(monkeypatch, state, {"waiting": 56, "working": 55}[state])
    assert issue.shown() == WORKING
    show(monkeypatch, "opened", 55)
    assert "PR opened" in issue.shown()


def test_a_new_run_replaces_a_stopped_one(issue, monkeypatch):
    show(monkeypatch, "stopped", 54)
    show(monkeypatch, "working", 55)
    assert issue.shown() == WORKING


def test_the_next_update_repairs_a_refused_one(issue, monkeypatch):
    show(monkeypatch, "waiting", 53)
    issue.refuse = True
    with pytest.raises(subprocess.CalledProcessError):
        show(monkeypatch, "stopped", 54)
    assert "Waiting to start" in issue.shown()
    issue.refuse = False
    show(monkeypatch, "working", 55)
    assert issue.shown() == WORKING


@pytest.mark.parametrize("states", [[], ["ready"], ["working", "extra"]])
def test_only_one_known_state_is_accepted(issue, monkeypatch, states):
    monkeypatch.setattr(sys, "argv", ["progress.py", *states])
    with pytest.raises(SystemExit):
        progress.main()
    assert issue.comments == issue.others


@pytest.mark.parametrize("number", ["", "0", "12/files", "x"])
def test_only_a_pr_number_becomes_a_link(issue, monkeypatch, number):
    with pytest.raises(SystemExit):
        show(monkeypatch, "opened", 55, number)
    assert issue.comments == issue.others


LINK = f"[open PR #12]({PROJECT}/pull/12)"
PUSH = "Push a correction to the PR."
AGAIN_FROM = f"Then start the [approval workflow]({PROJECT}/actions/workflows/approve.yml) again with PR number 12."
BY_APPROVER, MERGED = "- ✅ Approved by the Approver agent", "- ✅ Merged"
RESULTS = [PLAN, TESTED, APPROVED]
OTHER = "The merge had another problem."


def bot(state, login=progress.BOT_LOGIN):
    return {"context": "Approval bot", "state": state, "creator": {"login": login}}


def follow(monkeypatch, issue, state, statuses, *, verdict="success", merged=False, reviews=(), resolved=True,
           newer=None, tests="success", started=1000, **env):
    """Show how the review of a commit or its merge attempt ended.

    newer has the statuses of the PR's current commit, if it is another one by now.
    """
    reviewed, head = "a" * 40, "a" * 40 if newer is None else "b" * 40
    repo = {"id": 1, "default_branch": "main"}
    answers = {
        "pulls/12": {"number": 12, "state": "closed" if merged else "open", "draft": False, "merged": merged,
                     "created_at": "2030-01-01T09:58:00Z",
                     "merge_commit_sha": "f" * 40 if merged else None,
                     "base": {"ref": "main", "repo": repo}, "head": {"sha": head, "repo": repo}},
        f"commits/{reviewed}/check-runs?per_page=100": [
            {"id": 1, "name": "test", "app": {"slug": "github-actions"}, "conclusion": tests,
             "status": "completed" if tests else "in_progress"}],
        f"commits/{head}/statuses?per_page=100": newer,
        f"commits/{reviewed}/statuses?per_page=100": statuses,
    }
    monkeypatch.setattr(progress, "api", lambda path, *options: answers.get(path) or issue.api(path, *options))
    monkeypatch.setattr(progress, "api_list", lambda path, key=None, **kwargs: (
        answers[path] if path in answers else issue.api_list(path, **kwargs)))
    monkeypatch.setattr(progress, "comments", lambda number: (
        [{"state": "CHANGES_REQUESTED", "author": {"__typename": kind}} for kind in reviews],
        [{"isResolved": resolved}]))
    values = {"PR_NUMBER": "12", "SHA": reviewed, "STARTED": str(started), "REVIEW": verdict,
              "REPAIR": "", "BLOCKED": "", **env}
    # A variable that the workflow does not pass to this job is missing.
    passed = yaml.safe_load((FACTORY.parent / ".github/workflows/approve.yml").read_text(encoding="utf-8"))
    steps = passed["jobs"][state]["steps"]
    writer = next(step for step in steps if step.get("id") == "progress") if state == "merged" else steps[-1]
    passed = {**passed["env"], **writer["env"]}
    for name, value in values.items():
        monkeypatch.setenv(name, value) if name in passed else monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(sys, "argv", ["progress.py", state])
    progress.main()


def after_opening(now, reason, lines, step, review=1000):
    return text(55, "\n\n".join(filter(None, [f"{now}: {LINK}", reason, "\n".join(lines)])), step, review)


def approved(lines):
    return text(55, f"✅ **Approved**: {LINK}. The merge attempt has started.\n\n" + "\n".join([*lines, BY_APPROVER]),
                "Nothing for you to do while it runs.", 1000)


def test_the_comment_follows_an_approved_pr_until_it_is_merged(issue, monkeypatch):
    show(monkeypatch, "opened", 55, record="plan tested approved")
    follow(monkeypatch, issue, "reviewed", [bot("success"), bot("pending")])
    assert issue.shown() == approved(RESULTS)
    # An update about a review that started earlier can come after the merge.
    for state, verdict, started in [("merged", "success", 1000), ("reviewed", "success", 900), ("reviewed", "", 1000)]:
        follow(monkeypatch, issue, state, [bot("success")], verdict=verdict, merged=True, started=started)
        assert issue.shown() == after_opening(
            "🎉 **Merged**", "", [*RESULTS, BY_APPROVER, MERGED], "Nothing is left to do.")
    # Even if that review rejected an earlier commit.
    follow(monkeypatch, issue, "reviewed", [bot("failure")], verdict="failure", merged=True,
           newer=[bot("success")])
    assert issue.shown() == after_opening(
        "🎉 **Merged**", "", [*RESULTS, BY_APPROVER, MERGED], "Nothing is left to do.")
    # Someone merged a newer commit that the Approver agent did not approve.
    follow(monkeypatch, issue, "merged", [bot("success")], merged=True, newer=[bot("pending")])
    assert issue.shown() == after_opening("🎉 **Merged**", "", [*RESULTS, MERGED], "Nothing is left to do.")


@pytest.mark.parametrize("repair, reason", [
    ("tests", "The Approver agent found the tests too weak."),
    ("behavior", "The Approver agent found that the code does not do what the Issue asks."),
    ("", "The Approver agent asked for changes that a person needs to check."),
])
@pytest.mark.parametrize("statuses", [
    [bot("failure")],
    [bot("failure"), bot("success")],
    [bot("error"), bot("pending")],  # The verdict was given, but the comment on the PR could not be written.
])
def test_requested_changes_show_their_kind(issue, monkeypatch, repair, reason, statuses):
    show(monkeypatch, "opened", 55, record="plan tested approved")
    follow(monkeypatch, issue, "reviewed", [bot("success")])
    # The next commit is reviewed anew, so the earlier approval no longer counts.
    follow(monkeypatch, issue, "reviewed", statuses, verdict="failure", REPAIR=repair, resolved=False)
    assert issue.shown() == after_opening("⛔ **Stopped**", reason, RESULTS, PUSH)


@pytest.mark.parametrize("blocked, reason, fix", [
    ("person", "A person asked for changes.", "Settle them on the PR."),
    ("comment", "A comment on the PR is unresolved.", "Resolve it."),
    ("tests", "The tests failed.", "Fix what failed on the PR."),
    ("waiting", "The tests gave no result within 15 minutes.", "Wait until they finish on the PR."),
    ("other", OTHER, "Check the PR."),
    ("", OTHER, "Check the PR."),
    ("Text from elsewhere", OTHER, "Check the PR."),
])
def test_an_approved_pr_that_is_not_merged_shows_what_blocks_it(issue, monkeypatch, blocked, reason, fix):
    show(monkeypatch, "opened", 55, record="plan tested approved")
    # Everything is fine by now, but the comment says what stopped the attempt.
    follow(monkeypatch, issue, "merged", [bot("success")], BLOCKED=blocked)
    assert issue.shown() == after_opening(
        "⛔ **Stopped**", reason, [*RESULTS, BY_APPROVER], f"{fix} {AGAIN_FROM}")


@pytest.mark.parametrize("facts, reason, fix", [
    ({"reviews": ["User"], "resolved": False}, "A person asked for changes.", "Settle them on the PR."),
    ({"resolved": False}, "A comment on the PR is unresolved.", "Resolve it."),
    ({"tests": "failure"}, "The tests failed.", "Fix what failed on the PR."),
    ({"tests": None}, OTHER, "Check the PR."),
])
def test_a_merge_attempt_that_left_no_reason_shows_what_stops_the_pr(issue, monkeypatch, facts, reason, fix):
    show(monkeypatch, "opened", 55)
    follow(monkeypatch, issue, "merged", [bot("success")], **facts)
    assert issue.shown() == after_opening("⛔ **Stopped**", reason, [MISSING, BY_APPROVER], f"{fix} {AGAIN_FROM}")


@pytest.mark.parametrize("facts, reason, fix", [
    ({"reviews": ["User"], "resolved": False}, "A person asked for changes.", "Settle them on the PR."),
    ({"reviews": ["Bot"], "resolved": False}, "A comment on the PR is unresolved.", "Resolve it."),
    ({"reviews": ["Bot"]}, "The review broke off without a verdict.", "Check the PR."),
    ({"tests": "failure"}, "The review broke off without a verdict.", "Check the PR."),
])
@pytest.mark.parametrize("statuses, lines", [
    ([], []), ([bot("error")], []), ([bot("pending")], []), ([bot("success", login="someone")], []),
    # An earlier review approved the same commit.
    ([bot("error"), bot("success")], [BY_APPROVER]),
])
def test_a_review_without_a_verdict_shows_why(issue, monkeypatch, facts, reason, fix, statuses, lines):
    show(monkeypatch, "opened", 55)
    follow(monkeypatch, issue, "reviewed", statuses, verdict="", **facts)
    assert issue.shown() == after_opening(
        "⛔ **Stopped**", reason, [MISSING, *lines], f"{fix} {AGAIN_FROM}")


def test_a_late_update_leaves_a_newer_review_alone(issue, monkeypatch):
    show(monkeypatch, "opened", 55, record="plan tested approved")
    # The verdict on the newer commit could not be published, so its status is still pending.
    follow(monkeypatch, issue, "reviewed", [bot("pending")], verdict="failure", REPAIR="tests", started=2000)
    rejected = after_opening("⛔ **Stopped**", "The Approver agent found the tests too weak.", RESULTS, PUSH, 2000)
    assert issue.shown() == rejected
    for state in ("reviewed", "merged"):
        follow(monkeypatch, issue, state, [bot("success")], newer=[bot("pending")], started=1000, BLOCKED="other")
        assert issue.shown() == rejected


def test_a_newer_verdict_on_the_pr_is_not_hidden(issue, monkeypatch):
    show(monkeypatch, "opened", 55)
    before = issue.shown()
    for state in ("reviewed", "merged"):
        follow(monkeypatch, issue, state, [bot("success")], newer=[bot("failure"), bot("pending")])
        assert issue.shown() == before


@pytest.mark.parametrize("newer", [None, [], [bot("pending")]])
def test_an_update_is_shown_until_a_newer_review_ends(issue, monkeypatch, newer):
    show(monkeypatch, "opened", 55, record="plan tested approved")
    follow(monkeypatch, issue, "reviewed", [bot("pending")], verdict="", newer=newer, started=900)
    assert issue.shown() == after_opening(
        "⛔ **Stopped**", "The review broke off without a verdict.", RESULTS, f"Check the PR. {AGAIN_FROM}", 900)
    follow(monkeypatch, issue, "reviewed", [bot("success")], newer=newer)
    assert issue.shown() == approved(RESULTS)
    follow(monkeypatch, issue, "merged", [bot("success")], newer=newer, BLOCKED="comment")
    assert issue.shown() == after_opening(
        "⛔ **Stopped**", "A comment on the PR is unresolved.", [*RESULTS, BY_APPROVER], f"Resolve it. {AGAIN_FROM}")


def test_only_known_results_are_kept(issue, monkeypatch):
    show(monkeypatch, "opened", 55, record="plan format failed tested changes tested approved")
    before = [line for line in issue.shown().splitlines() if line.startswith("- ")]
    assert len(before) == 6
    login, body = issue.comments[3]
    issue.comments[3] = login, body.replace(PLAN, f"{PLAN}\n- Text that someone added")
    follow(monkeypatch, issue, "reviewed", [bot("success")])
    assert issue.shown() == approved(before)


@pytest.mark.parametrize("state, pr", [("working", "12"), ("opened", "120")])
def test_an_older_pr_leaves_the_comment_of_a_newer_run_alone(issue, monkeypatch, state, pr):
    show(monkeypatch, state, 55, pr)
    before = issue.shown()
    follow(monkeypatch, issue, "reviewed", [bot("success")])
    assert issue.shown() == before


class Releases:
    """Keeps the Issue's state and the release runs. The clock moves only when the script waits."""

    def __init__(self, issue, monkeypatch, answers):
        self.issue, self.answers, self.reads = issue, answers, 0
        self.state, self.labels, self.changes = "open", {"in-review"}, []
        self.override = {}
        self.unavailable = []
        self.refuse_edit = False
        self.now = datetime.fromisoformat("2030-01-01T10:00:00+00:00").timestamp()
        self.merged = self.now
        monkeypatch.setattr(release_result, "api", self.api)
        monkeypatch.setattr(progress, "api", lambda path, *options: (
            issue.api(path, *options) if options else self.api(path)))
        monkeypatch.setattr(release_result.subprocess, "run", self.run)
        monkeypatch.setattr(release_result, "time", SimpleNamespace(time=lambda: self.now, sleep=self.sleep))

    def sleep(self, seconds):
        # The Issue is open for as long as the releases run.
        assert self.state == "open" and self.labels == {"in-review"}
        self.now += seconds

    def api(self, path, *options, **kwargs):
        assert not options  # Only reads.
        if path in self.unavailable:
            self.unavailable.remove(path)
            raise subprocess.CalledProcessError(1, "gh")
        if path == "pulls/12":
            return {"created_at": "2030-01-01T09:58:00Z", "merged_at": "2030-01-01T10:00:00Z",
                    "merge_commit_sha": "f" * 40, "base": {"ref": "trunk"}}
        if path == "issues/7":
            return {"state": self.state, "labels": [{"name": name} for name in self.labels]}
        assert path.endswith("/attempts/1")
        run = int(path.removeprefix("actions/runs/").removesuffix("/attempts/1"))
        self.reads += 1
        minutes, conclusion = self.answers[run]
        if conclusion == "unavailable":
            if self.now < self.merged + minutes * 60:
                raise subprocess.CalledProcessError(1, "gh")
            conclusion = "success"
        done = self.now >= self.merged + minutes * 60
        ended = datetime.fromtimestamp(self.merged + minutes * 60, UTC)
        workflow = {101: "api.yml", 102: "web.yml"}[run]
        return {"id": run, "status": "completed" if done else "in_progress", "conclusion": conclusion if done else None,
                "updated_at": ended.isoformat(), "run_attempt": 1, "actor": {"login": progress.BOT_LOGIN},
                "event": "workflow_dispatch", "head_sha": "f" * 40, "head_branch": "trunk",
                "path": f".github/workflows/{workflow}", **self.override}

    def run(self, command, check):
        assert check and command[:2] == ["gh", "issue"] and command[3] == "7"
        self.changes.append(command[2])
        if command[2] == "edit":
            if self.refuse_edit:
                raise subprocess.CalledProcessError(1, "gh")
            assert command[4:6] == ["--remove-label", "in-review"] and command[6] == "--add-label"
            self.labels.add(command[7])
            for i, part in enumerate(command):
                if part == "--remove-label":
                    self.labels.discard(command[i + 1])
        else:
            self.state = {"reopen": "open", "close": "closed"}[command[2]]


def release(monkeypatch, releases):
    """Pass the read-only job's output to the writer. A retry of the writer keeps the same input."""
    workflow = yaml.safe_load((FACTORY.parent / ".github/workflows/approve.yml").read_text(encoding="utf-8"))
    jobs = workflow["jobs"]
    assert "concurrency" not in jobs["watch"] and jobs["watch"]["permissions"]["issues"] == "read"
    assert jobs["released"]["concurrency"] == jobs["merged"]["concurrency"]
    monkeypatch.setenv("PR_NUMBER", "12")
    if "REPORT" not in os.environ:
        watch = jobs["watch"]["steps"][-1]
        assert watch["env"]["RELEASES"] == "${{ needs.merged.outputs.releases || needs.merge.outputs.releases }}"
        output = Path(os.environ["GITHUB_OUTPUT"])
        if output.exists():
            releases = json.loads(output.read_text(encoding="utf-8").removeprefix("releases="))
            output.unlink()
        if 0 in releases.values():
            locate = jobs["merged"]["steps"][-1]
            assert locate["env"]["RELEASES"] == "${{ steps.progress.outputs.releases || needs.merge.outputs.releases }}"
            monkeypatch.setenv("RELEASES", json.dumps(releases))
            monkeypatch.setattr(sys, "argv", ["release_result.py", locate["run"].split()[-1]])
            release_result.main()
            if output.exists():
                last = output.read_text(encoding="utf-8").splitlines()[-1]
                releases = json.loads(last.removeprefix("releases="))
                output.unlink()
        monkeypatch.setenv("RELEASES", json.dumps(releases))
        monkeypatch.setattr(sys, "argv", ["release_result.py", watch["run"].split()[-1]])
        release_result.main()
        if not output.exists():
            return
        monkeypatch.setenv("REPORT", output.read_text(encoding="utf-8").removeprefix("report="))
    finish = jobs["released"]["steps"][-1]
    assert finish["env"]["REPORT"] == "${{ needs.watch.outputs.report }}"
    monkeypatch.setenv("PR_NUMBER", "12")
    monkeypatch.setattr(sys, "argv", ["release_result.py", finish["run"].split()[-1]])
    release_result.main()


RUNS = f"{PROJECT}/actions/runs"
RERUN = "Run each release marked ⛔ again. When all of them work, close this Issue."
NOT_ALL = "The PR is merged, but not every release worked."


def merge_with(issue, monkeypatch, releases):
    show(monkeypatch, "opened", 55, record="plan tested approved")
    follow(monkeypatch, issue, "merged", [bot("success")], merged=True, RELEASES=json.dumps(releases))


def test_a_review_that_sees_the_merge_does_not_announce_completion_before_dispatch(issue, monkeypatch):
    show(monkeypatch, "opened", 55, record="plan tested approved")
    follow(monkeypatch, issue, "reviewed", [bot("success")], merged=True)
    assert "Nothing is left to do" not in issue.shown()
    follow(monkeypatch, issue, "merged", [bot("success")], merged=True, RELEASES='{"api.yml":101}')
    assert "Release running" in issue.shown() and f"{RUNS}/101" in issue.shown()


def test_a_verified_merge_without_releases_repairs_a_missing_comment(issue, monkeypatch):
    follow(monkeypatch, issue, "merged", [bot("success")], merged=True, RELEASES="{}")
    assert "**Merged**" in issue.shown() and "Nothing is left to do." in issue.shown()
    assert LINK in issue.shown() and "Release running" not in issue.shown()


def test_the_comment_shows_a_running_release_and_then_its_success(issue, monkeypatch):
    releases = {"api.yml": 101, "web.yml": 102}
    merge_with(issue, monkeypatch, releases)
    running = after_opening("🎉 **Merged**", "The release is running.", [
        *RESULTS, BY_APPROVER, MERGED, f"- ⏳ Release running: [api.yml]({RUNS}/101)",
        f"- ⏳ Release running: [web.yml]({RUNS}/102)"], "Nothing for you to do while it runs.")
    assert issue.shown() == running
    follow(monkeypatch, issue, "reviewed", [bot("success")], merged=True)
    assert issue.shown() == running

    github = Releases(issue, monkeypatch, {101: (1, "success"), 102: (39, "unavailable")})
    release(monkeypatch, releases)
    released = after_opening("🚀 **Released**", "", [
        *RESULTS, BY_APPROVER, MERGED, f"- ✅ Released: [api.yml]({RUNS}/101)",
        f"- ✅ Released: [web.yml]({RUNS}/102)"], "Nothing is left to do.")
    assert issue.shown() == released
    assert github.changes == ["close", "edit"]
    assert (github.state, github.labels) == ("closed", {"done"})
    follow(monkeypatch, issue, "merged", [bot("success")], merged=True)
    assert issue.shown() == released


@pytest.mark.parametrize("run, answer, line", [
    (102, (1, "failure"), f"- ⛔ Release failed: [web.yml]({RUNS}/102)"),
    (102, (1, "cancelled"), f"- ⛔ Release failed: [web.yml]({RUNS}/102)"),
    (102, (41, "success"), f"- ⛔ Release without a result 40 minutes after the merge: [web.yml]({RUNS}/102)"),
    (None, None, f"- ⛔ Release could not be started: [web.yml]({PROJECT}/actions/workflows/web.yml)"),
])
def test_one_release_that_does_not_work_blocks_the_issue(issue, monkeypatch, run, answer, line):
    releases = {"api.yml": 101, "web.yml": run}
    merge_with(issue, monkeypatch, releases)
    github = Releases(issue, monkeypatch, {101: (2, "success"), 102: answer})
    release(monkeypatch, releases)
    assert issue.shown() == after_opening("⛔ **Stopped**", NOT_ALL, [
        *RESULTS, BY_APPROVER, MERGED, f"- ✅ Released: [api.yml]({RUNS}/101)", line], RERUN)
    assert (github.state, github.labels) == ("open", {"blocked"})
    assert github.now <= github.merged + 40 * 60


@pytest.mark.parametrize("minutes, label", [(39.9, "done"), (40.1, "blocked")])
def test_a_late_read_counts_when_the_release_ended(issue, monkeypatch, minutes, label):
    merge_with(issue, monkeypatch, {"api.yml": 101})
    github = Releases(issue, monkeypatch, {101: (minutes, "success")})
    github.now += 45 * 60
    release(monkeypatch, {"api.yml": 101})
    assert github.labels == {label}


def test_a_temporary_read_error_at_the_deadline_does_not_hide_a_timely_release(issue, monkeypatch):
    merge_with(issue, monkeypatch, {"api.yml": 101})
    github = Releases(issue, monkeypatch, {101: (40, "success")})
    github.now += 40 * 60
    github.unavailable = ["actions/runs/101/attempts/1"]
    release(monkeypatch, {"api.yml": 101})
    assert github.labels == {"done"} and "**Released**" in issue.shown()


def test_many_unreadable_runs_leave_time_to_report_every_timeout(issue, monkeypatch):
    releases = {f"service-{i}.yml": 101 + i for i in range(13)}
    merge_with(issue, monkeypatch, releases)
    github = Releases(issue, monkeypatch, {})
    github.now += 39 * 60 + 50

    def slow(path, **kwargs):
        if path.startswith("actions/runs/"):
            github.now += kwargs["timeout"]
            raise subprocess.TimeoutExpired("gh", kwargs["timeout"])
        return github.api(path)

    monkeypatch.setattr(release_result, "api", slow)
    release(monkeypatch, releases)
    assert github.now < github.merged + 50 * 60
    for name, run in releases.items():
        assert f"without a result 40 minutes after the merge: [{name}]({RUNS}/{run})" in issue.shown()
    assert RERUN in issue.shown() and (github.state, github.labels) == ("open", {"blocked"})


@pytest.mark.parametrize("other", [
    {"head_sha": "e" * 40}, {"head_branch": "main"}, {"path": ".github/workflows/other.yml"},
    {"event": "push"}, {"actor": {"login": "someone"}}, {"run_attempt": 2}, {"id": 102},
])
def test_a_different_success_does_not_release_the_change(issue, monkeypatch, other):
    merge_with(issue, monkeypatch, {"api.yml": 101})
    github = Releases(issue, monkeypatch, {101: (1, "success")})
    github.override = other
    release(monkeypatch, {"api.yml": 101})
    assert "could not verify" in issue.shown() and f"{RUNS}/101" in issue.shown()
    assert (github.state, github.labels) == ("open", {"blocked"})


def test_a_verified_release_can_restore_a_missing_progress_comment(issue, monkeypatch):
    follow(monkeypatch, issue, "merged", [bot("success")], merged=True, RELEASES='{"api.yml":101}')
    assert "Release running" in issue.shown()
    issue.comments = dict(issue.others)
    github = Releases(issue, monkeypatch, {101: (1, "success")})
    release(monkeypatch, {"api.yml": 101})
    assert "**Released**" in issue.shown() and LINK in issue.shown()
    assert (github.state, github.labels) == ("closed", {"done"})
    before = issue.shown()
    show(monkeypatch, "opened", 55, record="plan tested approved")
    assert issue.shown() == before


@pytest.mark.parametrize("outcome, label", [("success", "done"), ("failure", "blocked")])
def test_a_missed_opened_update_cannot_hide_the_release(issue, monkeypatch, outcome, label):
    show(monkeypatch, "working", 55)
    issue.updated, issue.refuse = "2030-01-01T09:56:00Z", True
    with pytest.raises(subprocess.CalledProcessError):
        show(monkeypatch, "opened", 55)
    issue.refuse = False
    follow(monkeypatch, issue, "merged", [bot("success")], merged=True, RELEASES='{"api.yml":101}')
    assert "Release running" in issue.shown() and LINK in issue.shown()
    github = Releases(issue, monkeypatch, {101: (1, outcome)})
    github.unavailable = ["pulls/12", "issues/7"]
    release(monkeypatch, {"api.yml": 101})
    assert f"{RUNS}/101" in issue.shown() and github.labels == {label}


def test_stale_done_is_not_evidence_of_a_finished_release(issue, monkeypatch):
    merge_with(issue, monkeypatch, {"api.yml": 101})
    github = Releases(issue, monkeypatch, {101: (0, "failure")})
    github.labels = {"done"}
    release(monkeypatch, {"api.yml": 101})
    assert "Release failed" in issue.shown()
    assert (github.state, github.labels) == ("open", {"blocked"})


def test_a_failed_release_reopens_an_automatically_closed_issue_even_with_a_stale_block(issue, monkeypatch):
    merge_with(issue, monkeypatch, {"api.yml": 101})
    github = Releases(issue, monkeypatch, {101: (0, "failure")})
    github.state, github.labels = "closed", {"blocked"}
    release(monkeypatch, {"api.yml": 101})
    assert RERUN in issue.shown() and (github.state, github.labels) == ("open", {"blocked"})


@pytest.mark.parametrize("state, labels", [("closed", set()), ("open", {"in-review"})])
def test_running_the_job_again_leaves_a_finished_issue_alone(issue, monkeypatch, state, labels):
    merge_with(issue, monkeypatch, {"api.yml": 101})
    github = Releases(issue, monkeypatch, {101: (1, "failure")})
    release(monkeypatch, {"api.yml": 101})
    before, github.state, github.answers = issue.shown(), state, {101: (1, "success")}
    github.labels = labels.copy()  # The owner has taken over.
    changes, reads = list(github.changes), github.reads
    release(monkeypatch, {"api.yml": 101})
    assert (issue.shown(), github.state, github.labels, github.changes) == (before, state, labels, changes)
    assert github.reads == reads
    monkeypatch.delenv("REPORT")
    Path(os.environ["GITHUB_OUTPUT"]).unlink()
    release(monkeypatch, {"api.yml": 101})
    assert not Path(os.environ["GITHUB_OUTPUT"]).exists() and github.reads == reads


def test_running_the_job_again_repairs_labels_that_were_refused(issue, monkeypatch):
    merge_with(issue, monkeypatch, {"api.yml": 101})
    github = Releases(issue, monkeypatch, {101: (1, "success")})
    finish = release_result.finish_issue

    def refuse(*_):
        raise subprocess.CalledProcessError(1, "gh")

    monkeypatch.setattr(release_result, "finish_issue", refuse)
    with pytest.raises(subprocess.CalledProcessError):
        release(monkeypatch, {"api.yml": 101})
    assert "**Released**" in issue.shown() and github.labels == {"in-review"}
    reads = github.reads
    monkeypatch.setattr(release_result, "finish_issue", finish)
    release(monkeypatch, {"api.yml": 101})
    assert github.reads == reads
    assert (github.state, github.labels) == ("closed", {"done"})


@pytest.mark.parametrize("outcome, initial, target, action", [
    ("success", "open", "done", "close"), ("failure", "closed", "blocked", "reopen"),
])
def test_retry_finishes_an_interrupted_edit_without_relying_on_in_review(
        issue, monkeypatch, outcome, initial, target, action):
    merge_with(issue, monkeypatch, {"api.yml": 101})
    github = Releases(issue, monkeypatch, {101: (0, outcome)})
    github.state, github.labels = initial, {"blocked" if target == "done" else "done"}
    github.refuse_edit = True
    with pytest.raises(subprocess.CalledProcessError):
        release(monkeypatch, {"api.yml": 101})
    assert github.changes == [action, "edit"] and target not in github.labels
    github.refuse_edit = False
    reads = github.reads
    release(monkeypatch, {"api.yml": 101})
    assert github.reads == reads and github.changes == [action, "edit", "edit"]
    assert (github.state, github.labels) == ("closed" if target == "done" else "open", {target})
    assert ("**Released**" if target == "done" else RERUN) in issue.shown()


def test_newer_work_during_the_release_keeps_its_issue(issue, monkeypatch):
    merge_with(issue, monkeypatch, {"api.yml": 101})
    github = Releases(issue, monkeypatch, {101: (1, "success")})

    def newer_run(seconds):
        github.now += 60
        show(monkeypatch, "working", 56)

    monkeypatch.setattr(release_result.time, "sleep", newer_run)
    release(monkeypatch, {"api.yml": 101})
    assert "**Working**" in issue.shown()
    assert not github.changes and github.labels == {"in-review"}


def test_the_comment_does_not_call_a_release_running_that_never_started(issue, monkeypatch):
    merge_with(issue, monkeypatch, {"api.yml": None})
    assert "No release could be started." in issue.shown() and "is running" not in issue.shown()


@pytest.mark.parametrize("found", [0, 101])
def test_a_lost_receipt_is_checked_without_another_dispatch(issue, monkeypatch, found):
    monkeypatch.setattr(progress, "started_run", lambda *_: found)
    merge_with(issue, monkeypatch, {"api.yml": 0})
    if found:
        assert "Release running" in issue.shown() and f"{RUNS}/101" in issue.shown()
    else:
        assert "Checking whether the release started" in issue.shown()
    github = Releases(issue, monkeypatch, {101: (1, "success")})
    monkeypatch.setattr(release_result, "started_run", lambda *_: found)
    release(monkeypatch, {"api.yml": 0})
    if found:
        assert github.labels == {"done"} and f"{RUNS}/101" in issue.shown()
    else:
        assert github.now == github.merged + 40 * 60 and github.labels == {"blocked"}
        assert "Check for an existing run" in issue.shown() and "No confirmation" in issue.shown()


def test_a_late_receipt_is_not_ignored_until_the_deadline(issue, monkeypatch):
    monkeypatch.setattr(progress, "started_run", lambda *_: 0)
    merge_with(issue, monkeypatch, {"api.yml": 0})
    github = Releases(issue, monkeypatch, {101: (2, "success")})
    monkeypatch.setattr(release_result, "started_run", lambda *_: 101 if github.now >= github.merged + 60 else 0)

    def waiting(seconds):
        if github.now >= github.merged + 60:
            assert f"Release running: [api.yml]({RUNS}/101)" in issue.shown()
            assert "Checking whether" not in issue.shown()
        github.sleep(seconds)

    monkeypatch.setattr(release_result.time, "sleep", waiting)
    release(monkeypatch, {"api.yml": 0})
    assert github.now == github.merged + 120
    assert "**Released**" in issue.shown() and f"{RUNS}/101" in issue.shown()
    assert (github.state, github.labels) == ("closed", {"done"})


def test_a_late_link_yields_to_new_work_on_the_issue(issue, monkeypatch):
    monkeypatch.setattr(progress, "started_run", lambda *_: 0)
    merge_with(issue, monkeypatch, {"api.yml": 0})
    github = Releases(issue, monkeypatch, {})
    before = issue.shown()

    def ready(*_):
        github.labels = {"ready"}
        return 101

    monkeypatch.setattr(release_result, "started_run", ready)
    release(monkeypatch, {"api.yml": 0})
    assert before == issue.shown() and not github.changes and not github.reads


@pytest.mark.parametrize("conclusion, state, label", [("success", "closed", "done"), ("failure", "open", "blocked")])
def test_a_refused_comment_does_not_keep_the_issue_unfinished(issue, monkeypatch, conclusion, state, label):
    merge_with(issue, monkeypatch, {"api.yml": 101})
    github = Releases(issue, monkeypatch, {101: (1, conclusion)})
    issue.refuse = True
    with pytest.raises(subprocess.CalledProcessError):
        release(monkeypatch, {"api.yml": 101})
    assert (github.state, github.labels) == (state, {label})
    issue.refuse, github.state = False, "closed"
    reads, changes = github.reads, list(github.changes)
    github.answers = {101: (1, "success")}
    release(monkeypatch, {"api.yml": 101})
    assert (github.state, github.changes, github.reads) == ("closed", changes, reads)
    assert ("**Released**" if label == "done" else "Release failed") in issue.shown()


def test_a_pr_without_a_progress_comment_gets_none(issue, monkeypatch):
    follow(monkeypatch, issue, "merged", [bot("success")], merged=True)
    assert issue.comments == issue.others
