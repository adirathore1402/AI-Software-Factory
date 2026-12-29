from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import specs
from checks import Problem
from review_findings import InvalidReview
from review_replies import operation, spec


@pytest.mark.parametrize("fault", [
    "missing", "incomplete", "incomplete_call", "repeated", "prose", "refusal", "unexpected", "empty_id",
    '{"result":"private","result":"APPROVE"}', '{"result":"APPROVE","private":0}', '{}', '[]', 'private',
])
def test_invalid_validator_submission_stops_once_without_echoing(fault, capsys):
    call = SimpleNamespace(type="function_call", name="submit_spec_review", call_id="one",
                           arguments='{"result":"APPROVE","findings":[]}', status="completed")
    reply = SimpleNamespace(status="completed", output=[call])
    if fault == "missing":
        reply.output.clear()
    elif fault == "incomplete":
        reply.status = "incomplete"
    elif fault == "incomplete_call":
        call.status = "in_progress"
    elif fault == "repeated":
        reply.output.append(call)
    elif fault in ("prose", "refusal"):
        reply.output.append(SimpleNamespace(type="message", content=[dict(type=fault, text="private")]))
    elif fault == "unexpected":
        call.name = "github_read"
    elif fault == "empty_id":
        call.call_id = ""
    else:
        call.arguments = fault
    ask = Mock(return_value=reply)
    with pytest.raises(Problem, match="invalid decision") as stopped:
        specs.validate(ask, "spec")
    ask.assert_called_once_with("Spec-Validator", "1: spec")
    assert "private" not in str(stopped.value) + str(capsys.readouterr())


@pytest.mark.parametrize("reply", [
    operation(specs.SUBMIT, result="APPROVE"), operation(specs.SUBMIT, result="COVERAGE", findings=[]),
    spec("CONTRADICTION", [(4, "initial"), (7, "final")]),
    spec("CONTRADICTION", [(4, "initial"), (4, "initial")], situation="A changes to B"),
    spec("CONTRADICTION", [(4, "version"), (7, "version")], situation="A changes to B"),
    spec("CONTRADICTION", [(4, "initial"), (7, "invented")], situation="A changes to B"),
    spec("CONTRADICTION", [(4, "initial"), (8, "final")], situation="A changes to B"),
    spec("COVERAGE", [(3, "Product ask")]), spec("COVERAGE", [(4, "init")]),
    spec("COVERAGE", [(4, "")]), spec("COVERAGE", [(5, "initial")]),
])
def test_unproven_spec_decision_is_an_error(reply):
    text = "# SPEC-001-r1\n\n## Product ask\nShow the initial version.\n\n## Acceptance criteria\n- Show the final version."
    with pytest.raises(InvalidReview):
        specs.decision(reply, text)


def test_one_line_may_support_a_finding_with_different_phrases():
    text = "# SPEC-001-r1\n\n## Product ask\nShow it once, then hide it.\n\n## Acceptance criteria\n- Never hide it."
    places = [(4, "Show it once"), (4, "hide it"), (7, "Never hide it")]
    result, report = specs.decision(spec("CONTRADICTION", places, situation="After the first view"), text)
    assert result == "CONTRADICTION" and "Product ask line 4 `Show it once` and `hide it`, " in report
    with pytest.raises(InvalidReview):
        specs.decision(spec("CONTRADICTION", places[:2], situation="After the first view"), text)
    with pytest.raises(InvalidReview):
        specs.decision(spec("CONTRADICTION", [*places, places[0]], situation="After the first view"), text)


def test_spec_report_orders_findings_and_quotes_only_safe_statements():
    text = ("# SPEC-001-r1\n\n## Product ask\nShow the report and its cost.\n\n## Acceptance criteria\n"
            "- Ask Dana Example for access.\n- Dana signs every report.")
    missing = dict(reason="COVERAGE", subject="value", severity="Medium", situation="",
                   locations=[dict(line=4, quote="its cost")])
    named = dict(missing, subject="permission", severity="Low", locations=[dict(line=8, quote="Dana signs")])
    unsafe = dict(reason="SAFETY", subject="privacy", severity="High", situation="",
                  locations=[dict(line=7, quote="")])
    reply = operation(specs.SUBMIT, result="SAFETY", findings=[missing, named, unsafe])
    result, report = specs.decision(reply, text)
    assert result == "SAFETY" and report.startswith(
        "CHANGES: 3 blockers\n\n1. [High] SAFETY (privacy) | Acceptance criteria line 7 "
        "(excerpt withheld: contains personal or private information). ")
    assert "must stay private" in report and "Fix: Remove it" in report
    assert "2. [Medium] COVERAGE (value) | Product ask line 4 `its cost`. " in report
    assert "What observable result would show success?" in report
    assert "Acceptance criteria line 8 (excerpt withheld: may contain private information)" in report
    assert "Dana" not in report and "Show the report" not in report
    for result, items in (("APPROVE", [unsafe]), ("COVERAGE", [missing, unsafe]), ("SAFETY", [unsafe, unsafe])):
        with pytest.raises(InvalidReview):
            specs.decision(operation(specs.SUBMIT, result=result, findings=items), text)


