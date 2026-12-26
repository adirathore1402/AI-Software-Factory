import subprocess
import sys

import pytest

import progress

RUN = "https://github.com/owner/project/actions/runs/55"


class Issue:
    """Keeps an Issue's labels and comments instead of calling GitHub."""

    def __init__(self):
        self.labels, self.refuse, self.next = set(), "", 100
        self.comments = {
            1: ("owner", f"{progress.MARK} quoted by a person"),
            2: (progress.BOT_LOGIN, "Another bot comment"),
        }

    def shown(self):
        return [body for login, body in self.comments.values()
                if login == progress.BOT_LOGIN and body.startswith(progress.MARK)]

    def api(self, path, *options):
        if not options:
            assert path == "issues/7"
            return {"title": "Private title", "labels": [{"name": name} for name in self.labels]}
        method, body = options[1], options[3].removeprefix("body=")
        if method == self.refuse:
            raise subprocess.CalledProcessError(1, "gh")
        if method == "POST":
            assert path == "issues/7/comments"
            self.next += 1
            self.comments[self.next] = (progress.BOT_LOGIN, body)
        else:
            assert method == "PATCH"
            self.comments[int(path.removeprefix("issues/comments/"))] = (progress.BOT_LOGIN, body)

    def api_list(self, path):
        assert path == "issues/7/comments?per_page=100"
        return [{"id": number, "user": {"login": login}, "body": body}
                for number, (login, body) in self.comments.items()]

    def run(self, command, check):
        assert check and command[:4] == ["gh", "api", "--method", "DELETE"]
        del self.comments[int(command[4].removeprefix("repos/owner/project/issues/comments/"))]


@pytest.fixture
def issue(monkeypatch):
    issue = Issue()
    monkeypatch.setattr(progress, "api", issue.api)
    monkeypatch.setattr(progress, "api_list", issue.api_list)
    monkeypatch.setattr(progress.subprocess, "run", issue.run)
    for name, value in {"ISSUE_NUMBER": "7", "GH_REPO": "owner/project", "GITHUB_RUN_ID": "55",
                        "GITHUB_SERVER_URL": "https://github.com", "PR_NUMBER": "12"}.items():
        monkeypatch.setenv(name, value)
    return issue


def show(monkeypatch, state):
    monkeypatch.setattr(sys, "argv", ["progress.py", state])
    progress.main()


@pytest.mark.parametrize("end, now, link, step", [
    ("stopped", "Stopped", RUN, "Check the end of the run log"),
    ("opened", "PR opened", "https://github.com/owner/project/pull/12", "Follow the PR"),
])
def test_one_comment_follows_the_issue(issue, monkeypatch, end, now, link, step):
    others = dict(issue.comments)

    show(monkeypatch, "waiting")
    assert "Waiting to start" in issue.shown()[0] and "Add the `ready` label" in issue.shown()[0]
    show(monkeypatch, "working")
    assert "Working" in issue.shown()[0] and RUN in issue.shown()[0] and "Nothing" in issue.shown()[0]
    assert len(issue.shown()) == 1
    show(monkeypatch, end)

    [body] = issue.shown()
    assert now in body and link in body and step in body and "Working" not in body
    assert "Private" not in body
    assert others.items() <= issue.comments.items()


def test_a_stop_is_a_new_comment_so_github_notifies(issue, monkeypatch):
    show(monkeypatch, "working")
    before = set(issue.comments)
    show(monkeypatch, "opened")
    assert set(issue.comments) == before
    show(monkeypatch, "stopped")
    assert max(issue.comments) not in before


@pytest.mark.parametrize("label", ["ready", "in-progress"])
def test_waiting_never_replaces_started_work(issue, monkeypatch, label):
    issue.labels = {label}
    show(monkeypatch, "waiting")
    assert not issue.shown()

    issue.labels = set()
    show(monkeypatch, "working")
    show(monkeypatch, "waiting")
    assert "Working" in issue.shown()[0]


def test_the_next_update_repairs_a_failed_one(issue, monkeypatch):
    show(monkeypatch, "working")
    issue.refuse = "POST"
    with pytest.raises(subprocess.CalledProcessError):
        show(monkeypatch, "stopped")
    assert "Working" in issue.shown()[0]

    issue.refuse = ""
    issue.comments[50] = (progress.BOT_LOGIN, f"{progress.MARK} left over")
    show(monkeypatch, "working")
    assert len(issue.shown()) == 1


@pytest.mark.parametrize("number", ["", "0", "12/files", "x"])
def test_only_a_pr_number_becomes_a_link(issue, monkeypatch, number):
    monkeypatch.setenv("PR_NUMBER", number)
    with pytest.raises(SystemExit):
        show(monkeypatch, "opened")
    assert not issue.shown()
