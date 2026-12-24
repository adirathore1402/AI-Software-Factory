import json
import os
import subprocess
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from azure.core.exceptions import AzureError

import github_api
import product_request
import review_pr
from checks import Problem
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

    assert review_pr.review(ask, "Add add", "Adds two numbers", DIFF, "") == (
        True, "SUMMARY: Adds add.\nPROBLEMS: none",
    )
    [(agent, message)] = asked
    assert agent == "Approver"
    assert all(text in message for text in ("Add add", "Adds two numbers", DIFF))


def test_changes_are_not_an_approval():
    ask = answer("DECISION: CHANGES\nSUMMARY: No.\nPROBLEMS: 1. Fix it")
    approved, explanation = review_pr.review(ask, "Add add", "", DIFF, "")
    assert not approved
    assert "Fix it" in explanation


def test_unclear_answer_is_not_an_approval():
    with pytest.raises(Stopped):
        review_pr.review(answer("Looks good. DECISION: APPROVE"), "Add add", "", DIFF, "")


@pytest.mark.parametrize("title, description, diff, commits", [
    ("Add add", "", "", ""),
    ("Add add", "", DIFF + "Binary files a/x.png and b/x.png differ\n", ""),
    ("Add add", "Ask someone@" + "company.com", DIFF, ""),
    ("Add add", "", DIFF, "OWNER = 'someone@" + "company.com'\n"),
])
def test_what_the_agent_cannot_check_is_refused(title, description, diff, commits):
    approved, explanation = review_pr.review(never_asked, title, description, diff, commits)
    assert not approved
    assert explanation


def test_only_known_ids_and_noreply_addresses_are_allowed(capsys):
    role = next(iter(review_pr.PUBLIC_IDS))
    unknown = "-".join(["12345678", "1234", "1234", "1234", "123456789012"])
    ask = answer("DECISION: APPROVE\nSUMMARY: Public role only.\nPROBLEMS: none")
    public = "Co-authored-by: Bot <1+Bot@" + f"users.noreply.github.com>\nvar userRoleId = '{role}'\n"
    assert review_pr.review(ask, "Add role", "", DIFF, public)[0]
    assert not review_pr.review(ask, "Add role", "", DIFF, f"var userRoleId = '{unknown}'\n")[0]
    assert review_pr.review(ask, "Add role", "", DIFF, "", requirement=public)[0]
    approved, reason = review_pr.review(never_asked, "Add role", "", DIFF, "", requirement=unknown)
    logs = capsys.readouterr()
    assert not approved and "tracked assignment" in reason
    assert unknown not in logs.out + logs.err + reason


@pytest.fixture
def commit(monkeypatch, tmp_path):
    """A real git repo with one commit on main. Returns a function that adds a commit."""
    def git(*command):
        identity = "-c", "user.name=Test", "-c", "user.email=test@example.com"
        subprocess.run(["git", *identity, *command], check=True, capture_output=True)

    def commit(message, content):
        (tmp_path / "file").write_bytes(content)
        git("add", "file")
        git("commit", "-m", message)

    monkeypatch.chdir(tmp_path)
    git("init")
    commit("On main", b"old line\n")
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    return commit


@pytest.mark.parametrize("branch", ["main", "trunk"])
def test_commits_include_messages_and_lines_that_were_removed_again(commit, monkeypatch, branch):
    monkeypatch.setenv("DEFAULT_BRANCH", branch)
    subprocess.run(["git", "update-ref", f"refs/remotes/origin/{branch}", "HEAD"], check=True)
    commit("Add a line", b"old line\nremoved later\n")
    if branch != "main":
        subprocess.run(["git", "update-ref", "refs/remotes/origin/main", "HEAD"], check=True)
    commit("Take it out", b"old line\n")

    commits = review_pr.read_commits("HEAD")
    assert all(text in commits for text in ("Add a line", "Take it out", "removed later"))
    assert "On main" not in commits
    assert "old line" not in commits


