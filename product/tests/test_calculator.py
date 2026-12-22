import pytest

from calculator import add, divide, multiply


def test_add():
    assert add(2, 3) == 5


def test_divide():
    assert divide(10, 2) == 5


def test_divide_by_zero_has_clear_error():
    with pytest.raises(ZeroDivisionError, match="cannot divide by zero"):
        divide(10, 0)


def test_multiply_integers():
    assert multiply(4, 3) == 12


def test_multiply_edge_cases():
    assert multiply(-4, 3) == -12
    assert multiply(0, 25) == 0
    assert multiply(2.5, 4) == 10.0


@pytest.mark.parametrize("operands", [(2, "3"), ("2", 3), ([2], 3)])
def test_multiply_invalid_operands_raise_type_error(operands):
    with pytest.raises(TypeError, match="multiplication operands must be numbers"):
        multiply(*operands)
