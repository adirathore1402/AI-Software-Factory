from decimal import Decimal

import pytest

from calculator import add, average, divide, multiply, percent_of, subtract


def test_add():
    assert add(2, 3) == 5


def test_subtract():
    assert subtract(5, 3) == 2


def test_subtract_negative_numbers():
    assert subtract(-5, -3) == -2
    assert subtract(-5, 3) == -8


def test_subtract_decimals():
    assert subtract(5.5, 2.25) == 3.25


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


def test_percent_of_example():
    assert percent_of(25, 200) == 50


def test_percent_of_zero_values():
    assert percent_of(0, 200) == 0
    assert percent_of(25, 0) == 0


def test_percent_of_negative_values():
    assert percent_of(-25, 200) == -50
    assert percent_of(25, -200) == -50


def test_percent_of_decimals():
    assert percent_of(12.5, 80) == 10.0


def test_percent_of_decimal_values():
    assert percent_of(25, Decimal("200")) == Decimal("50")
    assert percent_of(Decimal("12.5"), 80) == Decimal("10.0")
    assert percent_of(Decimal("12.5"), Decimal("80")) == Decimal("10.0")


@pytest.mark.parametrize("a, b, expected", [(2, 4, 3), (1, 2, 1.5), (-2, 2, 0)])
def test_average(a, b, expected):
    assert average(a, b) == expected
