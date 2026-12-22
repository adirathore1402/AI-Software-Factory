import pytest

from calculator import add, divide


def test_add():
    assert add(2, 3) == 5


def test_divide():
    assert divide(10, 2) == 5


def test_divide_by_zero_has_clear_error():
    with pytest.raises(ZeroDivisionError, match="cannot divide by zero"):
        divide(10, 0)
