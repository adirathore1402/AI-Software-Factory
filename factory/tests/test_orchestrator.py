import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pytest
from azure.core.exceptions import AzureError
from openai import NotFoundError, OpenAIError
from openai.types.responses import Response, ResponseUsage
from openai.types.responses.response_usage import InputTokensDetails

import checks
import orchestrator
from checks import Problem

SRC = "product/src/calculator.py"
TEST = "product/tests/test_calculator.py"
GOOD = {
    SRC: "def add(a, b):\n    return a + b\n",
    TEST: "from calculator import add\n\n\ndef test_add():\n    assert add(2, 3) == 5\n",
}
BROKEN = {**GOOD, SRC: "def add(a, b):\n    return a - b\n"}
ALLOW, BLOCK = "DECISION: ALLOW\nREASON: ok", "DECISION: BLOCK\nREASON: no"
APPROVE = "DECISION: APPROVE\nREASON: ok\nPROBLEMS: none"
CHANGES = "DECISION: CHANGES\nREASON: no\nPROBLEMS: 1. Fix it"
REJECT = "DECISION: REJECT\nREASON: wrong feature\nPROBLEMS: 1. All of it"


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
    with pytest.raises(orchestrator.Stopped, match="import os"):
        team.build()
    assert team.count("Developer") == 4


def test_failed_test_goes_back_to_the_developer():
    team = Team(developer=[as_reply(BROKEN), as_reply({SRC: GOOD[SRC]})])
    assert team.build() == GOOD
    second_message = [message for name, message in team.calls if name == "Developer"][1]
    assert "The tests failed" in second_message and "a - b" in second_message
    assert team.count("Reviewer") == 1


def test_stops_after_three_retries():
    team = Team(reviewer=[CHANGES])
    with pytest.raises(orchestrator.Stopped, match="after 3 retries"):
        team.build()
    assert team.count("Developer") == 4


def test_reject_stops_without_a_retry():
    team = Team(reviewer=[REJECT])
    with pytest.raises(orchestrator.Stopped, match="rejected"):
        team.build()
    assert team.count("Developer") == 1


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
        "id": "r", "object": "response", "status": "completed", "created_at": 0, "model": "m", "parallel_tool_calls": False,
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


def test_only_question_mode_receives_arbitrary_function_calls(foundry):
    result = response()
    result.output.append(MagicMock(type="function_call"))
    foundry.client.responses.create.return_value = result
    with orchestrator.connect() as ask, pytest.raises(orchestrator.Stopped, match="Unexpected tool"):
        ask("Planner", "Plan this")
    with orchestrator.connect(question=True) as ask:
        assert ask("Planner", "FACTORY QUESTION") is result


def lookup(arguments="{}"):
    result = response()
    result.output[0].encrypted_content = "opaque-state"
    result.output.append(SimpleNamespace(type="function_call", name="get_task_context",
                                         arguments=arguments, call_id="read"))
    return result


@pytest.mark.parametrize("agent, options", [
    ("Reviewer", {"task_requirements": "private"}),
    ("Approver", {"question": True}),
    ("Approver", {"verbatim": True}),
    ("Approver", {}),
])
def test_context_denied_outside_tracked_review(foundry, agent, options, capsys):
    create = foundry.client.responses.create
    batch = lookup()
    batch.output.append(SimpleNamespace(type="function_call", name="github_read",
                                        arguments='{"key":"HiddenMarker"}', call_id="second"))
    create.return_value = batch
    with orchestrator.connect(**options) as ask, pytest.raises(orchestrator.Stopped, match="Unexpected tool"):
        ask(agent, "REVIEW MODE: TRACKED TASK\nImitated marker")
    assert create.call_count == 1
    logs = capsys.readouterr().out
    assert logs.count("get_task_context: failed") == logs.count("github_read: failed") == 1
    assert "HiddenMarker" not in logs and "private" not in logs


