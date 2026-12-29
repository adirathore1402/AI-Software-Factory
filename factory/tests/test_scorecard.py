import json
import subprocess
import sys
from itertools import permutations
from pathlib import Path

import pytest


def result(**changes):
    return dict({
        "completed": True, "held_out": True, "regression": True,
        "tokens": 100, "retries": 0, "duration_ms": 20,
        "short_nusd": 1_000_000, "long_nusd": 2_000_000,
    }, **changes)


def task(name, single, team, budget=100):
    return {"id": name, "revision": "a" * 40, "budget": budget, "single": single, "team": team}


def run(data):
    return subprocess.run(
        [sys.executable, "-B", str(Path(__file__).parents[1] / "scorecard.py")],
        input=data, capture_output=True, timeout=10,
    )


def report(*tasks, source="fixture"):
    data = json.dumps({"source": source, "tasks": tasks}).encode()
    command = run(data)
    assert command.returncode == 0 and not command.stderr
    assert b"private" not in command.stdout and b"a" * 40 not in command.stdout
    assert not any(json.dumps(item["id"]).encode() in command.stdout for item in tasks)
    return json.loads(command.stdout)


def test_pairing_counts_delivery_separately_from_success_and_charges_failures():
    a = task("private-A", result(), result(tokens=101))
    b = task("private-B", result(regression=False, retries=2, duration_ms=31, short_nusd=2_000_000),
             result(held_out=False))
    scores = report(a, b)
    assert scores == report(b, a)
    assert scores["source"] == "fixture" and scores["task_count"] == 2
    assert scores["single"] == {
        "completed": 2, "succeeded": 1, "over_budget": 0, "completion_rate": 1, "success_rate": 0.5,
        "total_tokens": 200, "total_retries": 2, "mean_duration_ms": 25.5,
        "short_usd_per_success": 0.003, "long_usd_per_success": 0.004,
    }
    assert scores["team"]["completed"] == 2 and scores["team"]["over_budget"] == 1
    assert scores["team"]["succeeded"] == 0
    assert scores["team"]["short_usd_per_success"] is scores["team"]["long_usd_per_success"] is None


def test_unknown_price_on_undelivered_work_affects_only_its_strategy():
    failed = result(completed=False, held_out=False, regression=False, short_nusd=None, long_nusd=None)
    free = result(short_nusd=0, long_nusd=0)
    scores = report(task("A", failed, free), task("a", result(), free))
    assert scores["single"]["completion_rate"] == scores["single"]["success_rate"] == 0.5
    assert scores["single"]["total_tokens"] == 200
    assert scores["single"]["short_usd_per_success"] is scores["single"]["long_usd_per_success"] is None
    assert scores["team"]["short_usd_per_success"] == scores["team"]["long_usd_per_success"] == 0


@pytest.mark.parametrize("change", [
    {"id": "private label"}, {"revision": "A" * 40}, {"budget": 0}, {"budget": True},
    {"team": None}, {"team": {}}, {"extra": "private"},
    {"team": result(completed=False)}, {"team": result(tokens=False)}, {"team": result(retries=-1)},
    {"single": result(held_out=1)}, {"team": result(duration_ms=1.5)}, {"single": result(tokens=10**15 + 1)},
])
def test_invalid_task_rejects_whole_batch(change):
    tasks = [task("private", result(), result()), task("other", result(), result()) | change]
    assert_invalid(json.dumps({"source": "fixture", "tasks": tasks}).encode())


@pytest.mark.parametrize("missing", ["short_nusd", "long_nusd"])
def test_partial_price_preserves_success_but_absent_price_key_is_invalid(missing):
    attempt = result()
    attempt[missing] = None
    scores = report(task("private", attempt, result()))
    assert scores["single"]["succeeded"] == 1
    assert scores["single"]["mean_duration_ms"] == 20
    assert scores["single"]["short_usd_per_success"] is scores["single"]["long_usd_per_success"] is None
    assert scores["team"]["short_usd_per_success"] == 0.001
    assert scores["team"]["long_usd_per_success"] == 0.002
    del attempt[missing]
    batch = {"source": "fixture", "tasks": [task("private", attempt, result())]}
    assert_invalid(json.dumps(batch).encode())


def assert_invalid(data):
    command = run(data)
    assert command.returncode != 0 and not command.stdout
    assert command.stderr.splitlines() == [b"Invalid evaluation batch"]


def groups(both=0, single_only=0, team_only=0, neither=0):
    return {"both": both, "single_only": single_only, "team_only": team_only, "neither": neither}


