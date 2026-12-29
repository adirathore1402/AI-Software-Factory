"""Summarize paired attempts from a SPEC-006-r2 batch on standard input."""

import json
import re
import sys

FLAGS = {"completed", "held_out", "regression"}
COUNTS = {"tokens", "retries", "duration_ms"}
PRICES = {"short_nusd", "long_nusd"}


def require(condition):
    if not condition:
        raise ValueError("Invalid evaluation batch")


def unique_object(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs))
    return obj


def count(value):
    return type(value) is int and 0 <= value <= 10**15


def validate_attempt(attempt):
    require(isinstance(attempt, dict) and attempt.keys() == FLAGS | COUNTS | PRICES)
    require(all(type(attempt[key]) is bool for key in FLAGS))
    require(attempt["completed"] or not (attempt["held_out"] or attempt["regression"]))
    require(all(count(attempt[key]) for key in COUNTS))
    require(all(attempt[key] is None or count(attempt[key]) for key in PRICES))


def validate(batch):
    require(isinstance(batch, dict) and batch.keys() == {"source", "tasks"})
    require(batch["source"] in ("fixture", "measured"))
    require(isinstance(batch["tasks"], list) and batch["tasks"])
    seen = set()
    for task in batch["tasks"]:
        require(isinstance(task, dict) and task.keys() == {"id", "revision", "budget", "single", "team"})
        name, revision = task["id"], task["revision"]
        require(isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", name) and name not in seen)
        seen.add(name)
        require(isinstance(revision, str) and re.fullmatch(r"[a-f0-9]{40}", revision))
        require(count(task["budget"]) and task["budget"] > 0)
        validate_attempt(task["single"])
        validate_attempt(task["team"])


def success(task, strategy):
    attempt = task[strategy]
    return attempt["tokens"] <= task["budget"] and all(attempt[key] for key in FLAGS)


def summarize(tasks, strategy):
    completed = succeeded = over_budget = 0
    totals = dict.fromkeys(COUNTS | PRICES, 0)
    priced = True
    for task in tasks:
        attempt = task[strategy]
        completed += attempt["completed"]
        over_budget += attempt["tokens"] > task["budget"]
        succeeded += success(task, strategy)
        for key in COUNTS:
            totals[key] += attempt[key]
        if any(attempt[key] is None for key in PRICES):
            priced = False
        else:
            for key in PRICES:
                totals[key] += attempt[key]

    def per_success(key):
        if not priced or not succeeded:
            return None
        return totals[key] / (succeeded * 1_000_000_000)

    return {
        "completed": completed, "succeeded": succeeded, "over_budget": over_budget,
        "completion_rate": completed / len(tasks), "success_rate": succeeded / len(tasks),
        "total_tokens": totals["tokens"], "total_retries": totals["retries"],
        "mean_duration_ms": totals["duration_ms"] / len(tasks),
        "short_usd_per_success": per_success("short_nusd"),
        "long_usd_per_success": per_success("long_nusd"),
    }


def paired(tasks):
    groups = {(True, True): "both", (True, False): "single_only", (False, True): "team_only", (False, False): "neither"}
    counts = dict.fromkeys(groups.values(), 0)
    for task in tasks:
        counts[groups[success(task, "single"), success(task, "team")]] += 1
    return counts


def report(batch):
    validate(batch)
    tasks = batch["tasks"]
    return {
        "source": batch["source"], "task_count": len(tasks),
        "single": summarize(tasks, "single"), "team": summarize(tasks, "team"), "paired": paired(tasks),
    }


def main():
    try:
        batch = json.loads(sys.stdin.buffer.read().decode("utf-8"), object_pairs_hook=unique_object)
        print(json.dumps(report(batch)))
    except (ValueError, RecursionError):
        raise SystemExit("Invalid evaluation batch") from None


if __name__ == "__main__":
    main()
