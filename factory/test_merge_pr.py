import json
from types import SimpleNamespace

import pytest

import merge_pr


def pull(**changes):
    same_repo = {"repo": {"id": 1}}
    return {"state": "open", "draft": False, "base": {"ref": "main", **same_repo},
            "head": {"sha": "new", **same_repo}, **changes}


def review(state):
    return {"state": state}


def thread(resolved):
    return {"isResolved": resolved}


def status(state="success", login=merge_pr.BOT_LOGIN):
    return {"context": "Approval bot", "state": state, "creator": {"login": login}}


def check(status="completed", conclusion="success", number=1):
    return {"id": number, "name": "test", "app": {"slug": "github-actions"},
            "status": status, "conclusion": conclusion}


@pytest.mark.parametrize("expected, changes", [
    ("merge", {}),
    ("merge", {"reviews": [review("APPROVED")], "threads": [thread(True)]}),
    ("merge", {"statuses": [status("success"), status("failure")]}),
    ("stop", {"pr": pull(state="closed")}),
    ("stop", {"pr": pull(draft=True)}),
    ("stop", {"pr": pull(base={"ref": "other", "repo": {"id": 1}})}),
    ("stop", {"pr": pull(head={"sha": "new", "repo": {"id": 2}})}),
    ("stop", {"pr": pull(head={"sha": "new", "repo": None})}),
    ("stop", {"reviews": [review("APPROVED"), review("CHANGES_REQUESTED")]}),
    ("stop", {"threads": [thread(True), thread(False)]}),
    ("stop", {"statuses": [status("failure"), status("success")]}),
    ("stop", {"statuses": [status("error")]}),
    ("stop", {"statuses": [status(login="someone")]}),
    ("merge", {"checks": [check(number=2), check(conclusion="failure")]}),
    ("stop", {"checks": [check(), check(conclusion="failure", number=2)]}),
    ("wait", {"statuses": []}),
    ("wait", {"statuses": [status("pending"), status("success")]}),
    ("wait", {"checks": []}),
    ("wait", {"checks": [check(), check("in_progress", None, number=2)]}),
])
def test_merges_only_when_nothing_is_unresolved(expected, changes):
    facts = {"pr": pull(), "reviews": [], "threads": [], "statuses": [status()], "checks": [check()], **changes}
    action, reason = merge_pr.decide(**facts)
    assert action == expected, reason


@pytest.fixture
def github(monkeypatch):
    """A pretend GitHub that remembers merges. Tests change its answers."""
    fake = SimpleNamespace(threads=[],     more_threads=False, statuses=[[status()], [status()]],
                               merges=[], paths=[])

    def run(command, **options):
        path = command[2]
        fake.paths.append(path)
        if path == "graphql":
            answer = {"data": {"repository": {"pullRequest": {
                "latestOpinionatedReviews": {"nodes": [], "pageInfo": {"hasNextPage": False}},
                "reviewThreads": {"nodes": fake.threads, "pageInfo": {"hasNextPage": fake.more_threads}},
            }}}}
        elif path.endswith("/merge"):
            fake.merges.append(command)
            answer = {}
        elif "/statuses" in path:
            answer = [fake.statuses.pop(0)]
        elif "/check-runs" in path:
            answer = [{"check_runs": [check()]}]
        else:
            answer = pull(title="Title", body=None)
        return SimpleNamespace(stdout=json.dumps(answer))

    monkeypatch.setattr(merge_pr.subprocess, "run", run)
    monkeypatch.setattr(merge_pr.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(merge_pr.sys, "argv", ["merge_pr.py"])
    monkeypatch.setenv("GH_REPO", "owner/repo")
    monkeypatch.setenv("PR_NUMBER", "7")
    return fake


def test_waits_then_squash_merges_the_checked_commit(github):
    github.statuses = [[], [status()]]
    merge_pr.main()
    [command] = github.merges
    assert "merge_method=squash" in command
    assert "sha=new" in command


def test_reads_comments_right_before_merging(github):
    merge_pr.main()
    assert github.paths[-2:] == ["graphql", "repos/owner/repo/pulls/7/merge"]


@pytest.mark.parametrize("statuses, merges", [([status()], 1), ([], 0)])
def test_after_the_time_limit_merges_only_if_ready(github, monkeypatch, statuses, merges):
    github.statuses = [statuses]
    monkeypatch.setattr(merge_pr, "WAIT_MINUTES", -1)
    if merges:
        merge_pr.main()
    else:
        with pytest.raises(SystemExit, match="Waiting for the Approval bot"):
            merge_pr.main()
    assert len(github.merges) == merges


def test_check_only_reports(github, monkeypatch, capsys):
    monkeypatch.setattr(merge_pr.sys, "argv", ["merge_pr.py", "--check"])
    merge_pr.main()
    assert capsys.readouterr().out.startswith("merge:")
    assert not github.merges


@pytest.mark.parametrize("changes", [{"threads": [thread(False)]}, {"more_threads": True}])
def test_does_not_merge_with_unresolved_or_unread_comments(github, changes):
    vars(github).update(changes)
    with pytest.raises(SystemExit):
        merge_pr.main()
    assert not github.merges
