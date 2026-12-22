"""The calculator's web page. The agents write src/calculator.py, not this file."""

import inspect
from html import escape
from pathlib import Path
from urllib.parse import parse_qs

import calculator

VERSION_FILE = Path(__file__).with_name("version.txt")
VERSION = VERSION_FILE.read_text().strip() if VERSION_FILE.exists() else "local"

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Calculator</title>
<style>
body {{ font: 1.1rem system-ui, sans-serif; max-width: 24rem; margin: 4rem auto; padding: 0 1rem; }}
label, output {{ display: block; margin: 1rem 0; }}
input, select, button {{ font: inherit; width: 100%; padding: .5rem; box-sizing: border-box; }}
output {{ font-size: 1.5rem; font-weight: 600; }}
</style>
</head>
<body>
<h1>Calculator</h1>
<form>
<label>First number <input name="a" value="{a}" inputmode="decimal" required></label>
<label>Operation <select name="operation">{options}</select></label>
<label>Second number <input name="b" value="{b}" inputmode="decimal" required></label>
<button>Calculate</button>
</form>
<output>{answer}</output>
</body>
</html>
"""


def find_operations(module):
    """Every public function in the module that takes exactly two values."""
    return {
        name: function
        for name, function in inspect.getmembers(module, inspect.isfunction)
        if not name.startswith("_")
        and function.__module__ == module.__name__
        and len(inspect.signature(function).parameters) == 2
    }


OPERATIONS = find_operations(calculator)


def calculate(operation, a, b):
    if operation not in OPERATIONS:
        return "Choose an operation"
    try:
        numbers = float(a), float(b)
    except ValueError:
        return "Enter two numbers"
    try:
        return f"{OPERATIONS[operation](*numbers):.10g}"
    except (ArithmeticError, ValueError) as error:
        return f"Error: {error}"


def app(environ, start_response):
    query = parse_qs(environ.get("QUERY_STRING", ""))
    a, b, operation = (query.get(name, [""])[0] for name in ("a", "b", "operation"))
    answer = calculate(operation, a, b) if query else ""
    options = "".join(
        f"<option{' selected' if name == operation else ''}>{escape(name)}</option>"
        for name in OPERATIONS
    )
    page = PAGE.format(a=escape(a), b=escape(b), options=options, answer=escape(answer))
    start_response("200 OK", [
        ("Content-Type", "text/html; charset=utf-8"),
        ("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'"),
        ("X-Content-Type-Options", "nosniff"),
        ("X-Version", VERSION),
    ])
    return [page.encode()]
