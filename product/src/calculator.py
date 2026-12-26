from decimal import Decimal
from numbers import Number


def add(a, b):
    """Return the sum of a and b."""
    return a + b


def subtract(a, b):
    """Return b subtracted from a."""
    return a - b


def multiply(a, b):
    """Return the product of two numeric values.

    Raises:
        TypeError: If either operand is not numeric.
    """
    numeric_types = (Number, Decimal)
    if not isinstance(a, numeric_types) or not isinstance(b, numeric_types):
        raise TypeError("multiplication operands must be numbers")
    return a * b


def divide(a, b):
    """Return a divided by b.

    Raises:
        ZeroDivisionError: If b is zero.
    """
    if b == 0:
        raise ZeroDivisionError("cannot divide by zero")
    return a / b


def percent_of(percent, total):
    """Return percent of total."""
    if isinstance(percent, Decimal) or isinstance(total, Decimal):
        if isinstance(percent, float):
            percent = Decimal(str(percent))
        if isinstance(total, float):
            total = Decimal(str(total))
        return (percent / Decimal(100)) * total
    return (percent / 100) * total


def average(a, b):
    """Return the number halfway between a and b."""
    return (a + b) / 2
