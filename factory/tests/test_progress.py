import subprocess
import sys

import pytest

import progress

PROJECT = "https://github.com/owner/project"


class Issue:
    """Keeps an Issue's comments instead of calling GitHub."""

    def __init__(self):
        self.refuse = False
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

    def api_list(self, path):
        assert path == "issues/7/comments?per_page=100"
        return [{"id": number, "user": {"login": login}, "body": body}
                for number, (login, body) in self.comments.items()]


@pytest.fixture
def issue(monkeypatch):
    issue = Issue()
    monkeypatch.setattr(progress, "api", issue.api)
    monkeypatch.setattr(progress, "api_list", issue.api_list)
    for name, value in {"ISSUE_NUMBER": "7", "GH_REPO": "owner/project",
                        "GITHUB_SERVER_URL": "https://github.com"}.items():
        monkeypatch.setenv(name, value)
    return issue


def show(monkeypatch, state, run, pr="12"):
    monkeypatch.setenv("GITHUB_RUN_NUMBER", str(run))
    # IDs are not in order, unlike run numbers.
    monkeypatch.setenv("GITHUB_RUN_ID", str(1000 - run))
    # As in the workflow, only an opened PR has a number.
    monkeypatch.delenv("PR_NUMBER", raising=False)
    if state in ("opened", "stopped"):
        monkeypatch.setenv("PR_NUMBER", pr if state == "opened" else "")
    monkeypatch.setattr(sys, "argv", ["progress.py", state])
    progress.main()


def text(run, now, step):
    return f"<!-- factory-progress {run} -->\n### Factory progress\n\n{now}\n\n**Next:** {step}"


WORKING = text(55, f"⏳ **Working** in [this run]({PROJECT}/actions/runs/945)", "Nothing for you to do.")


@pytest.mark.parametrize("end, expected", [
    ("stopped", text(55, f"⛔ **Stopped** in [this run]({PROJECT}/actions/runs/945)",
                     "Check the end of the run log for the reason.")),
    ("opened", text(55, f"✅ **PR opened**: [open PR #12]({PROJECT}/pull/12)", "Follow the PR from here.")),
])
def test_one_comment_follows_the_issue(issue, monkeypatch, end, expected):
    show(monkeypatch, "waiting", 54)
    assert issue.shown() == text(0, "⏸️ **Waiting to start**", "Add the `ready` label to start the work.")
    show(monkeypatch, "working", 55)
    assert issue.shown() == WORKING
    show(monkeypatch, end, 55)
    assert issue.shown() == expected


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