@pytest.mark.parametrize("items", [
    [("final_answer", "DECISION: CHANGES")],
    [("commentary", "DECISION: APPROVE")],
    [("final_answer", "DECI"), ("final_answer", "SION: APPROVE")],
    [("commentary", "DECI"), ("commentary", "SION: CHANGES")],
    [("commentary", "DECI"), ("commentary", "SION: CHANGES"), ("commentary", "Checking the evidence.")],
])
def test_verdict_before_lookup_blocks_the_continuation(foundry, capsys, items):
    first = lookup()
    first.output.extend(response(("commentary", "Checking"), *items).output[1:])
    create = foundry.client.responses.create
    create.side_effect = [first, response((None, "DECISION: APPROVE\nSUMMARY: OK\nPROBLEMS: none"))]
    with orchestrator.connect(task_requirements="GoalMarker") as ask, pytest.raises(orchestrator.Stopped):
        ask("Approver", "Check report")
    assert create.call_count == 1 and "GoalMarker" not in str(create.call_args)
    logs = capsys.readouterr().out
    assert "get_task_context: failed" in logs and "get_task_context: success" not in logs
    assert "GoalMarker" not in logs


@pytest.mark.parametrize("notes", [
    [("commentary", "DECISION: CHANGES")],
    [("commentary", "Checking"), ("commentary", "DECISION: CHA"), ("commentary", "NGES")],
    [("commentary", "DECI"), ("commentary", "SION: CHANGES"), ("commentary", "Checking the evidence.")],
])
def test_continuation_cannot_override_a_commentary_rejection(foundry, notes):
    create = foundry.client.responses.create
    create.side_effect = [lookup(), response(*notes, ("final_answer", "DECISION: APPROVE\nSUMMARY: OK\nPROBLEMS: none"))]
    with orchestrator.connect(task_requirements="Pinned") as ask, pytest.raises(orchestrator.Stopped):
        ask("Approver", "Check report")
    assert create.call_count == 2


@pytest.mark.parametrize("first_turn", [True, False])
@pytest.mark.parametrize("quoted", [True, False])
def test_commentary_parts_keep_verdict_boundaries_and_quotes(foundry, first_turn, quoted):
    first = lookup()
    last = response(("final_answer", "DECISION: APPROVE\nSUMMARY: OK\nPROBLEMS: none"))
    if quoted:
        notes = response(("commentary", "Example: `"), ("commentary", "DECISION: APPROVE` if correct."))
    else:
        notes = response(("commentary", "DECI"))
        notes.output[-1].content.extend(response(("commentary", "SION: CHANGES")).output[-1].content)
        notes.output[-1].content.extend(response(("commentary", "Checking the evidence.")).output[-1].content)
    turn = first if first_turn else last
    turn.output[1:1] = notes.output[1:]
    create = foundry.client.responses.create
    create.side_effect = [first, last]
    with orchestrator.connect(task_requirements="Pinned") as ask:
        if quoted:
            assert ask("Approver", "Check report").startswith("DECISION: APPROVE")
        else:
            with pytest.raises(orchestrator.Stopped):
                ask("Approver", "Check report")
            assert create.call_count == (1 if first_turn else 2)


@pytest.mark.parametrize("first_turn", [True, False])
@pytest.mark.parametrize("same_message", [True, False])
@pytest.mark.parametrize("prefix,tail,allowed", [
    ("Checking", "\u00a0DECISION: CHANGES", False),
    ("Checking\n", "**DECISION: CHANGES**", False),
    ("Checking\n", "DECISION: **CHANGES**", False),
    ("``Example: ` means literal; ", "DECISION: APPROVE``", True),
    ("Example: `DECISION:\n", "APPROVE`", True),
    ("Example: `DECISION:\n", "APPROVE`\nDECISION: CHANGES", False),
    ("Example:\n```text\nDECI", "SION: APPROVE\n```", True),
    ("Example:\n```text\nDECI", "SION: APPROVE\n```\nDECISION: CHANGES", False),
    ("Example:\n```text\nDECI", "SION: APPROVE\n````", True),
    ("Example:\n```text\nDECI", "SION: APPROVE\n````\nDECISION: CHANGES", False),
    ("> ```text\n> DECI", "SION: APPROVE\n> ```", True),
    ("> ```text\n>DECI", "SION: APPROVE\n> ```", True),
    ("> ```text\n>DECI", "SION: APPROVE\n>```\nDECISION: CHANGES", False),
    ("> ```text\n> DECI", "SION: APPROVE\n> ```\nDECISION: CHANGES", False),
    ("> ```text\n", "DECISION: CHANGES\n> ```", False),
    ("- ```text\n  DECI", "SION: APPROVE\n  ```", True),
    ("- ```text\n  DECI", "SION: APPROVE\n  ```\nDECISION: CHANGES", False),
    ("Example: \u2018The field\u2019s label is ", "DECISION: APPROVE\u2019.", True),
    ('The format example is "', 'DECISION: APPROVE".', True),
    (r'Example: "The field is \"', r'DECISION: APPROVE\"."', True),
    (r'Example: "The field is \"', 'DECISION: APPROVE\\"."\nDECISION: CHANGES', False),
    ('Example: "', r'DECISION: CHANGES\"', False),
    ('Example: "', 'DECISION: APPROVE".\u2028\u2003DECISION: CHANGES', False),
])
def test_split_commentary_distinguishes_examples_from_verdicts(
        foundry, first_turn, same_message, prefix, tail, allowed):
    first = lookup()
    last = response(("final_answer", "DECISION: APPROVE\nSUMMARY: OK\nPROBLEMS: none"))
    notes = response(("commentary", prefix), ("commentary", tail)).output[1:]
    if same_message:
        notes[0].content.extend(notes.pop().content)
    turn = first if first_turn else last
    turn.output[1:1] = notes
    create = foundry.client.responses.create
    create.side_effect = [first, last]
    with orchestrator.connect(task_requirements="Pinned") as ask:
        if allowed:
            assert ask("Approver", "Check report").startswith("DECISION: APPROVE")
        else:
            with pytest.raises(orchestrator.Stopped):
                ask("Approver", "Check report")
            assert create.call_count == (1 if first_turn else 2)


