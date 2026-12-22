from pathlib import Path

import pytest

import merge_pr


def pull(**changes):
    return {"state": "open", "draft": False, "base": {"ref": "main"}, "head": {"sha": "new"}, **changes}


def review(state="APPROVED", user=merge_pr.OWNER_ID, commit="new"):
    return {"user": {"id": user}, "state": state, "commit_id": commit}


def status(state="success", login=merge_pr.BOT_LOGIN):
    return {"context": "Approval bot", "state": state, "creator": {"login": login}}


def check(status="completed", conclusion="success", number=1):
    return {"id": number, "name": "test", "app": {"slug": "github-actions"},
            "status": status, "conclusion": conclusion}


@pytest.mark.parametrize("expected, changes", [
    ("merge", {}),
    ("merge", {"reviews": [review(), review("COMMENTED")]}),
    ("merge", {"statuses": [status("success"), status("failure")]}),
    ("stop", {"pr": pull(state="closed")}),
    ("stop", {"pr": pull(draft=True)}),
    ("stop", {"pr": pull(base={"ref": "other"})}),
    ("stop", {"reviews": []}),
    ("stop", {"reviews": [review(user=1)]}),
    ("stop", {"reviews": [review(commit="old")]}),
    ("stop", {"reviews": [review(), review("CHANGES_REQUESTED")]}),
    ("stop", {"reviews": [review("DISMISSED")]}),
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
def test_merges_only_when_everyone_approved(expected, changes):
    facts = {"pr": pull(), "reviews": [review()], "statuses": [status()], "checks": [check()], **changes}
    action, reason = merge_pr.decide(**facts)
    assert action == expected, reason


def test_release_starts_for_the_same_files_as_the_release_workflow():
    workflow = Path(__file__).parents[1] / ".github" / "workflows" / "release.yml"
    listed = [line.strip()[3:-1] for line in workflow.read_text(encoding="utf-8").splitlines()
              if line.strip().startswith("- '")]
    assert listed == [path + "**" if path.endswith("/") else path for path in merge_pr.RELEASED]
    assert merge_pr.needs_release(["product/app.py"])
    assert not merge_pr.needs_release(["README.md"])


def test_workflow_changes_are_noticed():
    assert merge_pr.changes_workflows(["README.md", ".github/workflows/build.yml"])
    assert not merge_pr.changes_workflows([".github/CODEOWNERS"])