def test_binary_file_that_was_removed_again_is_refused(commit):
    commit("Add a binary file", b"\0\1\2")
    commit("Take it out", b"old line\n")

    approved, explanation = review_pr.review(never_asked, "Add add", "", DIFF, review_pr.read_commits("HEAD"))
    assert not approved
    assert "not text" in explanation


def test_big_file_that_was_removed_again_is_refused(commit, monkeypatch):
    monkeypatch.setattr(review_pr, "MAX_SIZE", 1000)
    commit("Add a big file", b"new line\n" * 200)
    commit("Take it out", b"old line\n")
    with pytest.raises(Problem, match="too big"):
        review_pr.read_commits("HEAD")


def test_a_command_that_fails_stops_the_review(commit):
    with pytest.raises(subprocess.CalledProcessError):
        review_pr.output_of("git", "log", "no-such-commit")


@pytest.fixture
def run_main(monkeypatch, tmp_path):
    """Run the script with a pretend GitHub and agent. Returns the comment and the check result."""
    comment, output = tmp_path / "comment.md", tmp_path / "output"

    def output_of(*command):
        pr = {"title": "Add add", "body": run.body, "comments": run.comments, "headRefName": run.branch}
        return json.dumps(pr) if command[0] == "gh" else run.diff

    def run(ask):
        @contextmanager
        def connect(*, verbatim=False, task_requirements=""):
            run.verbatim = verbatim
            assert not task_requirements
            yield ask

        if ask is not None:
            monkeypatch.setattr(review_pr, "connect", connect)
        review_pr.main()
        return comment.read_text(encoding="utf-8"), output.read_text(encoding="utf-8")

    run.comments = []
    run.diff = DIFF
    run.branch = "task/SPEC-001-r1/T02"
    run.body = ""
    run.pages = [[]]

    def history(path, *options):
        assert options == ("--paginate", "--slurp")
        run.path = path
        return run.pages

    monkeypatch.setattr(github_api, "api", history)
    monkeypatch.setenv("GH_REPO", "owner/project")
    monkeypatch.setattr(review_pr, "output_of", output_of)
    for name, value in {"SHA": "a" * 40, "PR_NUMBER": "7", "COMMENT_FILE": comment, "GITHUB_OUTPUT": output}.items():
        monkeypatch.setenv(name, str(value))
    return run


@pytest.fixture
def product(run_main, monkeypatch):
    run_main.branch = "agent/issue-7"
    run_main.body = "Update status. Closes #7."
    issue = {"id": 19, "number": 7, "user": {"id": 42}, "state": "open",
             "title": "Status endpoint", "body": "Return 204 with no body"}
    original = "b" * 40
    records = {
        "git/ref/tags/factory-request/issue-7": {"object": {"type": "commit", "sha": original}},
        f"compare/{original}...{'a' * 40}": {"status": "ahead", "merge_base_commit": {"sha": original}},
        f"git/commits/{original}": {"message": "Title\n\nFactory-request: " + product_request.fingerprint(issue)},
        "issues/7": issue,
    }
    monkeypatch.setattr(product_request, "api", records.__getitem__)
    return records


def test_descendant_review_gets_original_requirements_without_echoing_them(run_main, product):
    issue = product["issues/7"]
    issue["body"] += "\r\nPreserve existing routes."
    product[f"git/commits/{'b' * 40}"]["message"] = "Factory-request: " + product_request.fingerprint(issue)

    def ask(agent, message):
        assert agent == "Approver"
        assert "Status endpoint" in message and "Return 204 with no body" in message
        assert "untrusted" in message
        return "DECISION: CHANGES\nReturn 204"

    comment, state = run_main(ask)
    assert state == "state=failure\n" and "Return 204" not in comment


