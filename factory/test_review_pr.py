import json
from contextlib import contextmanager

import pytest
from azure.core.exceptions import AzureError

import review_pr
from orchestrator import Stopped

DIFF = "+def add(a, b):\n+    return a + b\n"


def answer(reply):
    return lambda agent, message: reply


def never_asked(agent, message):
    pytest.fail("the agent should not be asked")


def test_approval_after_reading_everything():
    asked = []

    def ask(agent, message):
        asked.append((agent, message))
        return "DECISION: APPROVE\nSUMMARY: Adds add.\nPROBLEMS: none"

    assert review_pr.review(ask, "Add add", "Adds two numbers", DIFF) == (
        True, "SUMMARY: Adds add.\nPROBLEMS: none",
    )
    [(agent, message)] = asked
    assert agent == "Approver"
    assert all(text in message for text in ("Add add", "Adds two numbers", DIFF))


def test_changes_are_not_an_approval():
    ask = answer("DECISION: CHANGES\nSUMMARY: No.\nPROBLEMS: 1. Fix it")
    approved, explanation = review_pr.review(ask, "Add add", "", DIFF)
    assert not approved
    assert "Fix it" in explanation


def test_unclear_answer_is_not_an_approval():
    with pytest.raises(Stopped):
        review_pr.review(answer("Looks good. DECISION: APPROVE"), "Add add", "", DIFF)


@pytest.mark.parametrize("title, description, diff", [
    ("Add add", "", ""),
    ("Add add", "", "+" * (review_pr.MAX_DIFF + 1)),
    ("Add add", "", DIFF + "Binary files a/x.png and b/x.png differ\n"),
    ("Add add", "Ask someone@" + "company.com", DIFF),
    ("Add add", "", DIFF + "+OWNER = 'someone@" + "company.com'\n"),
])
def test_what_the_agent_cannot_check_is_refused(title, description, diff):
    approved, explanation = review_pr.review(never_asked, title, description, diff)
    assert not approved
    assert explanation


def test_only_known_role_ids_are_allowed():
    role = next(iter(review_pr.PUBLIC_IDS))
    unknown = "-".join(["12345678", "1234", "1234", "1234", "123456789012"])
    ask = answer("DECISION: APPROVE")
    assert review_pr.review(ask, "Add role", "", f"+var userRoleId = '{role}'\n")[0]
    assert not review_pr.review(ask, "Add role", "", f"+var userRoleId = '{unknown}'\n")[0]


@pytest.fixture
def run_main(monkeypatch, tmp_path):
    """Run the script with a pretend GitHub and agent. Returns the comment and the check result."""
    comment, output = tmp_path / "comment.md", tmp_path / "output"

    def output_of(*command):
        return json.dumps({"title": "Add add", "body": ""}) if command[0] == "gh" else DIFF

    def run(ask):
        @contextmanager
        def connect():
            yield ask

        monkeypatch.setattr(review_pr, "connect", connect)
        review_pr.main()
        return comment.read_text(encoding="utf-8"), output.read_text(encoding="utf-8")

    monkeypatch.setattr(review_pr, "output_of", output_of)
    for name, value in {"SHA": "abcdef1234", "PR_NUMBER": "7", "COMMENT_FILE": comment, "GITHUB_OUTPUT": output}.items():
        monkeypatch.setenv(name, str(value))
    return run


@pytest.mark.parametrize("reply, heading, result", [
    ("DECISION: APPROVE\nPROBLEMS: none", "approved", "state=success\n"),
    ("DECISION: CHANGES\nPROBLEMS: 1. Fix it", "changes needed", "state=failure\n"),
    ("Looks good", "changes needed", "state=failure\n"),
])
def test_comment_and_check_follow_the_decision(run_main, reply, heading, result):
    comment, output = run_main(answer(reply))
    assert f"Approval bot: {heading}" in comment
    assert output == result


def test_azure_errors_stop_the_review_without_showing_ids(run_main):
    account = "-".join(["12345678", "1234", "1234", "1234", "123456789012"])

    def ask(agent, message):
        raise AzureError(f"No access for {account}")

    with pytest.raises(SystemExit) as stopped:
        run_main(ask)
    assert "AZURE ERROR" in str(stopped.value)
    assert account not in str(stopped.value)


def test_comment_hides_account_ids():
    account = "-".join(["12345678", "1234", "1234", "1234", "123456789012"])
    comment = review_pr.as_comment(False, f"Remove {account}", "abcdef1234")
    assert account not in comment
    assert "changes needed" in comment
    assert "abcdef1" in comment
