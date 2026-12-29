import json
from unittest.mock import MagicMock

import httpx
import pytest
from azure.core.exceptions import AzureError
from openai import BadRequestError, NotFoundError, OpenAIError
from openai.types.responses import Response, ResponseUsage
from openai.types.responses.response_usage import InputTokensDetails

import checks
import orchestrator
import progress
from checks import Problem
from review_replies import code, finding

SRC = "product/src/calculator.py"
TEST = "product/tests/test_calculator.py"
GOOD = {
    SRC: "def add(a, b):\n    return a + b\n",
    TEST: "from calculator import add\n\n\ndef test_add():\n    assert add(2, 3) == 5\n",
}
BROKEN = {**GOOD, SRC: "def add(a, b):\n    return a - b\n"}
ALLOW, BLOCK = "DECISION: ALLOW\nREASON: ok", "DECISION: BLOCK\nREASON: no"
APPROVE = code()
ISSUE = finding(locations=[dict(file=1, line=2, quote="a + b")], impact="private feedback")
CHANGES = code(ISSUE)
REJECT = code(ISSUE, decision="REJECT")


def as_reply(files):
    return json.dumps({"files": [{"path": p, "content": c} for p, c in files.items()], "notes": "x"})


class Team:
    """Pretend agents. Each one gives its replies in order, then repeats the last."""

    def __init__(self, **replies):
        self.replies = {
            "Security-Guard": replies.get("guard", [ALLOW]),
            "Planner": replies.get("planner", ["1. Do it"]),
            "Developer": replies.get("developer", [as_reply(GOOD)]),
            "Reviewer": replies.get("reviewer", [APPROVE]),
        }
        self.calls = []

    def __call__(self, agent, message):
        self.calls.append((agent, message))
        count = self.count(agent)
        return self.replies[agent][min(count, len(self.replies[agent])) - 1]

    def count(self, agent):
        return sum(name == agent for name, _ in self.calls)

    def build(self, existing=None):
        return orchestrator.build(self, "Add add", existing or {})


def test_approved_change_is_returned():
    team = Team()
    assert team.build() == GOOD
    assert [name for name, _ in team.calls] == [
        "Security-Guard", "Planner", "Developer", "Security-Guard", "Reviewer",
    ]


def test_blocked_request_never_reaches_the_planner():
    team = Team(guard=[BLOCK])
    with pytest.raises(orchestrator.Stopped, match="blocked"):
        team.build()
    assert team.count("Planner") == 0


def test_blocked_code_is_never_run(monkeypatch):
    monkeypatch.setattr(orchestrator, "run_tests", lambda files: pytest.fail("code was run"))
    with pytest.raises(orchestrator.Stopped, match="blocked"):
        Team(guard=[ALLOW, BLOCK]).build()


def test_risky_code_is_never_run(monkeypatch):
    monkeypatch.setattr(orchestrator, "run_tests", lambda files: pytest.fail("code was run"))
    team = Team(developer=[as_reply({**GOOD, SRC: "import os\n"})])
    with pytest.raises(orchestrator.RetriesExhausted, match="after 3 retries"):
        team.build()
    assert "import os" in team.calls[-1][1].partition("Problems to fix:\n")[2]
    assert team.count("Developer") == 4


def test_failed_test_goes_back_to_the_developer():
    team = Team(developer=[as_reply(BROKEN), as_reply({SRC: GOOD[SRC]})])
    assert team.build() == GOOD
    second_message = [message for name, message in team.calls if name == "Developer"][1]
    assert "The tests failed" in second_message and "a - b" in second_message
    assert team.count("Reviewer") == 1


def test_stops_after_three_retries():
    team = Team(reviewer=[CHANGES])
    with pytest.raises(orchestrator.Stopped, match="after 3 retries") as stopped:
        team.build()
    assert "private feedback" not in str(stopped.value)
    assert team.count("Developer") == 4


def test_reject_stops_without_a_retry():
    team = Team(reviewer=[REJECT])
    with pytest.raises(orchestrator.Stopped, match="rejected"):
        team.build()
    assert team.count("Developer") == 1


def test_private_feedback_shows_weak_check_and_counterexample_only_to_developer(monkeypatch, capsys):
    monkeypatch.setattr(orchestrator, "run_tests", lambda _: (True, "private diagnostics"))
    path = "product/tests/test_cart.py"
    weak = "\n" * 26 + "assert isinstance(discount, int)"
    issue = finding(locations=[dict(file=2, line=27, quote="isinstance(discount, int)")],
                    rule="Discount", situation="10 items", expected="5", predicted="zero would pass",
                    cause="Checks only the type", impact="Wrong discount goes unnoticed",
                    correction="Check the amount", verification="10 items give 5")
    team = Team(developer=[as_reply({SRC: "discount = 5", path: weak}), as_reply({path: "assert discount == 5"})],
                reviewer=[code(issue), code()])
    assert team.build()[path] == "assert discount == 5"
    feedback = [message for name, message in team.calls if name == "Developer"][1]
    assert feedback.partition("Problems to fix:\n")[2] == (
        "CHANGES: 1 blocker\n\n1. [Medium] `product/tests/test_cart.py:27` `isinstance(discount, int)`"
        " - Discount. 10 items: expected 5; predicted zero would pass. Cause: Checks only the type."
        " Impact: Wrong discount goes unnoticed. Fix: Check the amount. Verify: 10 items give 5.")
    assert "private diagnostics" not in feedback and "zero would pass" not in capsys.readouterr().out
    current, _, prior = team.calls[-1][1].partition("Earlier findings")
    assert "assert discount == 5" in current and "isinstance" not in current and "zero would pass" in prior