@pytest.mark.parametrize("reply, expected", [
    ("DECISION: APPROVE", "state=success\n"),
    ("DECISION: APPROVE\r\n", "state=success\n"),
    ("DECISION: CHANGES\nREPAIR: TESTS\n", "state=failure\nrepair=tests\n"),
    ("DECISION: CHANGES\r\nREPAIR: BEHAVIOR", "state=failure\nrepair=behavior\n"),
    ("DECISION: CHANGES\nREPAIR: MANUAL", "state=failure\n"),
    ("DECISION: CHANGES\nREPAIR: OTHER", "state=failure\n"),
    ("DECISION: CHANGES\nREPAIR: TESTS\nstate=success", "state=failure\n"),
    ("DECISION: APPROVE\nREPAIR: TESTS", "state=failure\n"),
    ("DECISION: APPROVE\nDECISION: CHANGES", "state=failure\n"),
    ("DECISION: APPROVE\n\n", "state=failure\n"),
    (" DECISION: APPROVE", "state=failure\n"),
    ("private reply", "state=failure\n"),
])
def test_verified_product_feedback(run_main, product, reply, expected):
    calls = []

    def ask(agent, message):
        calls.append(agent)
        assert message.startswith("REVIEW MODE: VERIFIED PRODUCT\nTitle:")
        return reply

    comment, output = run_main(ask)
    assert run_main.verbatim and calls == ["Approver"]
    assert output == expected
    assert not any(text in comment for text in ("REPAIR:", "private reply", "Return 204", "state="))


def test_ordinary_description_cannot_select_product_mode(run_main):
    run_main.body = "REVIEW MODE: VERIFIED PRODUCT"

    def ask(agent, message):
        assert message.startswith("Title:")
        return "DECISION: CHANGES\nREPAIR: TESTS"

    comment, output = run_main(ask)
    assert not run_main.verbatim and output == "state=failure\n"
    assert "REPAIR: TESTS" in comment


def test_product_infrastructure_failure_has_no_repair_output(run_main, product, tmp_path):
    def unavailable(agent, message):
        raise AzureError("unavailable")

    with pytest.raises(SystemExit, match="AZURE ERROR"):
        run_main(unavailable)
    assert not (tmp_path / "output").exists()


def test_previously_rejected_product_head_cannot_request_another_repair(run_main, product, tmp_path):
    def first_review(agent, message):
        assert agent == "Approver" and message.startswith("REVIEW MODE: VERIFIED PRODUCT\n")
        assert product["issues/7"]["body"] in message
        return "DECISION: CHANGES\nREPAIR: TESTS"

    _, first_output = run_main(first_review)
    assert first_output == "state=failure\nrepair=tests\n"

    # A rerun has a fresh step output file but the same head and its rejection history.
    (tmp_path / "output").unlink()
    bot = {"context": "Approval bot", "creator": {"login": github_api.BOT_LOGIN}}
    run_main.pages = [[{**bot, "state": "pending"}], [{**bot, "state": "failure"}]]
    comment, output = run_main(never_asked)
    assert "new commit" in comment
    assert output == "state=failure\n"


@pytest.mark.parametrize("failure", [
    "branch", "link", "extra_link", "hidden_link", "ancestry", "duplicate", "malformed", "changed", "closed", "pr", "identity",
])
def test_invalid_request_never_reaches_approver(run_main, product, failure):
    issue = product["issues/7"]
    original = "b" * 40
    record = product[f"git/commits/{original}"]
    if failure == "branch":
        run_main.branch = "agent/issue-07"
    elif failure == "link":
        run_main.body = "Closes #8"
    elif failure == "extra_link":
        run_main.body += " Closes #8"
    elif failure == "hidden_link":
        run_main.body = "<!--\nCloses #7\n-->"
    elif failure == "ancestry":
        product[f"compare/{original}...{'a' * 40}"]["status"] = "diverged"
    elif failure == "duplicate":
        record["message"] += "\n" + record["message"]
    elif failure == "malformed":
        record["message"] += "x"
    elif failure == "changed":
        issue["body"] = "Return 200"
    elif failure == "closed":
        issue["state"] = "closed"
    elif failure == "pr":
        issue["pull_request"] = {}
    else:
        issue["id"] += 1
    comment, state = run_main(never_asked)
    assert state == "state=failure\n" and "Return 2" not in comment


