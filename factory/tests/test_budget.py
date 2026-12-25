import json
import subprocess
import sys
from pathlib import Path

import pytest


def sample():
    return {
        "now": 1798761600, "start": 1796428800, "end": 1799107200, "max_age": 60,
        "as_of": 1798761540, "currency": "INR",
        "balances": {"subscription_limit": 1200, "subscription_used": 300, "credit": 800,
                     "factory_limit": 800, "factory_used": 100},
        "commitments": {"private": {"scope": "factory", "maximum": 200}},
        "complete": True, "hosted": True, "runner_confirmed": True,
        "steps": {"review": 2, "release": 1},
        "quote": {"review": {"attempts": 2, "maximum": 150}, "release": {"attempts": 1, "maximum": 200}},
    }


def run(data, fit=False):
    result = subprocess.run(
        [sys.executable, "-B", str(Path(__file__).parents[1] / "budget.py")],
        input=data if isinstance(data, bytes) else json.dumps(data).encode(), capture_output=True, timeout=10,
    )
    assert result.returncode == (0 if fit else 1) and not result.stderr
    assert b"private" not in result.stdout
    output = json.loads(result.stdout)
    assert output["fit"] is fit and output["reason"] and "not authorization" in output["notice"]
    return output


def test_exact_fit_and_shared_commitments():
    data = sample()
    assert run(data, True)["maximum"] == 500
    data["quote"]["release"]["maximum"] += 1
    over = run(data)
    assert (over["maximum"], over["available"]) == (501, 500)
    data["commitments"]["other"] = {"scope": "other", "maximum": 350}
    assert run(data)["available"] == 250
    data["balances"]["subscription_used"] = 450
    assert run(data)["available"] == 200
    data["balances"]["subscription_used"] = 1200
    for step in data["quote"].values():
        step["maximum"] = 0
    assert run(data)["available"] == -550


def test_fifth_to_fifth_and_freshness():
    data = sample()
    for now in (data["start"], data["end"] - 1):
        assert run(dict(data, now=now, as_of=now), True)["available"] == 500
    for when in (data["now"] + 1, data["as_of"] - 1):
        stopped = run(dict(data, as_of=when))
        assert stopped["available"] is None and stopped["maximum"] == 500
    for now in (data["start"] - 1, data["end"]):
        run(dict(data, now=now, as_of=now))
    run(dict(data, start=data["now"]))


def test_price_every_automatic_step_and_require_runner_evidence():
    data = sample()
    for value in (None, False, 1):
        stopped = run(dict(data, runner_confirmed=value))
        assert stopped["maximum"] == 500 and "runner" in stopped["reason"]
    run(dict(data, hosted=False, runner_confirmed=None), True)
    incomplete = run(dict(data, complete=False))
    assert incomplete["maximum"] is None and incomplete["available"] is None
    assert "commitments" in incomplete["reason"]
    data["steps"].update(probe=1, evaluation=2)
    assert run(data)["maximum"] is None
    data["quote"]["probe"] = {"maximum": 2, "attempts": 1}
    data["quote"]["evaluation"] = {"maximum": 3, "attempts": 2}
    assert run(data)["maximum"] == 508


def test_unrelated_commitment_does_not_consume_factory_limit():
    data = sample()
    data["commitments"]["other"] = {"scope": "other", "maximum": 75}
    assert run(data, True)["available"] == 500


def test_independent_attempt_counts_and_missing_evidence():
    data = sample()
    for missing, expected in (("runner_confirmed", (500, 500)), ("balances", (500, None)),
                              ("quote", (None, 500))):
        stopped = run({k: v for k, v in data.items() if k != missing})
        assert (stopped["maximum"], stopped["available"]) == expected
    data["quote"]["review"]["attempts"] = 1
    assert run(data)["maximum"] is None
    data["steps"]["review"] = True
    run(data)


@pytest.mark.parametrize("invalid", [True, -1, None, 0.5, "private"])
def test_unknown_or_invalid_cost_is_not_zero(invalid):
    data = sample()
    data["commitments"]["private"]["maximum"] = invalid
    assert run(data)["available"] is None
    data = sample()
    data["quote"]["release"]["maximum"] = invalid
    assert run(data)["maximum"] is None
    data = sample()
    data["quote"]["review"]["attempts"] = invalid
    assert run(data)["maximum"] is None


def test_reject_inconsistent_or_malformed_evidence_without_echo():
    data = sample()
    for raw in (b"private", b"\xff", b'{"private":1,"private":2}', b"[" * 1500):
        run(raw)
    run(json.dumps(data).replace('"complete": true', '"complete": false, "complete": true').encode())
    run(dict(data, steps=["review", "release", "review"]))
    run(dict(data, max_age=None))
    run(dict(data, currency="private"))
    run(dict(data, balances=dict(data["balances"], factory_used=301)))
    run(dict(data, balances=dict(data["balances"], currency="USD")))
    run(dict(data, commitments=None))
    data["quote"]["review"]["attempts"] = 0
    run(data)


def test_estimate_has_no_external_effects_or_reservation(tmp_path):
    script = Path(__file__).parents[1] / "budget.py"
    probe = """
import runpy, sys
def check(event, args):
    if event.startswith(('socket.', 'subprocess.', 'os.system')) or (
            event == 'open' and args[2] & 3):
        raise AssertionError(event)
sys.addaudithook(check)
sys.path.insert(0, sys.argv[1])
runpy.run_path(sys.argv[2], run_name='__main__')
"""
    for _ in range(2):
        result = subprocess.run(
            [sys.executable, "-I", "-c", probe, str(script.parent), str(script)],
            input=json.dumps(sample()).encode(), cwd=tmp_path, capture_output=True, timeout=10, check=True,
        )
        assert json.loads(result.stdout)["available"] == 500 and not result.stderr
    assert not list(tmp_path.iterdir())