def test_reviewer_cannot_reuse_old_citation_after_a_correction(monkeypatch):
    monkeypatch.setattr(orchestrator, "run_tests", lambda _: (True, ""))
    team = Team(developer=[as_reply(GOOD), as_reply(BROKEN)], reviewer=[CHANGES, CHANGES])
    with pytest.raises(orchestrator.Stopped, match="invalid evidence"):
        team.build()
    assert team.count("Reviewer") == team.count("Developer") == 2


@pytest.mark.parametrize("reply", [
    code(decision="CHANGES"), code(decision="REJECT"), code(ISSUE, decision="APPROVE"),
    code(finding()), code(finding(locations=[])), code(finding(locations=[dict(file=9, line=1, quote="def")])),
    code(finding(locations=[dict(file=1, line=12, quote="def")])), code(finding(verification="")),
    code(finding(locations=[dict(file=1, line=2, quote="")])), "DECISION: CHANGES",
    code(ISSUE, dict(ISSUE, cause=ISSUE["cause"].upper())), code(dict(ISSUE, predicted="")),
    code(dict(ISSUE, locations=[dict(file=True, line=2, quote="a + b")])),
    code(dict(ISSUE, locations=[dict(file=0, line=1, quote="")])),
    code(dict(ISSUE, kind="missing")),
])
def test_bad_review_stops_before_retry(monkeypatch, reply):
    monkeypatch.setattr(orchestrator, "run_tests", lambda _: (True, ""))
    team = Team(reviewer=[reply])
    with pytest.raises(orchestrator.Stopped, match="invalid evidence"):
        team.build()
    assert team.count("Developer") == team.count("Reviewer") == 1


def test_ordered_blockers_with_request_and_multiple_locations(monkeypatch):
    monkeypatch.setattr(orchestrator, "run_tests", lambda _: (True, ""))
    missing = finding(kind="missing", cause="Missing requested behavior", severity="High",
                      locations=[dict(file=0, line=2, quote="")])
    repeated = dict(ISSUE, locations=[*ISSUE["locations"], dict(file=2, line=5, quote="add(2, 3)")])
    low = finding(severity="Low", cause="Misleading function name",
                  locations=[dict(file=1, line=1, quote="def add")])
    team = Team(reviewer=[code(low, repeated, missing), APPROVE])
    orchestrator.build(team, "Add two values.\r\nAlso support a third.", {})
    message = [message for name, message in team.calls if name == "Developer"][1]
    feedback = message.partition("Problems to fix:\n")[2]
    assert [entry.partition(" - ")[0] for entry in feedback.split("\n\n")] == [
        "CHANGES: 3 blockers",
        "1. [High] Request line 2",
        "2. [Medium] `product/src/calculator.py:2` `a + b`, `product/tests/test_calculator.py:5` `add(2, 3)`",
        "3. [Low] `product/src/calculator.py:1` `def add`",
    ]


def test_citation_withholds_unsafe_expression_but_keeps_its_location(monkeypatch):
    monkeypatch.setattr(orchestrator, "run_tests", lambda _: (True, ""))
    files = {**GOOD, SRC: GOOD[SRC].rstrip() + "  # https://example.org/private\n"}
    ref = dict(file=1, line=2, quote="https://example.org/private")
    team = Team(developer=[as_reply(files), as_reply(GOOD)],
                reviewer=[code(dict(ISSUE, locations=[ref])), APPROVE])
    team.build()
    message = [text for name, text in team.calls if name == "Developer"][1]
    feedback = message.partition("Problems to fix:\n")[2]
    assert "`product/src/calculator.py:2` (expression withheld)" in feedback
    assert ref["quote"] not in feedback


def test_safe_expression_is_not_lost_because_of_a_comment(monkeypatch):
    monkeypatch.setattr(orchestrator, "run_tests", lambda _: (True, ""))
    files = {**GOOD, SRC: GOOD[SRC].rstrip() + "  # `sum`\n"}
    team = Team(developer=[as_reply(files), as_reply(GOOD)], reviewer=[CHANGES, APPROVE])
    team.build()
    feedback = [message for name, message in team.calls if name == "Developer"][1]
    assert "`product/src/calculator.py:2` `a + b`" in feedback


@pytest.mark.parametrize("fault", ["duplicate", "extra", "mixed", "incomplete", "wrong_tool", "bad_json"])
def test_invalid_approval_operation_never_releases_a_proposal(monkeypatch, fault):
    monkeypatch.setattr(orchestrator, "run_tests", lambda _: (True, ""))
    approval = code()
    call = approval.output[0]
    if fault == "duplicate":
        call.arguments = '{"decision":"CHANGES","decision":"APPROVE","findings":[]}'
    elif fault == "extra":
        approval.output.append(call)
    elif fault == "mixed":
        approval.output.append(MagicMock(type="message"))
    elif fault == "incomplete":
        call.status = "incomplete"
    elif fault == "wrong_tool":
        call.name = "github_read"
    else:
        call.arguments = "{"
    team = Team(reviewer=[approval])
    with pytest.raises(orchestrator.Stopped, match="invalid evidence"):
        team.build()
    assert team.count("Reviewer") == team.count("Developer") == 1


def test_unclear_decision_is_asked_again_then_stops():
    assert Team(guard=["Looks fine!", ALLOW]).build() == GOOD
    with pytest.raises(orchestrator.Stopped, match="clear decision"):
        Team(guard=["Looks fine!"]).build()


def test_no_files_stops():
    with pytest.raises(orchestrator.Stopped, match="no changes"):
        Team(developer=[as_reply({})]).build()


