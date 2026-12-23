import json
import subprocess
from unittest.mock import Mock

import pytest
from azure.core.exceptions import AzureError
from openai.types.responses import ResponseUsage
from openai.types.responses.response_usage import InputTokensDetails

import pilot
from test_orchestrator import ALLOW, APPROVE, BLOCK, GOOD, SRC, TEST, as_reply, foundry, response

CHANGE = {
    SRC: GOOD[SRC] + "\ndef clamp(value, lower, upper): return value\n",
    TEST: "from calculator import clamp\ndef test_range(): assert clamp(1, 0, 2) == 1\n",
}
REPLY = as_reply(CHANGE)


def answer(text, inputs=90, writes=0):
    item = response((None, text))
    item.model = "gpt-6-luna"
    item.usage = ResponseUsage.construct(
        input_tokens=inputs, output_tokens=10, total_tokens=inputs + 10,
        input_tokens_details=InputTokensDetails(cached_tokens=0, cache_write_tokens=writes),
    )
    return item


@pytest.fixture
def run(monkeypatch, foundry):
    monkeypatch.setattr("sys.argv", ["pilot.py"])
    monkeypatch.setenv("TEST_IMAGE", "fixture")
    monkeypatch.setattr(pilot, "snapshot", lambda root: ("a" * 40, GOOD))
    tests = Mock(return_value=(True, "private output"))
    monkeypatch.setattr(pilot.checks, "run_tests", tests)
    monkeypatch.setattr(pilot.orchestrator, "run_tests", tests)
    monkeypatch.setattr(pilot.grader, "grade", Mock(return_value={"held_out": False, "regression": True}))

    def invoke(*answers):
        foundry.client.responses.create.side_effect = list(answers)
        pilot.main()

    return invoke


def test_paired_delivery_and_grading(run, foundry, capsys):
    run(answer(ALLOW), answer(REPLY), answer(ALLOW, writes=2),
        *map(answer, [ALLOW, "1. Plan", REPLY, ALLOW, APPROVE]))
    out, err = capsys.readouterr()
    assert not err and "private" not in out and "return value" not in out
    data = json.loads(out)
    pair, = data["batch"]["tasks"]
    assert data["scorecard"] == pilot.scorecard.report(data["batch"])
    assert pair["single"]["tokens"] == 300 and pair["single"]["short_nusd"] is None
    assert pair["team"]["tokens"] == 500 and pair["team"]["short_nusd"] == 70000
    assert pair["team"]["long_nusd"] == 127500
    for strategy in ("single", "team"):
        assert pair[strategy]["completed"] and not pair[strategy]["held_out"] and pair[strategy]["regression"]
    messages = [call.kwargs["input"] for call in foundry.client.responses.create.call_args_list]
    assert len(messages) == 8
    for index in (1, 5):
        assert all(text in messages[index] for text in (*GOOD.values(), pilot.grader.REQUEST))
    assert all(pilot.grader.ACCEPTANCE not in message for message in messages)
    assert pilot.grader.grade.call_count == 2
    for call in pilot.grader.grade.call_args_list:
        assert call.args == (GOOD, CHANGE)


def test_assignment_and_qualified_call_reach_grading(run, capsys):
    assigned = {**CHANGE, TEST: "from calculator import clamp\ndef test_range():\n"
                                "    result = clamp(1, 0, 2)\n    assert result == 1\n"}
    qualified = {**CHANGE, TEST: "import calculator\ndef test_range(): assert calculator.clamp(1, 0, 2) == 1\n"}
    run(*map(answer, [ALLOW, as_reply(assigned), ALLOW, ALLOW, "1. Plan", as_reply(qualified), ALLOW, APPROVE]))
    pair = json.loads(capsys.readouterr().out)["batch"]["tasks"][0]
    assert pair["single"]["completed"] and pair["team"]["completed"]
    assert pilot.grader.grade.call_count == 2
    assert not pilot.delivered({**GOOD, TEST: assigned[TEST]}, assigned)


def test_invalid_test_syntax_does_not_abort_pair(run, capsys):
    malformed = {**CHANGE, TEST: "def test_invalid(:"}
    assert not pilot.tests_clamp(malformed[TEST])
    run(*map(answer, [ALLOW, as_reply(malformed), ALLOW, "1. Plan", REPLY, ALLOW, APPROVE]))
    pair = json.loads(capsys.readouterr().out)["batch"]["tasks"][0]
    assert not pair["single"]["completed"] and pair["team"]["completed"]
    pilot.grader.grade.assert_called_once_with(GOOD, CHANGE)


