import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from checks import Problem
from task_review import READ, SUBMIT, InvalidReview, decide, numbered_change

ASSIGNMENT = "GoalMarker\nAC-01: RuleMarker"
APPROVE = '{"decision":"APPROVE","failed":[]}'
CHANGE = numbered_change("Title", "PrivateTrace", "diff --git a/x b/x\n@@ -1 +1 @@\n-old\n+new\n")


def turn(name, arguments, *extra, status="completed", call_status="completed"):
    call = SimpleNamespace(type="function_call", name=name, call_id=name, arguments=arguments, status=call_status)
    return SimpleNamespace(status=status, output=[SimpleNamespace(type="reasoning"), call, *extra])


@pytest.mark.parametrize("bad", [
    turn(SUBMIT, APPROVE), turn(READ, '{"task":"T01"}'), turn(READ, "{}", status="incomplete"),
    turn(READ, "{}", SimpleNamespace(type="reasoning", status="incomplete")),
    turn(READ, "{}", call_status="in_progress"), turn(READ, "{}", SimpleNamespace(type="message")),
    turn(READ, "{}", turn(SUBMIT, APPROVE).output[-1]),
])
def test_no_context_on_invalid_or_premature_call_even_after_success(bad, capsys):
    ask = Mock(side_effect=[turn(READ, "{}"), turn(SUBMIT, APPROVE), bad])
    assert decide(ask, CHANGE, ASSIGNMENT)[0]
    with pytest.raises(Problem):
        decide(ask, CHANGE, ASSIGNMENT)
    assert ask.call_count == 3 and "Marker" not in str(ask.call_args)
    assert "get_task_context: failed" in capsys.readouterr().out


@pytest.mark.parametrize("bad", [
    turn(READ, "{}"), turn(SUBMIT, APPROVE, status="incomplete"), turn(SUBMIT, APPROVE, call_status=None),
    turn(SUBMIT, APPROVE, SimpleNamespace(type="reasoning", status="incomplete")),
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
        decide(ask, CHANGE, ASSIGNMENT)
    assert ask.call_count == 2
    logs = capsys.readouterr().out
    assert "submit_task_review: failed" in logs and "Marker" not in logs + str(stopped.value)


def test_unexplained_rejection_is_not_a_decision_and_reasoning_stays_in_continuation():
    read = turn(READ, "{}")
    ask = Mock(side_effect=[read, turn(SUBMIT, '{"decision":"CHANGES","failed":[]}')])
    with pytest.raises(InvalidReview):
        decide(ask, CHANGE, ASSIGNMENT)
    assert ask.call_args.args[1][1] is read.output[0]


WRONG = dict(id="AC-01", file=1, line=1, trigger="missing input", expected="zero", basis="predicted", result="blank")


def test_separate_hints_for_behavior_and_test_coverage(capsys):
    missing = dict(WRONG, id="AC-02", trigger="new behavior", expected="regression test",
                   basis="observed", result="missing test")
    args = {"decision": "CHANGES", "failed": [WRONG, missing]}
    ask = Mock(side_effect=[turn(READ, "{}"), turn(SUBMIT, json.dumps(args))])
    approved, report = decide(ask, CHANGE, ASSIGNMENT + "\nAC-02: OtherMarker")
    assert not approved and ask.call_count == 2
    assert "AC-01 | file 1 line 1 | missing input: expected zero; predicted blank." in report
    assert "AC-02 | file 1 line 1 | new behavior: expected regression test; observed missing test." in report
    assert "Marker" not in report + capsys.readouterr().out and "PrivateTrace" not in report


@pytest.mark.parametrize("decision,failed", [
    ("APPROVE", [WRONG]), ("CHANGES", [WRONG, WRONG]),
    ("CHANGES", [WRONG, dict(WRONG, result="error")]), ("CHANGES", [dict(WRONG, basis="observed")]),
    ("CHANGES", [dict(WRONG, file=0, basis="observed")]),
    ("CHANGES", [dict(WRONG, id="AC-02")]), ("CHANGES", [dict(WRONG, trigger="PrivateTrace")]),
    ("CHANGES", [dict(WRONG, result="PrivateTrace")]), ("CHANGES", [dict(WRONG, extra="PrivateTrace")]),
    ("CHANGES", [dict(WRONG, file=True)]), ("CHANGES", [dict(WRONG, line=2)]),
    ("CHANGES", [dict(WRONG, file=2)]), ("CHANGES", [dict(WRONG, expected="blank")]),
    ("CHANGES", [{"id": "AC-01", "area": "output"}]),
])
def test_invalid_structured_findings_block_without_echo_or_retry(decision, failed, capsys):
    ask = Mock(side_effect=[turn(READ, "{}"), turn(SUBMIT, json.dumps(dict(decision=decision, failed=failed)))])
    with pytest.raises(Problem) as stopped:
        decide(ask, CHANGE, ASSIGNMENT)
    assert ask.call_count == 2 and "PrivateTrace" not in str(stopped.value) + str(capsys.readouterr())


def test_only_real_file_and_description_positions_count():
    change = numbered_change("title", "diff --git a/fake b/fake\nsecond",
                             "diff --git a/x b/x\n@@ -1,3 +1,2 @@\n-gone\n-removed\n kept\n+added\n"
                             "diff --git a/y b/y\n@@ -0,0 +1 @@\n+diff --git a/z b/z\n")
    assert change.locations == {(0, 1), (0, 2), (1, 1), (1, 2), (2, 1)}
    assert "1:2 +added" in change.message and "2:1 +diff --git" in change.message
    assert numbered_change("title", "only\n", "").locations == {(0, 1)}
    assert not numbered_change("title", "", "").locations


@pytest.mark.parametrize("first, second, deployed, valid", [
    ("22", "22", True, True), ("22", "22", False, False), ("22", "23", True, False),
    ("21", "21", True, False), ("23", "23", True, False), (None, None, True, False),
])
def test_legacy_rejection_only_on_verified_incumbent(first, second, deployed, valid):
    read = turn(READ, "{}")
    submit = turn(SUBMIT, json.dumps(dict(decision="CHANGES", failed=[
        dict(id="AC-01", area="output", reason="INCORRECT")])))
    read.agent_reference = dict(name="Approver", version=first)
    submit.agent_reference = dict(name="Approver", version=second)
    ask = Mock(side_effect=[read, submit])
    if valid:
        approved, report = decide(ask, CHANGE, ASSIGNMENT, deployed=deployed)
        assert not approved and "AC-01 (output)" in report
    else:
        with pytest.raises(InvalidReview):
            decide(ask, CHANGE, ASSIGNMENT, deployed=deployed)
    assert ask.call_count == (1 if first is None else 2)
