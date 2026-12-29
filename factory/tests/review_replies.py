"""Simulated completed agent operations shared across review and release tests."""

import json
from types import SimpleNamespace


def operation(name, **args):
    call = SimpleNamespace(type="function_call", name=name, call_id="one",
                           arguments=json.dumps(args), status="completed")
    return SimpleNamespace(status="completed", output=[call], usage=None, model="m")


def code(*findings, decision=None):
    return operation("submit_code_review", decision=decision or ("CHANGES" if findings else "APPROVE"),
                     findings=findings)


def spec(result="APPROVE", refs=(), subject="value", situation=""):
    items = [] if result == "APPROVE" else [dict(
        reason=result, severity="High", subject=subject, situation=situation,
        locations=[dict(line=n, quote=q) for n, q in refs])]
    return operation("submit_spec_review", result=result, findings=items)


def finding(**changes):
    return dict(dict(kind="code", severity="Medium", rule="Addition", situation="Add 2 and 3",
                     expected="5", predicted="-1", cause="Subtracting the second input",
                     impact="The sum is wrong", correction="Add both values", verification="2 plus 3 gives 5",
                     locations=[dict(file=1, line=2, quote="a - b")]), **changes)