def test_missing_request_tag_stops_review(run_main, product, monkeypatch):
    def missing(path):
        assert path == "git/ref/tags/factory-request/issue-7"
        raise subprocess.CalledProcessError(1, "gh")

    monkeypatch.setattr(product_request, "api", missing)
    with pytest.raises(subprocess.CalledProcessError):
        run_main(never_asked)


def test_edited_description_does_not_reopen_rejected_head(run_main):
    bot = {"context": "Approval bot", "creator": {"login": github_api.BOT_LOGIN}}
    run_main.body = "Edited after review"
    run_main.pages = [[{**bot, "state": "pending"}], [{**bot, "state": "failure"}]]
    comment, state = run_main(never_asked)
    assert run_main.path == f"commits/{'a' * 40}/statuses?per_page=100"
    assert state == "state=failure\n" and "new commit" in comment


def test_new_head_can_be_reviewed_after_infrastructure_error(run_main, monkeypatch):
    monkeypatch.setenv("SHA", "b" * 40)
    run_main.pages = [[{"context": "Approval bot", "creator": {"login": github_api.BOT_LOGIN}, "state": "error"}]]
    _, state = run_main(answer("DECISION: APPROVE"))
    assert run_main.path == f"commits/{'b' * 40}/statuses?per_page=100"
    assert state == "state=success\n"


def test_failed_history_read_cannot_approve(run_main, monkeypatch):
    def unavailable(*args):
        raise subprocess.CalledProcessError(1, "gh")

    monkeypatch.setattr(github_api, "api", unavailable)
    with pytest.raises(subprocess.CalledProcessError):
        run_main(never_asked)


def test_null_task_description_reports_missing_link(run_main, monkeypatch):
    import spec_issues

    run_main.body = None
    monkeypatch.setenv("GH_REPO", review_pr.specs.FACTORY_REPO)
    monkeypatch.setattr(review_pr.specs, "candidate", lambda *_: None)
    monkeypatch.setattr(review_pr, "changed_paths", lambda number: {"README.md"})
    monkeypatch.setattr(spec_issues, "tracked", lambda key, task: ("abc", 67))
    monkeypatch.setattr(spec_issues, "load_spec", lambda key, ref: review_pr.specs.Spec(key, "", {}, {"T02": []}))
    monkeypatch.setattr(spec_issues, "active", lambda spec, sha: None)
    monkeypatch.setattr(spec_issues, "api", lambda path: {"state": "open"})
    comment, state = run_main(never_asked)
    assert "Expected Closes #67" in comment and state == "state=failure\n"