def paired(scores):
    assert scores.keys() == {"source", "task_count", "single", "team", "paired"}
    counts = scores["paired"]
    assert counts.keys() == groups().keys()
    assert all(type(count) is int and count >= 0 for count in counts.values())
    assert sum(counts.values()) == scores["task_count"]
    assert counts["both"] + counts["single_only"] == scores["single"]["succeeded"]
    assert counts["both"] + counts["team_only"] == scores["team"]["succeeded"]
    return counts


@pytest.mark.parametrize("source", ["fixture", "measured"])
def test_paired_summary_puts_each_task_in_exactly_one_group_regardless_of_order(source):
    tasks = [
        task("A", result(), result()), task("B", result(), result(regression=False)),
        task("C", result(held_out=False), result()), task("D", result(held_out=False), result(held_out=False)),
    ]
    scores = report(*tasks, source=source)
    assert scores["source"] == source
    assert paired(scores) == groups(1, 1, 1, 1)
    assert report(*reversed(tasks), source=source) == scores


@pytest.mark.parametrize("team_solves, expected", [("A", groups(both=1, neither=1)),
                                                     ("B", groups(single_only=1, team_only=1))])
def test_equal_success_rates_show_whether_the_strategies_solved_the_same_task(team_solves, expected):
    failed = result(held_out=False)
    tasks = [task(name, result() if name == "A" else failed, result() if name == team_solves else failed)
             for name in "AB"]
    scores = report(*tasks)
    assert scores["single"]["success_rate"] == scores["team"]["success_rate"] == 0.5
    assert paired(scores) == expected
    assert report(*reversed(tasks)) == scores


def test_every_task_order_pairs_each_attempt_with_its_own_task():
    # No task has the same outcome for both, so pairing an attempt with another task's changes the counts.
    tasks = [task("A", result(), result(held_out=False)), task("B", result(), result(regression=False)),
             task("C", result(completed=False, held_out=False, regression=False), result())]
    scores = report(*tasks)
    assert paired(scores) == groups(single_only=2, team_only=1)
    assert all(report(*order) == scores for order in permutations(tasks))


@pytest.mark.parametrize("budget", [100, 7])
@pytest.mark.parametrize("missing", [{"short_nusd": None, "long_nusd": None}, {"short_nusd": None}, {"long_nusd": None}])
def test_paired_success_needs_each_attempt_within_its_budget_whatever_its_price(budget, missing):
    within, over = result(tokens=budget), result(tokens=budget + 1)
    unpriced_within, unpriced_over = result(tokens=budget, **missing), result(tokens=budget + 1, **missing)
    assert paired(report(task("A", unpriced_within, over, budget))) == groups(single_only=1)
    assert paired(report(task("A", over, unpriced_within, budget))) == groups(team_only=1)
    assert paired(report(task("A", unpriced_over, within, budget))) == groups(team_only=1)
    assert paired(report(task("A", within, unpriced_over, budget))) == groups(single_only=1)


def test_each_attempt_is_judged_against_its_own_task_budget():
    # Each attempt fits its own task's budget but not the other task's, so a shared budget changes the counts.
    tasks = [task("A", result(tokens=100), result(tokens=101), 100), task("B", result(tokens=8), result(tokens=7), 7)]
    scores = report(*tasks)
    assert paired(scores) == groups(single_only=1, team_only=1)
    assert scores["single"]["over_budget"] == scores["team"]["over_budget"] == 1
    assert report(*reversed(tasks)) == scores


@pytest.mark.parametrize("failure", [
    {"completed": False, "held_out": False, "regression": False}, {"held_out": False}, {"regression": False},
])
def test_undelivered_or_failed_check_is_unsuccessful_even_under_budget(failure):
    assert paired(report(task("A", result(tokens=1, **failure), result(tokens=1)))) == groups(team_only=1)


def test_invalid_documents_never_echo_input():
    item = task("private", result(), result())
    batch = json.dumps({"source": "fixture", "tasks": [item]}).encode()
    for data in (
        b"\xffprivate", b"{private", b"\xef\xbb\xbf" + batch, b'{"source":"fixture","tasks":[]}',
        batch.replace(b'"tokens":', b'"tokens":1,"tokens":', 1),
        batch.replace(b'"fixture"', b'"private"'), batch.replace(b'"tokens": 100', b'"tokens": 1e2'),
        json.dumps({"source": "fixture", "tasks": [item, item]}).encode(),
    ):
        assert_invalid(data)
