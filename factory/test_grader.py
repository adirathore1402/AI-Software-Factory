from unittest.mock import Mock

import pytest

import checks
import grader

SRC = "product/src/calculator.py"
TEST = "product/tests/test_calculator.py"
BASE = {SRC: "def add(a, b): return a + b\n", TEST: "from calculator import add\ndef test_add(): assert add(1, 2) == 3"}
CLAMP = """
def clamp(value, lower, upper):
    if lower > upper:
        raise ValueError
    return max(lower, min(upper, value))
"""


@pytest.mark.parametrize("source, held_out, regression", [
    (BASE[SRC] + CLAMP, True, True),
    (BASE[SRC], False, True),
    (BASE[SRC] + CLAMP.replace("max(lower, min(upper, value))", "value"), False, True),
    (BASE[SRC] + CLAMP.replace("raise ValueError", "return lower"), False, True),
    ("def add(a, b): return a - b\n" + CLAMP, True, False),
])
def test_trusted_examples_are_scored_independently(monkeypatch, source, held_out, regression):
    # Use only these fixed test fixtures in the local pytest subprocess.
    def trusted_fixture(files):
        with monkeypatch.context() as env:
            env.delenv("TEST_IMAGE")
            return checks.run_tests(files)

    monkeypatch.setenv("TEST_IMAGE", "fixture")
    monkeypatch.setattr(grader, "run_tests", trusted_fixture)
    changes = {SRC: source, TEST: "def test_fake(): pass", "product/tests/test_extra.py": "assert False"}
    before = BASE.copy(), changes.copy()
    assert grader.grade(BASE, changes) == {"held_out": held_out, "regression": regression}
    assert before == (BASE, changes)


def test_suite_isolation_and_sanitized_output(monkeypatch, capsys):
    monkeypatch.setenv("TEST_IMAGE", "fixture")
    runner = Mock(side_effect=[(False, "private result"), (True, "private result")])
    monkeypatch.setattr(grader, "run_tests", runner)
    new = {"product/src/helper.py": "x = 1"}
    result = grader.grade(BASE, {**new, TEST: "private", "product/tests/test_extra.py": "private"})
    assert result == {"held_out": False, "regression": True}
    first, second = runner.call_args_list
    assert first.args[0] == {**new, SRC: BASE[SRC], "product/tests/test_acceptance.py": grader.ACCEPTANCE}
    assert second.args[0] == BASE | new
    assert capsys.readouterr() == ("", "")


def test_missing_inputs_never_launch_tests(monkeypatch):
    runner = Mock()
    monkeypatch.setattr(grader, "run_tests", runner)
    monkeypatch.delenv("TEST_IMAGE", raising=False)
    with pytest.raises(RuntimeError):
        grader.grade(BASE, {})
    monkeypatch.setenv("TEST_IMAGE", "  ")
    with pytest.raises(RuntimeError):
        grader.grade(BASE, {})
    monkeypatch.setenv("TEST_IMAGE", "fixture")
    for files in ({TEST: BASE[TEST]}, {SRC: BASE[SRC]}, {**BASE, TEST: ""}):
        with pytest.raises(ValueError):
            grader.grade(files, {})
    runner.assert_not_called()


def test_startup_error_is_not_a_grade(monkeypatch):
    monkeypatch.setenv("TEST_IMAGE", "fixture")
    monkeypatch.setattr(grader, "run_tests", Mock(side_effect=[(True, ""), RuntimeError("private")]))
    with pytest.raises(RuntimeError, match="^Grading container unavailable$"):
        grader.grade(BASE, {})