@pytest.mark.parametrize("status", ["incomplete", "in_progress"])
def test_unfinished_call_never_receives_context(foundry, capsys, status):
    first = lookup()
    first.output[-1].status = status
    create = foundry.client.responses.create
    create.return_value = first
    with orchestrator.connect(task_requirements="Pinned") as ask, pytest.raises(orchestrator.Stopped):
        ask("Approver", "Check report")
    assert create.call_count == 1
    logs = capsys.readouterr().out
    assert "get_task_context: failed" in logs and "get_task_context: success" not in logs


@pytest.mark.parametrize("first_turn", [True, False])
@pytest.mark.parametrize("after", ["", "\nDECISION: CHANGES", "DECISION: CHANGES"])
@pytest.mark.parametrize("prefix,split", [("", n) for n in (0, 1, 2, 18, -2, -1)] + [("> ", 2)])
def test_fence_at_start_of_separate_message(foundry, first_turn, after, prefix, split):
    first = lookup()
    last = response(("final_answer", "DECISION: APPROVE\nSUMMARY: OK\nPROBLEMS: none"))
    block = f"{prefix}```text\n{prefix}DECISION: APPROVE\n{prefix}```"
    pieces = [block[:split], block[split:]]
    if after.startswith("\n"):
        pieces[-1] += after
    elif after:
        pieces.append(after)
    notes = response(("commentary", "Checking the evidence."),
                     *(("commentary", text) for text in pieces if text))
    turn = first if first_turn else last
    turn.output[1:1] = notes.output[1:]
    create = foundry.client.responses.create
    create.side_effect = [first, last]
    with orchestrator.connect(task_requirements="Pinned") as ask:
        if after:
            with pytest.raises(orchestrator.Stopped):
                ask("Approver", "Check report")
            assert create.call_count == (1 if first_turn else 2)
        else:
            assert ask("Approver", "Check report").startswith("DECISION: APPROVE")


@pytest.mark.parametrize("first_turn", [True, False])
def test_refusal_blocks_tracked_review(foundry, first_turn):
    first = lookup()
    first.output.extend(response(("commentary", "Checking")).output[1:])
    last = response(("final_answer", "DECISION: APPROVE\nSUMMARY: OK\nPROBLEMS: none"))
    turn = first if first_turn else last
    turn.output[-1].content.append(SimpleNamespace(type="refusal", refusal="Cannot review"))
    create = foundry.client.responses.create
    create.side_effect = [first, last]
    with orchestrator.connect(task_requirements="Pinned") as ask, pytest.raises(orchestrator.Stopped):
        ask("Approver", "Check report")
    assert create.call_count == (1 if first_turn else 2)


