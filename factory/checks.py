"""Fixed rules for code written by the agents. No AI is involved in these decisions."""

import ast
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from project import PROJECT

MAX_FILES = 10
MAX_FILE_SIZE = 50_000

SAFE_MODULES = {
    "abc", "bisect", "collections", "dataclasses", "datetime", "decimal", "enum",
    "fractions", "functools", "heapq", "itertools", "json", "math", "numbers",
    "pytest", "re", "statistics", "string", "typing", "__future__",
}
RISKY_NAMES = {
    "breakpoint", "compile", "delattr", "eval", "exec", "getattr", "globals", "input",
    "locals", "open", "setattr", "vars", "monkeypatch", "pytester", "testdir", "tmp_path",
    "tmp_path_factory", "tmpdir", "tmpdir_factory",
}
# skip, skipif and xfail can hide failing tests, and skipif can also run text as code.
RISKY_ATTRIBUTES = {
    "ForwardRef", "get_type_hints", "getfixturevalue", "skip", "skipif", "usefixtures", "xfail",
}
PYTEST_FEATURES = {"approx", "fixture", "mark", "param", "raises"}
# Common method names that are also the names of standard modules.
HARMLESS_ATTRIBUTES = {"abc", "copy", "string"}

SECRETS = {
    "an access token": r"gh[pousr]_\w{20,}|github_pat_\w{20,}|AKIA[0-9A-Z]{16}|eyJ[\w-]{20,}\.",
    "a private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "a storage key": r"(?i)AccountKey\s*=",
    "a password or key": r"(?i)(password|passwd|secret|api_?key|token)\w*[\"']?\s*[:=]\s*[\"'][^\"'\s]{8,}[\"']",
    "an account ID": r"(?i)\b[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}\b",
    "an email address": r"(?i)\b[\w.+-]+@(?!example\.(com|org)\b)[\w-]+\.[a-z.]{2,}\b",
}


class Problem(Exception):
    """Something the Developer has to fix."""


def parse_files(reply):
    """Turn the Developer's reply into {path: content}, refusing anything unexpected."""
    try:
        data = json.loads(reply)
    except ValueError as error:
        raise Problem("The reply must be one JSON object and nothing else.") from error

    files = data.get("files") if isinstance(data, dict) else None
    if not isinstance(files, list) or len(files) > MAX_FILES:
        raise Problem(f'The reply needs a "files" list with at most {MAX_FILES} files.')

    result = {}
    for file in files:
        path = file.get("path") if isinstance(file, dict) else None
        content = file.get("content") if isinstance(file, dict) else None
        if not isinstance(path, str) or not isinstance(content, str):
            raise Problem('Every file needs a "path" and "content", both text.')
        if not PROJECT.allows(path):
            raise Problem(
                f"{path!r} is not allowed. Use {PROJECT.source}/<name>.py or {PROJECT.tests}/test_<name>.py."
            )
        name = Path(path).stem
        if name in sys.stdlib_module_names or name == "pytest":
            raise Problem(f"{path} has the same name as a Python module. Choose another name.")
        if path in result:
            raise Problem(f"{path} is listed twice.")
        if len(content) > MAX_FILE_SIZE:
            raise Problem(f"{path} is too large.")
        result[path] = content
    return result, str(data.get("notes", ""))


def check_secrets(files):
    for path, content in files.items():
        for kind, pattern in SECRETS.items():
            if re.search(pattern, content):
                raise Problem(f"{path} seems to contain {kind}. Remove it.")


def check_safe_to_run(files):
    """Allow only code that cannot reach files, the network or the system."""
    own_modules = {Path(path).stem for path in files if path.startswith(f"{PROJECT.source}/")}
    for path, content in files.items():
        try:
            tree = ast.parse(content)
        except (SyntaxError, ValueError) as error:
            raise Problem(f"{path} is not valid Python: {error}") from error
        for node in ast.walk(tree):
            if risky := _risky(node, own_modules):
                line = getattr(node, "lineno", "?")
                raise Problem(f"{path} line {line}: {risky} is not allowed.")


