import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from checks import Problem
from task_review import READ, SUBMIT, decide

ASSIGNMENT = "GoalMarker\nAC-01: RuleMarker"
APPROVE = '{"decision":"APPROVE","failed":[]}'


def turn(name, arguments, *extra, status="completed", call_status="completed"):
    call = SimpleNamespace(type="function_call", name=name, call_id=name, arguments=arguments, status=call_status)
    return SimpleNamespace(status=status, output=[SimpleNamespace(type="reasoning"), call, *extra])


@pytest.mark.parametrize("bad", [
    turn(SUBMIT, APPROVE), turn(READ, '{"task":"T01"}'), turn(READ, "{}", status="incomplete"),
    turn(READ, "{}", call_status="in_progress"), turn(READ, "{}", SimpleNamespace(type="message")),
    turn(READ, "{}", turn(SUBMIT, APPROVE).output[-1]),
])
def test_no_context_on_invalid_or_premature_call_even_after_success(bad, capsys):
    ask = Mock(side_effect=[turn(READ, "{}"), turn(SUBMIT, APPROVE), bad])
    assert decide(ask, "Review", ASSIGNMENT)[0]
    with pytest.raises(Problem):
        decide(ask, "Review", ASSIGNMENT)
    assert ask.call_count == 3 and "Marker" not in str(ask.call_args)
    assert "get_task_context: failed" in capsys.readouterr().out


@pytest.mark.parametrize("bad", [
    turn(READ, "{}"), turn(SUBMIT, APPROVE, status="incomplete"), turn(SUBMIT, APPROVE, call_status=None),
    turn(SUBMIT, APPROVE, SimpleNamespace(type="message", text="**DECISION: CHANGES**")),
    turn(SUBMIT, APPROVE, SimpleNamespace(type="refusal")), turn(SUBMIT, APPROVE, turn(SUBMIT, APPROVE).output[-1]),
    turn(SUBMIT, '{"decision":"CHANGES","decision":"APPROVE","failed":[]}'),
    turn(SUBMIT, '{"decision":"APPROVE","failed":["AC-01"]}'),
    turn(SUBMIT, '{"decision":"CHANGES","failed":["AC-01","AC-01"]}'),
    turn(SUBMIT, '{"decision":"CHANGES","failed":["AC-99"]}'),
    turn(SUBMIT, '{"decision":"APPROVE","failed":[],"private":"GoalMarker"}'), turn(SUBMIT, "not JSON"),
])
def test_no_second_chance_or_private_text_on_invalid_decision(bad, capsys):
    ask = Mock(side_effect=[turn(READ, "{}"), bad])
    with pytest.raises(Problem) as stopped:
        decide(ask, "Review", ASSIGNMENT)
    assert ask.call_count == 2
    logs = capsys.readouterr().out
    assert "submit_task_review: failed" in logs and "Marker" not in logs + str(stopped.value)


def test_general_changes_block_approval_and_keep_reasoning_in_continuation():
    read = turn(READ, "{}")
    ask = Mock(side_effect=[read, turn(SUBMIT, '{"decision":"CHANGES","failed":[]}')])
    assert decide(ask, "Review", ASSIGNMENT) == (False, "Tracked task: CHANGES")
    assert ask.call_args.args[1][1] is read.output[0]


WRONG = {"id": "AC-01", "reason": "INCORRECT", "area": "output"}


def test_separate_hints_for_behavior_and_test_coverage(capsys):
    args = {"decision": "CHANGES", "failed": [WRONG, {"id": "AC-02", "area": "checks", "reason": "TESTS"}]}
    ask = Mock(side_effect=[turn(READ, "{}"), turn(SUBMIT, json.dumps(args))])
    approved, report = decide(ask, "Review", ASSIGNMENT + "\nAC-02: OtherMarker")
    assert not approved and ask.call_count == 2
    assert "CHANGES (AC-01, AC-02)" in report and "AC-01 (output): Correct the behavior" in report
    assert "AC-02 (checks): Add a test" in report and "Marker" not in report + capsys.readouterr().out


@pytest.mark.parametrize("decision,failed", [
    ("APPROVE", [WRONG]), ("CHANGES", [WRONG, dict(WRONG, reason="MISSING")]),
    ("CHANGES", [dict(WRONG, id="AC-02")]), ("CHANGES", [dict(WRONG, reason="PrivateTrace")]),
    ("CHANGES", [dict(WRONG, area="PrivateTrace")]), ("CHANGES", [dict(WRONG, extra="PrivateTrace")]),
    ("CHANGES", [{"id": "AC-01", "area": "output"}]),
])
def test_invalid_structured_findings_block_without_echo_or_retry(decision, failed, capsys):
    ask = Mock(side_effect=[turn(READ, "{}"), turn(SUBMIT, json.dumps(dict(decision=decision, failed=failed)))])
    with pytest.raises(Problem) as stopped:
        decide(ask, "Review", ASSIGNMENT)
    assert ask.call_count == 2 and "PrivateTrace" not in str(stopped.value) + str(capsys.readouterr())