def test_existing_files_are_tested_but_only_changes_are_returned():
    multiply = {
        "product/src/multiply.py": "def multiply(a, b):\n    return a * b\n",
        "product/tests/test_multiply.py": "from multiply import multiply\n\n\ndef test_it():\n    assert multiply(4, 3) == 12\n",
    }
    assert Team(developer=[as_reply(multiply)]).build(GOOD) == multiply


@pytest.mark.parametrize("path", [
    "factory/orchestrator.py", ".github/workflows/x.yml", "product/src/../../x.py",
    "product/src\\x.py", "/product/src/x.py", "C:/product/src/x.py", "product/tests/conftest.py",
    "product/pytest.ini", "product/src/json.py", "product/src/pytest.py", "product/src/x.py\n",
])
def test_paths_that_are_refused(path):
    with pytest.raises(Problem):
        checks.parse_files(as_reply({path: "x = 1\n"}))


@pytest.mark.parametrize("reply", ["hello", "[]", "{}", '{"files": [{"path": 1}]}', '```json\n{"files": []}\n```'])
def test_replies_that_are_refused(reply):
    with pytest.raises(Problem):
        checks.parse_files(reply)


@pytest.mark.parametrize("code", [
    "import os",
    "from os import system",
    "import json.tool, socket",
    "from . import x",
    "from dataclasses import sys",
    "import dataclasses\ndataclasses.sys.exit()",
    "import json\njson.codecs.open('x')",
    "import random",
    "eval('1')",
    "f = open",
    "__import__('os')",
    "().__class__.__bases__",
    "import pytest as p",
    "from pytest import mark",
    "import pytest\npytest.importorskip('os')",
    "import pytest\nm = pytest.mark\n" "@m.skipif('x')\ndef test_a(): pass",
    "def test_a(monkeypatch): pass",
    "pytest_plugins = ['pytester']",
    "def f(:",
])
def test_code_that_is_refused(code):
    with pytest.raises(Problem):
        checks.check_safe_to_run({SRC: code})


def test_ordinary_code_is_accepted():
    checks.check_safe_to_run({
        "product/src/shapes.py": (
            "import math\nfrom dataclasses import dataclass\n\n\nclass Base:\n    def __init__(self):\n"
            "        self._sides = 0\n\n\nclass Circle(Base):\n    def __init__(self, r):\n"
            "        super().__init__()\n        self.r = r\n\n    def area(self):\n        return math.pi * self.r ** 2\n"
        ),
        "product/tests/test_shapes.py": (
            "import pytest\nfrom shapes import Circle\n\n\n"
            "@pytest.mark.parametrize('r', [1, 2])\n"
            "def test_area(r):\n    assert Circle(r).area() == pytest.approx(3.14159 * r * r, rel=1e-3)\n"
        ),
    })


@pytest.mark.parametrize("text", [
    "ghp_" + "a1B2" * 9,
    "-----BEGIN " + "PRIVATE KEY-----",
    "password = " + "'correct-horse-battery'",
    "-".join(["0a1b2c3d", "0a1b", "0a1b", "0a1b", "0a1b2c3d4e5f"]),
    "someone" + "@" + "contoso.com",
])
def test_secrets_are_refused_without_repeating_them(text):
    with pytest.raises(Problem) as problem:
        checks.check_secrets({SRC: f"x = {text!r}\n"})
    assert text not in str(problem.value)


def test_azure_ids_are_hidden_in_errors():
    account_id = "-".join(["0a1b2c3d", "0a1b", "0a1b", "0a1b", "0a1b2c3d4e5f"])
    assert orchestrator.hide_azure_details(f"Identity(object id: {account_id}) refused") == (
        "Identity(object id: [id hidden]) refused"
    )


@pytest.mark.parametrize("ending", ["azure.com", "azure.net", "azure.us", "azure.cn", "azure-api.net", "azurefd.net", "azurewebsites.net", "windows.net"])
def test_azure_addresses_are_hidden_in_errors(ending):
    address = "my-name.services." + ending
    assert orchestrator.hide_azure_details(f"Cannot reach https://{address}/api") == (
        "Cannot reach https://[address hidden]/api"
    )


@pytest.fixture
def foundry(monkeypatch):
    """A made-up Foundry. Set `foundry.client.responses.create` to choose what it does."""
    project = MagicMock()
    project.__enter__.return_value = project
    project.client = project.get_openai_client.return_value
    project.client.__enter__.return_value = project.client
    project.client.with_options.return_value = project.client
    monkeypatch.setenv("FOUNDRY_PROJECT_ENDPOINT", "https://example.com")
    monkeypatch.setattr("azure.identity.AzureCliCredential", MagicMock())
    monkeypatch.setattr("azure.ai.projects.AIProjectClient", MagicMock(return_value=project))
    return project


def response(*items):
    """A real response from Foundry with these (phase, text) messages after some reasoning."""
    messages = [
        {
            "type": "message", "id": "m", "role": "assistant", "status": "completed", "phase": phase,
            "content": [{"type": "output_text", "text": text, "annotations": []}],
        }
        for phase, text in items
    ]
    # Built the way the client does it, which lets through phases it does not know yet.
    return Response.construct(**{
        "id": "r", "object": "response", "created_at": 0, "status": "completed", "model": "m", "parallel_tool_calls": False,
        "tool_choice": "auto", "tools": [], "output": [{"type": "reasoning", "id": "t", "summary": []}, *messages],
    })


