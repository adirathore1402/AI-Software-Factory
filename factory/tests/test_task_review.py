import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from checks import Problem
from review_findings import Evidence
from task_review import READ, SUBMIT, decide

ASSIGNMENT = "GoalMarker\nAC-01: RuleMarker"
APPROVE = '{"decision":"APPROVE","failed":[]}'
CHANGE = Evidence.proposal("Request", {"file": "return value"})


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
    assert decide(ask, CHANGE, ASSIGNMENT)[0]
    with pytest.raises(Problem):
        decide(ask, CHANGE, ASSIGNMENT)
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
        decide(ask, CHANGE, ASSIGNMENT)
    assert ask.call_count == 2
    logs = capsys.readouterr().out
    assert "submit_task_review: failed" in logs and "Marker" not in logs + str(stopped.value)


def test_empty_rejection_is_a_review_error_and_keeps_reasoning_in_continuation():
    read = turn(READ, "{}")
    ask = Mock(side_effect=[read, turn(SUBMIT, '{"decision":"CHANGES","failed":[]}')])
    with pytest.raises(Problem):
        decide(ask, CHANGE, ASSIGNMENT)
    assert ask.call_args.args[1][1] is read.output[0]


WRONG = dict(id="AC-01", severity="Medium", cause="early return", locations=[dict(file=1, line=1)],
             situation="missing input", expected="zero", predicted="blank", impact="incorrect output")


def test_separate_hints_for_behavior_and_test_coverage(capsys):
    weak = dict(WRONG, id="AC-02", cause="weak test", severity="High", impact="undetected regression")
    args = {"decision": "CHANGES", "failed": [WRONG, weak]}
    ask = Mock(side_effect=[turn(READ, "{}"), turn(SUBMIT, json.dumps(args))])
    approved, report = decide(ask, CHANGE, ASSIGNMENT + "\nAC-02: OtherMarker")
    assert not approved and ask.call_count == 2
    assert report.startswith("CHANGES: 2 blockers") and "2. [Medium] AC-01" in report
    assert "1. [High] AC-02" in report and "Add an assertion that rejects blank" in report
    assert "checks would allow blank instead of zero" in report
    assert "Marker" not in report + capsys.readouterr().out


@pytest.mark.parametrize("decision,failed", [
    ("APPROVE", [WRONG]), ("CHANGES", [WRONG, WRONG]),
    ("CHANGES", [dict(WRONG, id="AC-02")]), ("CHANGES", [dict(WRONG, cause="PrivateTrace")]),
    ("CHANGES", [dict(WRONG, expected="PrivateTrace")]), ("CHANGES", [dict(WRONG, extra="PrivateTrace")]),
    ("CHANGES", [{"id": "AC-01", "area": "output"}]),
    ("CHANGES", [dict(WRONG, locations=[dict(file=0, line=1)])]),
    ("CHANGES", [dict(WRONG, cause="missing result")]),
    ("CHANGES", [dict(WRONG, locations=[])]),
    ("CHANGES", [dict(WRONG, cause="missing behavior")]),
    ("CHANGES", [dict(WRONG, id="description accuracy")]),
    ("CHANGES", [dict(WRONG, situation="missing evidence")]),
    ("CHANGES", [WRONG, dict(WRONG, predicted="success")]),
])
def test_invalid_structured_findings_block_without_echo_or_retry(decision, failed, capsys):
    ask = Mock(side_effect=[turn(READ, "{}"), turn(SUBMIT, json.dumps(dict(decision=decision, failed=failed)))])
    with pytest.raises(Problem) as stopped:
        decide(ask, CHANGE, ASSIGNMENT)
    assert ask.call_count == 2 and "PrivateTrace" not in str(stopped.value) + str(capsys.readouterr())