def _risky(node, own_modules):
    if isinstance(node, ast.Import):
        for item in node.names:
            top = item.name.split(".")[0]
            if top not in SAFE_MODULES | own_modules:
                return f"import {item.name}"
            if top == "pytest" and (item.asname or item.name != "pytest"):
                return "importing pytest any way other than 'import pytest'"
    elif isinstance(node, ast.ImportFrom):
        module = node.module or ""
        top = module.split(".")[0]
        if node.level or top == "pytest" or top not in SAFE_MODULES | own_modules:
            return f"from {'.' * node.level}{module} import"
        for item in node.names:
            if item.name == "*" or _risky_attribute(item.name):
                return f"importing {item.name}"
    elif isinstance(node, ast.Name):
        if node.id in RISKY_NAMES or node.id.startswith("pytest_"):
            return node.id
        if node.id.startswith("__") and node.id != "__name__":
            return node.id
    elif isinstance(node, ast.arg):
        if node.arg in RISKY_NAMES:
            return node.arg
    elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        if node.name.startswith("pytest_"):
            return node.name
    elif isinstance(node, ast.Attribute):
        owner = node.value.id if isinstance(node.value, ast.Name) else None
        if owner == "pytest" and node.attr not in PYTEST_FEATURES:
            return f"pytest.{node.attr}"
        private_of_own_class = owner in {"self", "cls"} and not node.attr.endswith("__")
        if _risky_attribute(node.attr) and not private_of_own_class and node.attr != "__init__":
            return f".{node.attr}"
    return None


def _risky_attribute(name):
    return (
        name.startswith("_")
        or name in RISKY_ATTRIBUTES
        or (name in sys.stdlib_module_names and name not in HARMLESS_ATTRIBUTES)
    )


def run_tests(files):
    """Run the tests in an empty temporary folder, without the caller's settings or logins."""
    with tempfile.TemporaryDirectory() as folder:
        for path, content in files.items():
            target = Path(folder, path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")

        env = {
            "PYTHONPATH": str(Path(folder, PROJECT.source)),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONUTF8": "1",
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            "TEMP": folder,
            "TMP": folder,
            "TMPDIR": folder,
        }
        if "SYSTEMROOT" in os.environ:
            env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
        # Without this, a change with no tests at all would be a missing folder instead of "no tests ran".
        Path(folder, PROJECT.tests).mkdir(parents=True, exist_ok=True)
        command = ["-m", "pytest", "-q", "--tb=short", "-p", "no:cacheprovider", PROJECT.tests]
        image = os.environ.get("TEST_IMAGE")
        if image:
            Path(folder).chmod(0o755)
            command = [*_sealed_container(folder, image), *command]
            env = None
        else:
            command = [sys.executable, *command]
        try:
            done = subprocess.run(
                command, cwd=folder, env=env, capture_output=True,
                encoding="utf-8", errors="replace", timeout=120 if image else 60,
            )
        except subprocess.TimeoutExpired:
            return False, "The tests took too long."
        if image and done.returncode in {125, 126, 127}:
            raise RuntimeError(f"The test container did not start: {done.stderr}")
        output = (done.stdout + done.stderr).replace(folder, "")
        return done.returncode == 0, output.strip()[-3000:] or "The tests stopped without a message."


def _sealed_container(folder, image):
    """No network, no logins, nothing to write to except a small temporary folder."""
    return [
        "docker", "run", "--rm", "--network=none", "--read-only", "--cap-drop=ALL",
        "--security-opt=no-new-privileges", "--user=65534:65534", "--memory=512m",
        "--cpus=1", "--pids-limit=128", "--tmpfs=/tmp:size=64m",
        f"--volume={folder}:/work:ro", "--workdir=/work", f"--env=PYTHONPATH=/work/{PROJECT.source}",
        "--env=PYTHONDONTWRITEBYTECODE=1", "--env=PYTEST_DISABLE_PLUGIN_AUTOLOAD=1",
        image, "timeout", "--kill-after=5", "60", "python",
    ]