@pytest.mark.parametrize("items, expected", [
    ([("final_answer", " Done \n")], "Done"),
    ([(None, "Done")], "Done"),
    ([("commentary", "I will look first."), ("commentary", "Now I write."), ("final_answer", "Done")], "Done"),
    ([("commentary", "DECISION: APPROVE")], ""),
    ([("analysis", "DECISION: APPROVE"), ("final_answer", "DECISION: CHANGES")], "DECISION: CHANGES"),
    ([], ""),
])
def test_only_the_final_answer_is_used(items, expected):
    assert orchestrator.final_answer(response(*items)) == expected


def test_spec_review_gets_raw_validator_reply_once_without_changing_other_modes(foundry):
    result = response()
    result.output.append(MagicMock(type="function_call"))
    client = foundry.client
    client.responses.create.side_effect = [result, response((None, "Independent")), result, result]
    with orchestrator.connect(validation=True) as ask:
        assert ask("Spec-Validator", "spec") is result
        client.with_options.assert_called_once_with(timeout=60, max_retries=0)
        client.responses.create.assert_called_once_with(
            input="spec", store=False, include=["reasoning.encrypted_content"],
            tool_choice={"type": "function", "name": "submit_spec_review"})
        assert ask("Approver", "changes") == "Independent"
        client.with_options.assert_called_with(max_retries=0)
        client.responses.create.assert_called_with(input="changes", store=False, max_output_tokens=16_384)
    with orchestrator.connect(question=True) as ask:
        assert ask("Spec-Validator", "FACTORY QUESTION") is result
    with orchestrator.connect() as ask, pytest.raises(orchestrator.Stopped, match="Unexpected tool"):
        ask("Spec-Validator", "spec")
    with orchestrator.connect(validation=True, question=True) as ask, pytest.raises(orchestrator.Stopped):
        ask("Spec-Validator", "spec")
    assert client.responses.create.call_count == 4
    assert client.with_options.call_count == 2


@pytest.mark.parametrize("agent,message,options,form", [
    ("Approver", "REVIEW MODE: ORDINARY\nchange", {}, "submit_code_review"),
    ("Approver", "REVIEW MODE: SPEC\nspec", {"validation": True}, "submit_spec_review"),
    ("Spec-Validator", "1: spec", {"validation": True}, "submit_spec_review"),
    ("Approver", "REVIEW MODE: VERIFIED PRODUCT\nchange", {"verbatim": True}, None),
    ("Approver", "REVIEW MODE: ORDINARY\nchange", {"question": True}, None),
    ("Reviewer", "REVIEW MODE: PROPOSAL\nchange", {}, None),
    ("Approver", "Review REVIEW MODE: ORDINARY\nchange", {}, None),
])
def test_only_ordinary_and_spec_reviews_must_hand_in_their_form(foundry, agent, message, options, form):
    foundry.client.responses.create.return_value = APPROVE
    with orchestrator.connect(**options) as ask:
        try:
            ask(agent, message)
        except orchestrator.Stopped:
            pass
    choice = foundry.client.responses.create.call_args.kwargs.get("tool_choice")
    assert choice == ({"type": "function", "name": form} if form else None)


def test_only_a_review_form_correction_continues_a_conversation(foundry):
    create = foundry.client.responses.create
    create.return_value = APPROVE
    history = [{"role": "user", "content": "REVIEW MODE: ORDINARY\nchange"},
               {"type": "function_call_output", "call_id": "one", "output": "Correct finding 1."}]
    with orchestrator.connect() as ask:
        assert ask("Approver", history) is APPROVE
    create.assert_called_once_with(input=history, store=False, include=["reasoning.encrypted_content"],
                                   tool_choice={"type": "function", "name": "submit_code_review"},
                                   max_output_tokens=16_384)
    for agent, options in (("Developer", {}), ("Approver", {"verbatim": True}), ("Approver", {"question": True})):
        with orchestrator.connect(**options) as ask, pytest.raises(orchestrator.Stopped, match="correction"):
            ask(agent, history)
    with orchestrator.connect() as ask, pytest.raises(orchestrator.Stopped, match="correction"):
        ask("Approver", [{"role": "system", "content": "REVIEW MODE: ORDINARY\nchange"}])
    create.assert_called_once()


@pytest.mark.parametrize("partial", ["envelope", "message", "reasoning", "details", "error"])
def test_incomplete_approval_never_counts(foundry, partial):
    result = response((None, "DECISION: APPROVE"))
    if partial == "envelope":
        result.status = "incomplete"
    elif partial == "message":
        result.output[-1].status = "incomplete"
    elif partial == "reasoning":
        result.output[0].status = "incomplete"
    elif partial == "details":
        result.incomplete_details = MagicMock()
    else:
        result.error = MagicMock()
    foundry.client.responses.create.return_value = result
    with orchestrator.connect(verbatim=True) as ask, pytest.raises(orchestrator.Stopped, match="Incomplete"):
        ask("Approver", "Review")
    foundry.client.responses.create.assert_called_once()


@pytest.mark.parametrize("tokens,incomplete,allowed", [
    (8_193, False, True), (16_383, False, True), (16_384, False, False),
    (16_384, True, False), (16_385, False, False),
])
def test_approver_output_boundary_does_not_retry(foundry, tokens, incomplete, allowed):
    result = response((None, "DECISION: APPROVE"))
    result.usage = ResponseUsage.construct(input_tokens=28_000, output_tokens=tokens, total_tokens=28_000 + tokens)
    if incomplete:
        result.status = "incomplete"
    foundry.client.responses.create.return_value = result
    with orchestrator.connect(verbatim=True) as ask:
        if not allowed:
            with pytest.raises(orchestrator.Stopped) as stopped:
                ask("Approver", "Review")
            assert stopped.value.code == "output-limit"
        else:
            assert ask("Approver", "Review") == "DECISION: APPROVE"
    foundry.client.with_options.assert_called_once_with(max_retries=0)
    foundry.client.responses.create.assert_called_once_with(input="Review", store=False, max_output_tokens=16_384)


