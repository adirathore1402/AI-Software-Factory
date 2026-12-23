"""Independent checks for the calculator evaluation, never part of generation."""

import os

from checks import check_safe_to_run, check_secrets, run_tests
from project import PROJECT

REQUEST = (
    "Add clamp(value, lower, upper) in calculator.py for integers. Return the nearest boundary "
    "outside the inclusive interval and the original value inside it. Raise ValueError for "
    "inverted bounds. Preserve existing behavior and add tests."
)

ACCEPTANCE = """import pytest
from calculator import clamp


def test_clamp():
    assert clamp(-2, -4, 5) == -2
    assert clamp(-10, -4, 5) == -4
    assert clamp(10, -4, 5) == 5
    assert clamp(6, 3, 3) == 3
    with pytest.raises(ValueError):
        clamp(1, 5, 4)
"""


def grade(original, changes):
    """Run only checked source with each trusted suite, in separate containers."""
    if not os.environ.get("TEST_IMAGE", "").strip():
        raise RuntimeError("Grading requires a sealed test image")
    if not all(PROJECT.allows(path) for path in original.keys() | changes.keys()):
        raise ValueError("Unexpected project path")
    tests = {path: text for path, text in original.items() if path.startswith(f"{PROJECT.tests}/")}
    if not original.get(f"{PROJECT.source}/calculator.py", "").strip() or not any(t.strip() for t in tests.values()):
        raise ValueError("Missing original calculator or tests")
    source = {path: text for path, text in (original | changes).items() if path.startswith(f"{PROJECT.source}/")}
    check_secrets(source)
    check_safe_to_run(source)
    try:
        held_out, _ = run_tests({**source, f"{PROJECT.tests}/test_acceptance.py": ACCEPTANCE})
        regression, _ = run_tests(source | tests)
    except (OSError, RuntimeError):
        raise RuntimeError("Grading container unavailable") from None
    return {"held_out": held_out, "regression": regression}