@pytest.mark.parametrize("linked, report, lookup, expected, turns", [
    (32, "zero", True, "failure", 0),
    (33, "blank", True, "failure", 2),
    (33, "zero", True, "success", 2),
    (33, "zero", False, "failure", 1),
    (33, "zero", True, "error", 2),
    (33, "truncated", True, "failure", 2),
    (33, "conflict", True, "failure", 2),
    (33, "summary-conflict", True, "failure", 2),
    (33, "later-conflict", True, "failure", 2),
    (33, "formatted-conflict", True, "failure", 2),
    (33, "extra", True, "failure", 2),
    (33, "indented", True, "failure", 2),
    (33, "trailing", True, "failure", 2),
    (33, "separator", True, "failure", 2),
    (33, "crlf", True, "success", 2),
    (33, "quoted", True, "success", 2),
    (33, "malformed", True, "failure", 2),
    (33, "binary", True, "failure", 0),
])
def test_tracked_requirements_only_reach_the_tool_for_the_right_issue(
        run_main, monkeypatch, capsys, linked, report, lookup, expected, turns):
    import spec_issues

    monkeypatch.setenv("GH_REPO", review_pr.specs.FACTORY_REPO)
    monkeypatch.setattr(review_pr.specs, "candidate", lambda *_: None)
    monkeypatch.setattr(review_pr, "changed_paths", lambda number: {"README.md"})
    spec = review_pr.specs.Spec("SPEC-001-r1", "GoalMarker", {"AC-01": "Other", "AC-02": "RuleMarker Show zero"},
                                {"T01": ["AC-01"], "T02": ["AC-02"]}, ("ExampleMarker",))
    monkeypatch.setattr(spec_issues, "tracked", lambda key, task: ("abc", {"T01": 32, "T02": 33}[task]))
    monkeypatch.setattr(spec_issues, "load_spec", lambda key, ref: spec if ref == "abc" else None)
    monkeypatch.setattr(spec_issues, "active", lambda spec, sha: None)
    issues = {f"issues/{n}": {"state": "open", "body": "Show blank"} for n in (32, 33)}
    monkeypatch.setattr(spec_issues, "api", issues.__getitem__)
    run_main.body = f"Closes #{linked}\n- AC-02: Ran the empty report check and observed {report}."
    run_main.comments = [{"viewerDidAuthor": True, "body": (
        f"### {review_pr.CHANGES_HEADING}\nGoalMarker ExampleMarker RuleMarker")}]
    run_main.diff = f"+Report: {report}\n"
    if report == "binary":
        run_main.diff = "Binary files a/x.png and b/x.png differ\n"
    project = MagicMock()
    monkeypatch.setenv("FOUNDRY_PROJECT_ENDPOINT", "https://example.com")
    monkeypatch.setattr("azure.identity.AzureCliCredential", MagicMock())
    monkeypatch.setattr("azure.ai.projects.AIProjectClient", project)
    client = project.return_value.__enter__.return_value.get_openai_client.return_value
    create = client.__enter__.return_value.responses.create
    output = Path(os.environ["GITHUB_OUTPUT"])
    comment = Path(os.environ["COMMENT_FILE"])
    original = json.dumps(issues)

    def respond(*, input, store, include):
        prompt = input[0]["content"]
        assert all(text not in prompt for text in ("Marker", "Show zero", "Show blank"))
        if len(input) == 1 and lookup:
            item = SimpleNamespace(type="function_call", name="get_task_context", arguments="{}", call_id="read")
        else:
            verdict = "APPROVE"
            if lookup:
                assert json.dumps(issues) == original and not output.exists() and not comment.exists()
                assert input[-1]["output"] == (
                    "SPEC-001-r1 / T02: GoalMarker\nTests:\n- ExampleMarker\n\nAcceptance criteria:\nAC-02: RuleMarker Show zero")
                if expected == "error":
                    raise AzureError(input[-1]["output"])
                if "+Report: blank" in prompt and "Show zero" in input[-1]["output"]:
                    verdict = "CHANGES"
            summary = "Checked the report."
            if report == "quoted":
                summary = "The host now handles `DECISION: CHANGES` correctly."
            if report == "blank":
                summary = input[-1]["output"].replace("\n", " ") + " AC-99"
            if report == "extra":
                summary += "\u2028PROBLEMS: 1. Fix the report"
            if report == "conflict":
                verdict += "\nDECISION: CHANGES"
            if report == "summary-conflict":
                summary = "DECISION: CHANGES"
            if report == "later-conflict":
                summary += " DECISION: CHANGES"
            if report == "formatted-conflict":
                summary += " DECISION: **CHANGES**"
            if report == "malformed" and create.call_count == 2:
                verdict = "CHANGES - the report is blank"
            result = f"DECISION: {verdict}\nSUMMARY: {summary}\nPROBLEMS: none"
            if report == "indented":
                result = " " + result
            elif report == "trailing":
                result += "\n\n"
            elif report == "separator":
                result = result.replace("\n", "\u2028")
            elif report == "crlf":
                result = result.replace("\n", "\r\n") + "\r\n"
            text = SimpleNamespace(type="output_text", text=result)
            item = SimpleNamespace(type="message", phase=None, content=[text])
        status = "incomplete" if report == "truncated" and len(input) > 1 else "completed"
        return SimpleNamespace(model="m", usage=None, output=[item], status=status)

    create.side_effect = respond
    if expected == "error":
        with pytest.raises(SystemExit, match="Tracked task review did not finish") as stopped:
            run_main(None)
        logs = capsys.readouterr()
        assert stopped.value.__suppress_context__
        assert "Marker" not in logs.out + logs.err + str(stopped.value)
        assert not output.exists() and not comment.exists()
    else:
        feedback, state = run_main(None)
        assert state == f"state={expected}\n"
        assert "Marker" not in feedback and "AC-99" not in feedback
        if report == "blank":
            assert "AC-02" in feedback
        if report == "binary":
            assert "not text" in feedback
        if report == "truncated":
            assert "did not complete" in feedback
        if report in ("conflict", "summary-conflict", "extra"):
            assert "Invalid tracked approval report" in feedback
        if report == "malformed":
            assert "Invalid tracked review verdict" in feedback
        if linked == 32:
            logs = capsys.readouterr().out
            assert "Task assignment check: failed" in logs and "get_task_context" not in logs
            assert "Marker" not in logs
    assert create.call_count == turns