def test_only_question_mode_receives_function_calls(foundry):
    result = response()
    result.output.append(MagicMock(type="function_call"))
    foundry.client.responses.create.return_value = result
    with orchestrator.connect() as ask, pytest.raises(orchestrator.Stopped, match="Unexpected tool"):
        ask("Planner", "Plan this")
    with orchestrator.connect(question=True) as ask:
        assert ask("Planner", "FACTORY QUESTION") is result


def test_proposal_tool_is_not_executed_by_the_approver_or_question_host(foundry):
    foundry.client.responses.create.return_value = APPROVE
    with orchestrator.connect() as ask, pytest.raises(orchestrator.Stopped, match="Unexpected tool"):
        ask("Approver", "REVIEW MODE: PROPOSAL\n")
    with orchestrator.connect(question=True) as ask:
        assert ask("Reviewer", "FACTORY QUESTION\n{}") is APPROVE


@pytest.mark.parametrize("agent,options", [
    ("Reviewer", {}), ("Approver", {"question": True}), ("Approver", {"verbatim": True}),
])
def test_assignment_cannot_be_used_in_another_mode(foundry, agent, options):
    with orchestrator.connect(assignment="Pinned", **options) as ask, pytest.raises(orchestrator.Stopped):
        ask(agent, "REVIEW MODE: TRACKED TASK")
    foundry.client.responses.create.assert_not_called()


def test_strict_review_preserves_whitespace_in_final_answer(foundry):
    text = " DECISION: APPROVE\n\n"
    foundry.client.responses.create.return_value = response(("commentary", "Checking"), ("final_answer", text))
    with orchestrator.connect(verbatim=True) as ask:
        assert ask("Approver", "Review") == text


def test_connect_asks_the_chosen_agent(foundry):
    foundry.client.responses.create.return_value = response(("commentary", "Let me see."), ("final_answer", "Done"))
    with orchestrator.connect() as ask:
        assert ask("Developer", "Add add") == "Done"
    foundry.get_openai_client.assert_called_once_with(agent_name="Developer")
    foundry.client.responses.create.assert_called_once_with(input="Add add", store=False)
    foundry.client.__exit__.assert_called_once()
    foundry.__exit__.assert_called_once()


@pytest.mark.parametrize("agent, label", [
    ("Planner", "Planner"), ("Spec-Validator", "Spec-Validator"), ("private alias", "unknown"),
])
def test_agent_trace_groups_calls_without_logging_content(foundry, capsys, agent, label):
    result = response(("final_answer", "private answer"))
    result.usage = ResponseUsage.construct(input_tokens=13, output_tokens=0, total_tokens=13)
    foundry.client.responses.create.side_effect = [result, response()]
    with orchestrator.connect() as ask:
        assert ask(agent, "private request") == "private answer"
        ask("Developer", "private code")

    log = capsys.readouterr().out
    assert "private" not in log
    plan, develop, run = map(json.loads, log.splitlines())
    assert [plan["name"], develop["name"], run["name"]] == [label, "Developer", "factory.run"]
    assert plan["trace_id"] == develop["trace_id"] == run["trace_id"]
    assert plan["parent_id"] == develop["parent_id"] == run["span_id"]
    assert plan["input_tokens"] == 13 and plan["output_tokens"] == 0
    assert "input_tokens" not in develop and "output_tokens" not in develop
    assert all(row["status"] == "OK" and row["duration_ms"] >= 0 for row in (plan, develop, run))


def test_token_estimates_distinguish_cache_hits_and_context_rates(foundry, capsys):
    result = response((None, "Done"))
    result.model = "gpt-6-luna-2026-09-22"
    result.usage = ResponseUsage.construct(
        input_tokens=1000, output_tokens=100, total_tokens=1100,
        input_tokens_details=InputTokensDetails(cached_tokens=400, cache_write_tokens=0),
    )
    foundry.client.responses.create.return_value = result
    with orchestrator.connect() as ask:
        assert ask("Developer", "Add add") == "Done"
    call, run = map(json.loads, capsys.readouterr().out.splitlines())
    assert call["estimated_usd"] == {"short": 0.000114, "long": 0.000203}
    assert "cost_reason" not in call and "cost_reason" not in run
    assert "estimated_usd" not in run


def test_each_model_is_priced_and_totalled_for_the_run(foundry, capsys):
    def used(model):
        result = response((None, "Done"))
        result.model = model
        result.usage = ResponseUsage.construct(
            input_tokens=1_000_000, output_tokens=100_000, total_tokens=1_100_000,
            input_tokens_details=InputTokensDetails(cached_tokens=0, cache_write_tokens=0),
        )
        return result

    unpriced = used("private deployment")
    foundry.client.responses.create.side_effect = [
        used("gpt-6.2-sol-2026-11-17"), used("gpt-6-luna"), unpriced,
    ]
    with orchestrator.connect() as ask:
        for agent in ("Developer", "Planner", "Reviewer"):
            ask(agent, "private prompt")
    log = capsys.readouterr().out
    assert "private" not in log
    develop, plan, review, run = map(json.loads, log.splitlines())
    assert develop["model"] == "gpt-6.2-sol" and develop["estimated_usd"] == {"short": 3.0, "long": 5.5}
    assert plan["model"] == "gpt-6-luna" and plan["estimated_usd"] == {"short": 0.15, "long": 0.275}
    assert "model" not in review and review["cost_reason"] == "unknown_model"
    assert run["estimated_usd_by_model"] == {
        "gpt-6-luna": {"short": 0.15, "long": 0.275}, "gpt-6.2-sol": {"short": 3.0, "long": 5.5},
    }
    assert run["unpriced_calls"] == 1


