from urllib.parse import urlencode

import pytest

from app import app


def open_page(**query):
    seen = {}
    body = app(
        {"QUERY_STRING": urlencode(query)},
        lambda status, headers: seen.update(status=status),
    )
    assert seen["status"] == "200 OK"
    return b"".join(body).decode()


def test_empty_page_shows_the_operations_and_no_answer():
    page = open_page()
    assert "<option>add</option>" in page
    assert "<option>divide</option>" in page
    assert "<output></output>" in page


@pytest.mark.parametrize("operation, a, b, answer", [
    ("add", "2", "3", "5"),
    ("divide", "1", "4", "0.25"),
    ("add", "two", "3", "Enter two numbers"),
    ("__import__", "1", "2", "Choose an operation"),
])
def test_answers(operation, a, b, answer):
    assert f"<output>{answer}</output>" in open_page(operation=operation, a=a, b=b)


def test_dividing_by_zero_shows_an_error():
    assert "<output>Error: " in open_page(operation="divide", a="1", b="0")


def test_typed_text_cannot_become_part_of_the_page():
    assert "<script>" not in open_page(operation="add", a='"><script>', b="1")