def test_threshold_and_refusal_are_scored(run, capsys, monkeypatch):
    monkeypatch.setattr(pilot, "monotonic_ns", Mock(side_effect=[0, 35_800_000, 40_000_000, 44_000_000]))
    run(answer(ALLOW, inputs=49990), answer(BLOCK))
    pair = json.loads(capsys.readouterr().out)["batch"]["tasks"][0]
    assert pair["single"]["duration_ms"] == 35 and pair["single"]["tokens"] == 50000
    assert pair["team"]["duration_ms"] == 4 and pair["team"]["tokens"] == 100
    assert not pair["single"]["completed"] and not pair["team"]["completed"]
    pilot.grader.grade.assert_not_called()


def test_eighth_call_and_retry_limit(run, capsys):
    run(answer(BLOCK), *map(answer, [ALLOW, "1. Plan", REPLY, ALLOW, "DECISION: CHANGES",
                                     REPLY, ALLOW, "DECISION: CHANGES"]))
    team = json.loads(capsys.readouterr().out)["batch"]["tasks"][0]["team"]
    assert team["tokens"] == 800 and team["retries"] == 1 and not team["completed"]
    pilot.grader.grade.assert_not_called()


def test_final_call_over_budget_keeps_delivery(run, capsys):
    run(answer(ALLOW), answer(REPLY), answer(ALLOW, inputs=49791), answer(BLOCK))
    report = json.loads(capsys.readouterr().out)["scorecard"]["single"]
    assert report["total_tokens"] == 50001 and report["over_budget"] == report["completed"] == 1
    assert report["succeeded"] == 0


@pytest.mark.parametrize("changes", [
    {SRC: CHANGE[SRC]}, {TEST: CHANGE[TEST]}, {"product/src/notes.py": CHANGE[TEST]},
    {SRC: CHANGE[SRC], TEST: "def test_nothing(): pass # clamp(1, 2, 3)"},
    {SRC: CHANGE[SRC], TEST: "def test_empty():\n    def helper(): assert clamp(1, 0, 2) == 1"},
    {SRC: CHANGE[SRC], TEST: "def test_empty():\n    helper = lambda: clamp(1, 0, 2)"},
])
def test_incomplete_proposals_are_not_graded(run, capsys, changes):
    run(answer(ALLOW), answer(as_reply(changes)), answer(BLOCK))
    assert not json.loads(capsys.readouterr().out)["batch"]["tasks"][0]["single"]["completed"]
    pilot.grader.grade.assert_not_called()


@pytest.mark.parametrize("failure", ["missing_image", "input_tokens", "output_tokens", "transport", "grader"])
def test_no_partial_measurements(run, capsys, monkeypatch, failure):
    answers = [answer(ALLOW), answer(REPLY), answer(ALLOW)]
    if failure == "missing_image":
        monkeypatch.delenv("TEST_IMAGE")
    if failure in ("input_tokens", "output_tokens"):
        setattr(answers[0].usage, failure, None)
    if failure == "transport":
        answers[1] = AzureError("private endpoint")
    if failure == "grader":
        pilot.grader.grade.side_effect = RuntimeError("private details")
    with pytest.raises(SystemExit, match="^Evaluation unavailable$"):
        run(*answers)
    assert capsys.readouterr() == ("", "")


def test_snapshot_excludes_dirty_and_untracked_files(tmp_path):
    def git(*args):
        return subprocess.check_output(["git", "--no-pager", *args], cwd=tmp_path, text=True).strip()

    git("init", "-q")
    for path, text in GOOD.items():
        (tmp_path / path).parent.mkdir(parents=True)
        (tmp_path / path).write_text(text, encoding="utf-8", newline="\n")
    git("-c", "core.autocrlf=false", "add", "product")
    git("-c", "user.name=fixture", "-c", "user.email=fixture@example.com",
        "-c", "commit.gpgSign=false", "commit", "-qm", "fixture", "-m",
        "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>")
    (tmp_path / SRC).write_text("staged")
    git("add", SRC)
    (tmp_path / SRC).write_text("dirty")
    (tmp_path / "product/tests/test_new.py").write_text("untracked")
    assert pilot.snapshot(tmp_path) == (git("rev-parse", "HEAD"), GOOD)
    assert (tmp_path / SRC).read_text() == "dirty"