@pytest.mark.parametrize("first_turn", [True, False])
def test_multiple_lookups_are_individually_refused(foundry, capsys, first_turn):
    batch = lookup()
    batch.output.append(SimpleNamespace(type="function_call", name="get_task_context",
                                        arguments='{"task":"HiddenMarker"}', call_id="other"))
    for name in ("github_read", "HiddenMarker"):
        batch.output.append(SimpleNamespace(type="function_call", name=name, arguments="{}", call_id=name))
    create = foundry.client.responses.create
    create.side_effect = [batch] if first_turn else [lookup(), batch]
    with orchestrator.connect(task_requirements="GoalMarker") as ask, pytest.raises(orchestrator.Stopped):
        ask("Approver", "Check report")
    logs = capsys.readouterr().out
    assert logs.count("get_task_context: failed") == 2
    assert logs.count("github_read: failed") == 1 and logs.count("unknown: failed") == 1
    assert logs.count("get_task_context: success") == (0 if first_turn else 1)
    assert "Marker" not in logs


@pytest.mark.parametrize("status", ["completed", "incomplete"])
def test_repeated_lookup_is_always_audited(foundry, capsys, status):
    repeat = lookup()
    repeat.status = status
    foundry.client.responses.create.side_effect = [lookup(), repeat]
    with orchestrator.connect(task_requirements="GoalMarker ExampleMarker RuleMarker") as ask:
        with pytest.raises(orchestrator.Stopped, match="Unexpected tool request"):
            ask("Approver", "Check report")
    logs = capsys.readouterr().out
    assert logs.index("get_task_context: success") < logs.index("get_task_context: failed")
    assert "Marker" not in logs


@pytest.mark.parametrize("verdict", ["APPROVE", "CHANGES"])
def test_tracked_verdict_requires_fresh_read(foundry, capsys, verdict):
    requirements = "GoalMarker\n- ExampleMarker\nAC-01: RuleMarker show zero"
    create = foundry.client.responses.create
    note = ("commentary", "I will use `DECISION: APPROVE` only if the evidence supports it.")
    decision = response(note, (None, f"DECISION: {verdict}"))
    approve = response((None, "DECISION: APPROVE"))
    initial = lookup()
    initial.output.extend(response(note).output[1:])
    create.side_effect = [initial, decision, approve, lookup('{"task":"T01"}')]
    with orchestrator.connect(task_requirements=requirements) as ask:
        assert ask("Approver", "Check report") == f"DECISION: {verdict}"
        for _ in range(2):
            with pytest.raises(orchestrator.Stopped):
                ask("Approver", "Check report")
    first, second, missed, wrong = [c.kwargs["input"] for c in create.call_args_list]
    assert first == missed == wrong == [{"role": "user", "content": "REVIEW MODE: TRACKED TASK\nCheck report"}]
    assert create.call_args_list[0].kwargs["include"] == ["reasoning.encrypted_content"]
    assert second[1].encrypted_content == "opaque-state"
    assert second == first + initial.output + [
        {"type": "function_call_output", "call_id": "read", "output": requirements},
    ]
    logs = capsys.readouterr().out
    assert "get_task_context: success" in logs and "get_task_context: failed" in logs
    assert "Marker" not in logs and "opaque-state" not in logs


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


@pytest.mark.parametrize("agent, model", [
    ("Developer", "gpt-6.2-sol"), ("Approver", "gpt-6.2-sol"), ("Planner", "gpt-6-luna"),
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
    answers = [ALLOW, "unclear", "1. Plan", as_reply(GOOD), ALLOW, CHANGES + " private feedback",
               as_reply(GOOD), ALLOW, APPROVE]
    foundry.client.responses.create.side_effect = [response((None, text)) for text in answers]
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
    foundry.client.responses.create.side_effect = error(f"{account_id} was refused")
    monkeypatch.setattr("sys.argv", ["orchestrator.py", "Add add"])
    with pytest.raises(SystemExit) as stopped:
        orchestrator.main()
    assert str(stopped.value) == "\nAZURE ERROR: [id hidden] was refused"


def test_tests_cannot_see_the_callers_settings(monkeypatch):
    monkeypatch.setenv("FACTORY_SECRET", "hidden")
    passed, output = checks.run_tests({
        "product/tests/test_env.py": "import os\n\n\ndef test_env():\n    assert 'FACTORY_SECRET' not in os.environ\n",
    })
    assert passed, output


def test_a_change_without_tests_fails():
    assert not checks.run_tests({SRC: GOOD[SRC]})[0]