def test_astra_aliases_share_totals_and_do_not_double_count_cached_input(foundry, capsys):
    def used(model, hits=0, outputs=0):
        result = response((None, "Done"))
        result.model = model
        result.usage = ResponseUsage.construct(
            input_tokens=100_000, output_tokens=outputs, total_tokens=100_000 + outputs,
            input_tokens_details=InputTokensDetails(cached_tokens=hits, cache_write_tokens=0),
        )
        return result

    foundry.client.responses.create.side_effect = [
        used("gpt-6.3-astra"), used("gpt-6.3-astra-2026-12-11"),
        used("gpt-6.3-astra", 50_000, 1000), used("gpt-6.3-astra-unknown"),
    ]
    with orchestrator.connect() as ask:
        for _ in range(4):
            ask("Approver", "Review")
    first, second, mixed, unknown, run = map(json.loads, capsys.readouterr().out.splitlines())
    assert first["estimated_usd"] == second["estimated_usd"] == {"short": 0.8, "long": 1.6}
    assert mixed["estimated_usd"] == {"short": 0.46, "long": 0.90}
    assert unknown["cost_reason"] == "unknown_model" and unknown["estimated_usd"] is None
    assert run["estimated_usd_by_model"] == {"gpt-6.3-astra": {"short": 2.06, "long": 4.1}}
    assert run["unpriced_calls"] == 1


@pytest.mark.parametrize("agent, model", [
    ("Developer", "gpt-6.2-sol"), ("Approver", "gpt-6.3-astra"), ("Planner", "gpt-6-luna"),
    ("Reviewer", "gpt-6-luna"), ("Security-Guard", "gpt-6-luna"), ("Spec-Validator", "gpt-6-luna"),
])
def test_missing_model_stops_without_trying_another(foundry, agent, model):
    request = httpx.Request("POST", "https://foundry.invalid")
    foundry.client.responses.create.side_effect = NotFoundError(
        "private details", response=httpx.Response(404, request=request),
        body={"code": "DeploymentNotFound", "message": "private details"},
    )
    with pytest.raises(orchestrator.Stopped) as stopped, orchestrator.connect() as ask:
        ask(agent, "private prompt")
    assert str(stopped.value) == f"Model {model} is not deployed in Foundry"
    foundry.client.responses.create.assert_called_once()


@pytest.mark.parametrize("model, total, hits, writes, reason", [
    ("private deployment", None, None, None, "unknown_model"),
    ("gpt-6-luna", None, None, None, "missing_usage"),
    ("gpt-6-luna", 12, None, None, "missing_cache_read"),
    ("gpt-6-luna", 12, 0, None, "missing_cache_write"),
    ("gpt-6-luna", 12, -1, 0, "missing_cache_read"),
    ("gpt-6-luna", 12, 0, False, "missing_cache_write"),
    ("gpt-6-luna", 999, 0, 2, "inconsistent_usage"),
    ("gpt-6-luna", 12, 11, 0, "inconsistent_usage"),
    ("gpt-6-luna", 12, 0, 2, "cache_write"),
])
def test_unknown_prices_explain_only_the_first_reason(foundry, capsys, model, total, hits, writes, reason):
    result = response((None, "private reply"))
    result.model = model
    details = InputTokensDetails.construct(cached_tokens=hits, cache_write_tokens=writes)
    result.usage = ResponseUsage.construct(
        input_tokens=10, output_tokens=2, total_tokens=total, input_tokens_details=details,
    )
    foundry.client.responses.create.return_value = result
    with orchestrator.connect() as ask:
        assert ask("Developer", "private prompt") == "private reply"
    log = capsys.readouterr().out
    assert "private" not in log
    call, run = map(json.loads, log.splitlines())
    assert call["cost_reason"] == reason
    assert "cost_reason" not in run and "estimated_usd" not in run
    assert call["estimated_usd"] is None
    assert call["input_tokens"] == 10


@pytest.mark.parametrize("inputs, outputs", [(None, 2), (10, None)])
def test_missing_token_count_is_not_priced_as_zero(foundry, capsys, inputs, outputs):
    result = response((None, "Done"))
    result.model = "gpt-6-luna"
    result.usage = ResponseUsage.construct(
        input_tokens=inputs, output_tokens=outputs, total_tokens=inputs or outputs,
        input_tokens_details=InputTokensDetails(cached_tokens=0, cache_write_tokens=0),
    )
    foundry.client.responses.create.return_value = result
    with orchestrator.connect() as ask:
        assert ask("Developer", "Add add") == "Done"
    call = json.loads(capsys.readouterr().out.splitlines()[0])
    assert call["estimated_usd"] is None
    assert call["cost_reason"] == "missing_usage"
    assert ("input_tokens" if inputs is None else "output_tokens") not in call


def test_trace_keeps_starting_project_revision(foundry, monkeypatch, capsys):
    monkeypatch.delenv("SHA", raising=False)
    monkeypatch.setenv("GITHUB_SHA", "A" * 40)
    foundry.client.responses.create.return_value = response()
    with orchestrator.connect() as ask:
        ask("Planner", "plan")
        monkeypatch.setenv("GITHUB_SHA", "b" * 40)
        ask("Developer", "implement")
    rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [row["project_sha"] for row in rows] == ["a" * 40] * 3


