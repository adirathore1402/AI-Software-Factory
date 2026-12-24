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