@pytest.mark.parametrize("statement, quote, shown", [
    ("Tell @octocat about #12 and <b>[docs](x)</b>.", "@octocat about #12 and <b>[docs](x)</b>",
     "`@octocat about #12 and <b>[docs](x)</b>`"),
    ("Start at `count > 10` only.", "`count > 10`", "`` `count > 10` ``"),
    ("Start at `count > 10` only.", "Start at `count > 10` only", "``Start at `count > 10` only``"),
    ("Mail owner@" + "example.invalid the report.", "the report", "(excerpt withheld: contains an email address)"),
    ("Print the Traceback for the report.", "the report", "(excerpt withheld: may contain private information)"),
    ("Read data.azure" + "websites.net daily.", "daily", "(excerpt withheld: may contain private information)"),
])
def test_excerpts_are_literal_or_withheld_with_a_reason(statement, quote, shown):
    text = f"# SPEC-001-r1\n\n## Product ask\n{statement}\n\n## Acceptance criteria\n- Show it."
    _, report = specs.decision(spec("COVERAGE", [(4, quote)]), text)
    assert f"| Product ask line 4 {shown}. There is no pass condition" in report


def test_secret_in_a_spec_is_located_without_being_repeated():
    text = PLAIN.replace("- Run on A.", "- Mail owner@" + "example.invalid. Run on A.")
    line = next(n for n, row in enumerate(text.split("\n"), 1) if "Mail" in row)
    with pytest.raises(Problem, match=f"^Tests line {line} seems to contain an email address. Remove it") as stopped:
        specs.parse(PATH, text)
    assert "owner" not in str(stopped.value)


PATH = "specs/SPEC-002-r1.md"
PLAIN = """# SPEC-002-r1

## Product ask
Show the tested version so I can repeat a test.
## Tests
- Run on A. Expect A.

- Publish B. Expect the old result to still say A.
## Acceptance criteria
- Show the tested version.
- Keep earlier results unchanged.
"""
TEXT = """# SPEC-002-r1

## Product ask
Show the tested revision to maintainers so they can reproduce a failure.
## Scope
Trace a test run.
## Non-goals
No release.
## Acceptance criteria
- AC-01: A run at A still shows A after main advances to B.
- AC-02: Without a checkout show unknown.
## Verification
Compare the trace with the checkout and run without a checkout.
## Tasks
- T01: AC-01, AC-02
"""


def test_parse_task_criteria():
    spec = specs.parse(PATH, TEXT)
    assert [spec.criteria[key] for key in spec.tasks["T01"]] == [
        "A run at A still shows A after main advances to B.", "Without a checkout show unknown.",
    ]


@pytest.mark.parametrize("change", [
    TEXT.replace("AC-02:", "AC-01:"), TEXT.replace(", AC-02", ""),
    TEXT.replace(", AC-02", ", AC-03"), TEXT + "- T01: AC-01\n",
    TEXT.replace("No release.", ""), TEXT.replace("r1", "r2"),
    TEXT.replace("No release.", "someone" + "@company.com"),
])
def test_reject_bad_spec(change):
    with pytest.raises(Problem):
        specs.parse(PATH, change)


def test_plain_revision_needs_no_task_list_or_replacement_note():
    spec = specs.parse(PATH.replace("r1", "r2"), PLAIN.replace("r1", "r2"))
    assert spec.tests == ("Run on A. Expect A.", "Publish B. Expect the old result to still say A.")
    assert spec.criteria == {"AC-01": "Show the tested version.", "AC-02": "Keep earlier results unchanged."}
    assert spec.tasks == {"T01": ["AC-01", "AC-02"]}
    many = PLAIN + "".join(f"- Result {n}\n" for n in range(3, 100))
    assert specs.parse(PATH, many).criteria["AC-99"] == "Result 99"
    with pytest.raises(Problem):
        specs.parse(PATH, many + "- One more\n")


@pytest.mark.parametrize("change", [
    PLAIN.replace("# SPEC", "  # SPEC"), PLAIN.replace("## Tests", ""), PLAIN.replace("## Tests", "## Scope\n## Tests"),
    PLAIN.replace("## Tests", "## Acceptance criteria").replace("## Acceptance criteria\n- Show", "## Tests\n- Show"),
    PLAIN.replace("repeat", "repeat\n"), PLAIN.replace("- Run on A. Expect A.", "-  "),
    PLAIN.replace("- Show", "Show"), PLAIN.replace("- Run", "  - Run"),
    PLAIN.partition("## Tests")[0] + "## Tests\n## Acceptance criteria\n- Show A.\n",
    PLAIN.partition("## Acceptance criteria")[0] + "## Acceptance criteria\n",
    PLAIN.replace("Expect A.", "someone" + "@company.com"),
])
def test_incomplete_plain_requests_stop(change):
    with pytest.raises(Problem):
        specs.parse(PATH, change)


def test_only_one_new_regular_spec_from_reviewed_head():
    def read(*args):
        return results[args]

    diff = ("git", "diff", "--name-only", "-z", "--no-renames", "base...head")
    tree = ("git", "ls-tree", "-r", "--name-only", "base", "specs/")
    mode = ("git", "ls-tree", "head", "--", PATH)
    show = ("git", "show", "head:" + PATH)
    results = {diff: PATH + "\0", tree: "", mode: "100644 blob file", show: PLAIN}
    assert specs.candidate(read, "base", "head") == PLAIN
    without_tests = PLAIN.partition("## Tests")[0] + "## Acceptance criteria" + PLAIN.partition("## Acceptance criteria")[2]
    results[show] = without_tests
    assert specs.candidate(read, "base", "head") == without_tests
    assert specs.parse(PATH, without_tests).criteria == specs.parse(PATH, PLAIN).criteria
    with pytest.raises(Problem):
        specs.submission(PATH, without_tests.partition("## Acceptance criteria")[0])
    for key, value in [(tree, PATH), (mode, "120000 blob link"), (diff, PATH + "\0app.py\0"), (show, TEXT)]:
        previous, results[key] = results[key], value
        with pytest.raises(Problem):
            specs.candidate(read, "base", "head")
        results[key] = previous
    results[diff] = "app.py\0"
    assert specs.candidate(read, "base", "head") is None
