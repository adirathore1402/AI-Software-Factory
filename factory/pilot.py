"""One paired evaluation on the committed calculator, without saving proposals."""

import ast
import json
import os
import subprocess
import sys
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass
from time import monotonic_ns

from azure.core.exceptions import AzureError
from openai import OpenAIError

import checks
import grader
import orchestrator
import scorecard
from project import PROJECT, ROOT
from telemetry import cost_fields

BUDGET = 50_000
MAX_CALLS = 8


def snapshot(root):
    def git(*args):
        return subprocess.run(
            ["git", "--no-pager", *args], cwd=root, check=True, capture_output=True,
        ).stdout.decode("utf-8")

    revision = git("rev-parse", "--verify", "HEAD").strip()
    files = {}
    tree = git("ls-tree", "-rz", revision, "--", PROJECT.source, PROJECT.tests)
    for entry in tree.rstrip("\0").split("\0"):
        metadata, path = entry.split("\t", 1)
        mode, _, blob = metadata.split()
        if mode in ("100644", "100755") and PROJECT.allows(path):
            files[path] = git("cat-file", "blob", blob)
    if not files.get(f"{PROJECT.source}/calculator.py", "").strip() or not any(
        text.strip() for path, text in files.items() if path.startswith(f"{PROJECT.tests}/")
    ):
        raise ValueError("Missing baseline")
    return revision, files


def tests_clamp(text):
    for function in ast.parse(text).body:
        if not isinstance(function, ast.FunctionDef) or not function.name.startswith("test_") or function.name == "test_":
            continue
        pending = list(function.body)
        while pending:
            node = pending.pop()
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if isinstance(node, (ast.Assert, ast.Expr)):
                expression = node.test if isinstance(node, ast.Assert) else node.value
                for call in ast.walk(expression):
                    if isinstance(call, ast.Call) and ast.unparse(call.func) in ("clamp", "calculator.clamp"):
                        return True
            else:
                pending.extend(ast.iter_child_nodes(node))
    return False


def delivered(original, changes):
    changed = {p: text for p, text in changes.items() if PROJECT.allows(p) and original.get(p) != text}
    return any(p.startswith(f"{PROJECT.source}/") for p in changed) and any(
        tests_clamp(text) for p, text in changed.items() if p.startswith(f"{PROJECT.tests}/")
    )


def single(ask, request, original):
    context = f"{orchestrator.folders()}\n\nRequest: {request}"
    orchestrator.guard(ask, context)
    message = f"{context}\n\nCurrent files:\n{orchestrator.show(original)}"
    changed, _ = checks.parse_files(ask("Developer", message))
    candidate = original | changed
    checks.check_secrets(candidate)
    checks.check_safe_to_run(candidate)
    if not delivered(original, changed):
        return {}
    orchestrator.guard(ask, f"{message}\n\nCode change:\n{orchestrator.show(changed)}")
    passed, _ = checks.run_tests(candidate)
    return changed if passed else {}


@dataclass
class Usage:
    calls: int = 0
    tokens: int = 0
    retries: int = 0
    short: int = 0
    long: int = 0
    priced: bool = True

    def record(self, attributes):
        for key in ("input_tokens", "output_tokens"):
            value = attributes.get(f"gen_ai.usage.{key}")
            if not scorecard.count(value):
                raise ValueError("Missing usage")
            self.tokens += value
        self.calls += 1
        self.retries += attributes["factory.retry"] > 0
        estimate = cost_fields(attributes)["estimated_usd"]
        if estimate is None:
            self.priced = False
        else:
            self.short += round(estimate["short"] * 1_000_000_000)
            self.long += round(estimate["long"] * 1_000_000_000)

    def limit(self, ask):
        def bounded(agent, message):
            if self.calls >= MAX_CALLS or self.tokens >= BUDGET:
                raise orchestrator.Stopped("Attempt limit reached")
            previous = self.calls
            try:
                reply = ask(agent, message)
            except orchestrator.Stopped:
                if self.calls == previous:
                    raise ValueError("Unmeasured call") from None
                raise
            if self.calls != previous + 1:
                raise ValueError("Unmeasured call")
            return reply
        return bounded


def attempt(strategy, original):
    usage = Usage()
    started = monotonic_ns()
    try:
        with orchestrator.connect(on_usage=usage.record) as ask:
            changes = strategy(usage.limit(ask), grader.REQUEST, original.copy())
    except (orchestrator.Stopped, checks.Problem):
        changes = {}
    completed = delivered(original, changes)
    grades = grader.grade(original, changes) if completed else {"held_out": False, "regression": False}
    return {
        "completed": completed, **grades, "tokens": usage.tokens, "retries": usage.retries,
        "duration_ms": (monotonic_ns() - started) // 1_000_000,
        "short_nusd": usage.short if usage.priced else None,
        "long_nusd": usage.long if usage.priced else None,
    }


def evaluate():
    if not os.environ.get("TEST_IMAGE", "").strip() or not os.environ.get("FOUNDRY_PROJECT_ENDPOINT", "").strip():
        raise ValueError("Missing evaluation configuration")
    revision, original = snapshot(ROOT)
    pair = {
        "id": "clamp", "revision": revision, "budget": BUDGET,
        "single": attempt(single, original),
        "team": attempt(orchestrator.build, original),
    }
    batch = {"source": "measured", "tasks": [pair]}
    return {"batch": batch, "scorecard": scorecard.report(batch)}


def main():
    try:
        if len(sys.argv) != 1:
            raise ValueError("Fixed task only")
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            result = evaluate()
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError, AzureError, OpenAIError, checks.Problem):
        raise SystemExit("Evaluation unavailable") from None
    print(json.dumps(result))


if __name__ == "__main__":
    main()