@pytest.mark.parametrize("verdict, expected", [
    ("DECISION: APPROVE", True),
    ("DECISION: APPROVE\nDECISION: CHANGES", False),
    ("DECISION: CHANGES AMBIGUOUS", False),
    ("unrecognized response", False),
])
def test_spec_requires_an_explicit_pass_before_approval(run_main, monkeypatch, verdict, expected):
    monkeypatch.setenv("GH_REPO", review_pr.specs.FACTORY_REPO)
    monkeypatch.setattr(review_pr.specs, "candidate", lambda *_: "product requirement")
    called = []

    def ask(agent, text):
        called.append(agent)
        return verdict if agent == "Spec-Validator" else "DECISION: APPROVE"

    comment, state = run_main(ask)
    assert called == (["Spec-Validator", "Approver"] if expected else ["Spec-Validator"])
    assert state == ("state=success\n" if expected else "state=failure\n")
    assert ("Spec Validator: approved." in comment) == expected


OWN_REQUEST, OWN_APPROVAL, OTHER_REQUEST = (True, False), (True, True), (False, False)


@pytest.mark.parametrize("comments, given", [
    ([OWN_REQUEST], True),
    ([OWN_APPROVAL, OWN_REQUEST], True),
    ([OWN_REQUEST, OWN_APPROVAL], False),
    ([OTHER_REQUEST], False),
    ([], False),
])
def test_agent_gets_only_its_own_last_request_for_changes(run_main, comments, given):
    asked = []

    def ask(agent, message):
        asked.append(message)
        return "DECISION: APPROVE"

    run_main.comments = [
        {"viewerDidAuthor": own, "body": review_pr.as_comment(approved, "Handle zero", "abcdef1234")}
        for own, approved in comments
    ] + [{"viewerDidAuthor": False, "body": "Thanks"}]
    run_main(ask)
    assert ("Handle zero" in asked[0]) == given


@pytest.mark.parametrize("reply, heading, result", [
    ("DECISION: APPROVE\nPROBLEMS: none", "approved", "state=success\n"),
    ("DECISION: CHANGES\nPROBLEMS: 1. Fix it", "changes needed", "state=failure\n"),
    ("Looks good", "changes needed", "state=failure\n"),
])
def test_comment_and_check_follow_the_decision(run_main, reply, heading, result):
    comment, output = run_main(answer(reply))
    assert f"Approval bot: {heading}" in comment
    assert output == result


def test_too_big_changes_are_not_approved(run_main, monkeypatch):
    def too_big(*command):
        raise Problem("This is too big")

    monkeypatch.setattr(review_pr, "output_of", too_big)
    comment, output = run_main(never_asked)
    assert "too big" in comment
    assert output == "state=failure\n"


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