def test_tracked_comment_uses_verified_locations_and_points_to_missing_result():
    import review_pr

    diff = ("diff --git a/a b/a\n+++ b/a\n@@ -1 +1 @@\n+first\n"
            "diff --git a/private.py b/private.py\n+++ b/private.py\n@@ -14 +14 @@\n+return ''\n")
    evidence = Evidence.change("Title", "- AC-03: checked the report", diff)
    assignment = "AC-02: zero\nAC-03: evidence"
    failed = [dict(WRONG, id="AC-02", locations=[dict(file=2, line=14)]),
              dict(WRONG, id="AC-03", cause="missing result", situation="missing evidence",
                   expected="a reported result", predicted="no result", impact="unverified result",
                   locations=[dict(file=0, line=1)])]
    ask = Mock(side_effect=[turn(READ, "{}"), turn(SUBMIT, json.dumps(dict(decision="CHANGES", failed=failed)))])
    approved, report = decide(ask, evidence, assignment)
    comment = review_pr.as_comment(approved, report, "a" * 40)
    for phrase in ("AC-02 | file 2 line 14", "expected zero; predicted blank", "The early return skips",
                   "Impact: incorrect output. Fix: Return zero in that branch.",
                   "Verify zero for missing input", "AC-03 | PR description line 1", "What did it return?",
                   "File numbers start at 1"):
        assert phrase in comment
    assert "private.py" not in comment and "return ''" not in comment and "checked the report" not in comment
    assert review_pr.with_prior_findings(assignment, comment).endswith(
        "recheck: AC-02 (missing input, early return); AC-03 (missing evidence, missing result)")


@pytest.mark.parametrize("line", [1, 2, 4])
def test_missing_result_needs_visible_matching_entry(line):
    change = Evidence.change("", "<!--\n- AC-01: hidden\n-->\n- AC-02: other\n- AC-01: visible", "")
    item = dict(WRONG, cause="missing result", situation="missing evidence", impact="unverified result",
                expected="a reported result", predicted="no result", locations=[dict(file=0, line=line)])
    ask = Mock(side_effect=[turn(READ, "{}"), turn(SUBMIT, json.dumps(dict(decision="CHANGES", failed=[item])))])
    with pytest.raises(Problem):
        decide(ask, change, ASSIGNMENT)


def test_missing_work_cites_the_assignment_without_inventing_a_location():
    missing = dict(WRONG, cause="missing behavior", locations=[])
    ask = Mock(side_effect=[turn(READ, "{}"), turn(SUBMIT, json.dumps(dict(decision="CHANGES", failed=[missing])))])
    _, text = decide(ask, CHANGE, ASSIGNMENT)
    assert "AC-01 | assigned requirement" in text and "Verify zero for missing input" in text
    assert "file 1" not in text


def test_grouped_general_finding_moves_then_clears():
    import review_pr

    def review(change, failed, previous=""):
        context = review_pr.with_prior_findings(ASSIGNMENT, previous)
        if previous:
            assert context.endswith("recheck: general: reliability (missing input, early return)")
            assert "file 1" not in context
        result = dict(decision="CHANGES" if failed else "APPROVE", failed=failed)
        ask = Mock(side_effect=[turn(READ, "{}"), turn(SUBMIT, json.dumps(result))])
        approved, text = decide(ask, change, context)
        return review_pr.as_comment(approved, text, "b" * 40)

    change = Evidence.change("", "", "diff --git a/x b/x\n@@ -1 +1,2 @@\n-old\n+first\n+second")
    item = dict(WRONG, id="reliability", locations=[dict(file=1, line=1), dict(file=1, line=2)])
    prior = review(change, [dict(item, locations=item["locations"][:1]),
                            dict(item, locations=item["locations"][1:], severity="High")])
    assert "1. [High]" in prior
    assert "CHANGES: 1 blocker" in prior and "general: reliability | file 1 line 1, file 1 line 2" in prior
    for bad in ("file 0 line 1", "ignored", "file 1 line 0"):
        assert review_pr.with_prior_findings(ASSIGNMENT, prior.replace("file 1 line 1", bad)) == ASSIGNMENT
    moved = Evidence.change("", "", "diff --git a/x b/x\n@@ -1 +7 @@\n-first\n+second")
    with pytest.raises(Problem):
        review(moved, [item], prior)
    current = review(moved, [dict(item, locations=[dict(file=1, line=7)])], prior)
    assert "file 1 line 7" in current and "file 1 line 1" not in current
    assert "APPROVE: 0 blockers" in review(Evidence.proposal("", {"x": "fixed"}), [], current)