@pytest.mark.parametrize("review, event", [(None, None), (None, "abc123"), ("private alias", "a" * 40),
                                            ("", "b" * 40), ("g" * 40, None)])
def test_invalid_project_revision_is_unavailable(foundry, monkeypatch, capsys, review, event):
    for name, value in (("SHA", review), ("GITHUB_SHA", event)):
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)
    foundry.client.responses.create.return_value = response((None, "Done"))
    with orchestrator.connect() as ask:
        assert ask("Approver", "changes") == "Done"
    log = capsys.readouterr().out
    assert "private alias" not in log
    assert [json.loads(line)["project_sha"] for line in log.splitlines()] == [None, None]


def test_failed_call_propagates_without_logging_exception_details(foundry, capsys, monkeypatch):
    monkeypatch.setenv("SHA", "B" * 40)
    monkeypatch.setenv("GITHUB_SHA", "a" * 40)
    foundry.client.responses.create.side_effect = AzureError("private details")
    with pytest.raises(AzureError, match="private details"), orchestrator.connect() as ask:
        ask("Approver", "private changes")
    log = capsys.readouterr().out
    assert "private" not in log
    call, run = map(json.loads, log.splitlines())
    assert call["name"] == "Approver"
    assert call["project_sha"] == run["project_sha"] == "b" * 40
    assert call["status"] == run["status"] == "ERROR"
    assert call["estimated_usd"] is None and call["cost_reason"] == "no_response"
    assert "cost_reason" not in run and "estimated_usd" not in run


def test_trace_counts_only_actual_retries(foundry, capsys, monkeypatch):
    answers = [ALLOW, "unclear", "1. Plan", as_reply(GOOD), ALLOW, CHANGES,
               as_reply(GOOD), ALLOW, APPROVE]
    foundry.client.responses.create.side_effect = [response((None, text)) if isinstance(text, str) else text
                                                  for text in answers]
    monkeypatch.setattr(orchestrator, "run_tests", lambda files: (True, "private test output"))
    with orchestrator.connect() as ask:
        assert orchestrator.build(ask, "Add add", {}) == GOOD
    assert "private feedback" in foundry.client.responses.create.call_args_list[6].kwargs["input"]
    log = capsys.readouterr().out
    assert "private" not in log
    rows = [json.loads(line) for line in log.splitlines() if line.startswith("{")]
    assert [(row["name"], row["retry"]) for row in rows[:-1]] == [
        ("Security-Guard", 0), ("Planner", 0), ("Planner", 1),
        ("Developer", 0), ("Security-Guard", 0), ("Reviewer", 0),
        ("Developer", 1), ("Security-Guard", 0), ("Reviewer", 0),
    ]


def test_exhausted_retries_keep_feedback_out_of_cli_output(foundry, monkeypatch, capfd):
    answers = [ALLOW, "1. Plan"] + [as_reply(GOOD), ALLOW] * 4
    foundry.client.responses.create.side_effect = [response((None, text)) for text in answers]
    monkeypatch.setattr("sys.argv", ["orchestrator.py", "Add add"])
    monkeypatch.setattr(orchestrator, "read_files", lambda: {})
    monkeypatch.setattr(orchestrator, "run_tests", lambda files: (False, "private failure"))
    with pytest.raises(SystemExit, match="after 3 retries") as stopped:
        orchestrator.main()
    out, err = capfd.readouterr()
    assert "private failure" not in str(stopped.value) + out + err
    calls = [json.loads(line) for line in out.splitlines() if line.startswith("{")]
    assert [row["retry"] for row in calls if row["name"] == "Developer"] == [0, 1, 2, 3]


def refused(kind, code):
    request = httpx.Request("POST", "https://foundry.invalid")
    return kind("private details", response=httpx.Response(400, request=request), body={"code": code})


def recorded(foundry, monkeypatch, tmp_path, answers, tests=(), existing=None):
    """Run the agents with these answers after the first ALLOW. Return each saved record."""
    foundry.client.responses.create.side_effect = [
        response((None, answer)) if isinstance(answer, str) else answer for answer in [ALLOW, *answers]
    ]
    results, output = iter(tests), tmp_path / "output"
    monkeypatch.setattr("sys.argv", ["orchestrator.py", "Add add"])
    monkeypatch.setattr(orchestrator, "read_files", lambda: existing or {})
    monkeypatch.setattr(orchestrator, "save", lambda files: None)
    monkeypatch.setattr(orchestrator, "run_tests", lambda files: (next(results), "private output"))
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    try:
        orchestrator.main()
        ended = "opened"
    except SystemExit:
        ended = "stopped"
    lines = [line.removeprefix("progress=") for line in output.read_text(encoding="utf-8").splitlines()]
    monkeypatch.setenv("PROGRESS", lines[-1])
    assert progress.read_record(ended) == lines[-1].split(" ")
    return lines


@pytest.mark.parametrize("answers, tests, record", [
    (["1. Plan", as_reply(GOOD), ALLOW, as_reply(GOOD), ALLOW, APPROVE], [False, True],
     ["plan", "failed", "tested", "approved"]),
    (["1. Plan", "not JSON", as_reply(GOOD), ALLOW, CHANGES, as_reply(GOOD), ALLOW, APPROVE], [True, True],
     ["plan", "format", "tested", "changes", "tested", "approved"]),
    (["1. Plan", *[as_reply(GOOD), ALLOW] * 4], [False] * 4, ["plan", *["failed"] * 4, "stop-retries"]),
    (["No plan", "No plan"], [], ["stop-no-plan"]),
    (["1. Plan", as_reply({})], [], ["plan", "stop-no-change"]),
    (["1. Plan", as_reply(GOOD), BLOCK], [], ["plan", "stop-blocked"]),
    (["1. Plan", as_reply(GOOD), ALLOW, REJECT], [True], ["plan", "tested", "stop-refused"]),
    (["1. Plan", as_reply(GOOD), ALLOW, "Fine", "Fine"], [True], ["plan", "tested", "stop-unclear"]),
    ([AzureError("private details")], [], ["stop-azure"]),
    ([refused(NotFoundError, "DeploymentNotFound")], [], ["stop-azure"]),
    (["1. Plan", refused(BadRequestError, "content_filter")], [], ["plan", "stop-blocked"]),
    (["1. Plan", refused(BadRequestError, "other")], [], ["plan", "stop-azure"]),
])
def test_the_record_says_how_the_run_went(foundry, monkeypatch, tmp_path, answers, tests, record):
    # One line after each result, so an interrupted run keeps what it finished.
    assert recorded(foundry, monkeypatch, tmp_path, answers, tests) == [
        " ".join(record[:count]) for count in range(1, len(record) + 1)
    ]


def test_unchanged_files_are_recorded_as_no_change(foundry, monkeypatch, tmp_path):
    lines = recorded(foundry, monkeypatch, tmp_path, ["1. Plan", as_reply(GOOD)], existing=GOOD)
    assert lines[-1] == "plan stop-no-change"


def test_a_stop_without_a_public_reason_keeps_the_results(foundry, monkeypatch, tmp_path):
    foundry.__exit__.side_effect = AzureError("private details")
    tool_call = response()
    tool_call.output.append(MagicMock(type="function_call"))
    assert recorded(foundry, monkeypatch, tmp_path, ["1. Plan", tool_call]) == ["plan"]


@pytest.mark.parametrize("change, record", [
    ({"status": "failed"}, "stop-azure"),
    ({"status": "incomplete", "incomplete_details": MagicMock(reason="content_filter")}, "stop-blocked"),
])
def test_a_reply_that_reports_an_azure_problem_is_not_an_unclear_answer(
    foundry, monkeypatch, tmp_path, change, record
):
    reply = response()
    for name, value in change.items():
        setattr(reply, name, value)
    assert recorded(foundry, monkeypatch, tmp_path, [reply, reply]) == [record]


@pytest.mark.parametrize("answers, tests, record", [
    (["1. Plan", as_reply(GOOD), ALLOW, APPROVE], [True], "plan tested approved"),
    (["1. Plan", *[as_reply(GOOD), ALLOW] * 4], [False] * 4, "plan failed failed failed failed stop-retries"),
])
def test_a_failed_sign_out_does_not_change_the_record(foundry, monkeypatch, tmp_path, answers, tests, record):
    foundry.__exit__.side_effect = AzureError("private details")
    assert recorded(foundry, monkeypatch, tmp_path, answers, tests)[-1] == record


def test_a_connection_that_never_opens_is_recorded(foundry, monkeypatch, tmp_path):
    foundry.__enter__.side_effect = AzureError("private details")
    assert recorded(foundry, monkeypatch, tmp_path, []) == ["stop-azure"]


def test_the_plan_is_recorded_before_the_code_is_written(monkeypatch, tmp_path):
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    team = Team()

    def ask(agent, message):
        if agent == "Developer":
            assert output.read_text(encoding="utf-8") == "progress=plan\n"
        return team(agent, message)

    assert orchestrator.build(ask, "Add add", {}, orchestrator.recorder()) == GOOD


def test_a_record_that_cannot_be_saved_does_not_stop_the_agents(monkeypatch, tmp_path):
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "missing" / "output"))
    assert orchestrator.build(Team(), "Add add", {}, orchestrator.recorder()) == GOOD


def test_the_projects_own_env_file_is_not_used(foundry, monkeypatch, tmp_path):
    (tmp_path / ".env").write_text("FOUNDRY_PROJECT_ENDPOINT=https://wrong.example\n", encoding="utf-8")
    monkeypatch.setattr(orchestrator, "ROOT", tmp_path)
    read = []
    monkeypatch.setattr("dotenv.load_dotenv", read.append)
    with orchestrator.connect():
        pass
    assert read == [orchestrator.FACTORY.parent / ".env"]


@pytest.mark.parametrize("error", [AzureError, OpenAIError])
def test_connect_signs_out_and_passes_errors_on(foundry, error):
    foundry.client.responses.create.side_effect = error("refused")
    with pytest.raises(error), orchestrator.connect() as ask:
        ask("Developer", "Add add")
    foundry.__exit__.assert_called_once()


@pytest.mark.parametrize("error", [AzureError, OpenAIError])
def test_the_factory_hides_ids_in_azure_errors(foundry, monkeypatch, error):
    account_id = "-".join(["12345678", "1234", "1234", "1234", "123456789012"])
    foundry.client.responses.create.side_effect = error(f"{account_id} was refused: private feedback and output")
    monkeypatch.setattr("sys.argv", ["orchestrator.py", "Add add"])
    with pytest.raises(SystemExit) as stopped:
        orchestrator.main()
    assert str(stopped.value) == "\nAZURE ERROR: Agent session did not finish"


def test_tests_cannot_see_the_callers_settings(monkeypatch):
    monkeypatch.setenv("FACTORY_SECRET", "hidden")
    passed, output = checks.run_tests({
        "product/tests/test_env.py": "import os\n\n\ndef test_env():\n    assert 'FACTORY_SECRET' not in os.environ\n",
    })
    assert passed, output


def test_a_change_without_tests_fails():
    assert not checks.run_tests({SRC: GOOD[SRC]})[0]
