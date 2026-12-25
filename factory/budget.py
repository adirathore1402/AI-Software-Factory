"""Estimate a single run from one supplied billing snapshot. No provider access."""

import json
import sys

from scorecard import count, unique_object


def fields(value, names):
    return isinstance(value, dict) and value.keys() == set(names.split())


def label(value):
    return isinstance(value, str) and 0 < len(value) <= 64 and value == value.strip()


def headroom(balances, commitments):
    if not (fields(balances, "subscription_limit subscription_used credit factory_limit factory_used")
            and all(count(n) for n in balances.values())
            and balances["factory_used"] <= balances["subscription_used"]
            and isinstance(commitments, dict)):
        return None
    shared = factory = 0
    for key, item in commitments.items():
        if not (label(key) and fields(item, "scope maximum") and item["scope"] in ("factory", "other")
                and count(item["maximum"])):
            return None
        shared += item["maximum"]
        if item["scope"] == "factory":
            factory += item["maximum"]
    return min(balances["subscription_limit"] - balances["subscription_used"] - shared,
               balances["credit"] - shared,
               balances["factory_limit"] - balances["factory_used"] - factory)


def worst_case(steps, quote):
    if not (isinstance(steps, list) and steps and all(label(step) for step in steps)
            and isinstance(quote, dict) and len(steps) == len(quote) and set(steps) == quote.keys()):
        return None
    total = 0
    for price in quote.values():
        if not (fields(price, "maximum attempts") and count(price["maximum"])
                and count(price["attempts"]) and price["attempts"] > 0):
            return None
        total += price["maximum"] * price["attempts"]
    return total


def report(data):
    result = dict(fit=False, maximum=None, available=None, reason="invalid snapshot",
                  notice="Point-in-time estimate only, not authorization, reservation or concurrency protection.")
    if not fields(data, "now start end max_age as_of currency balances commitments complete hosted runner_confirmed "
                        "steps quote"):
        return result
    if not (data["currency"] in ("INR", "USD") and type(data["hosted"]) is bool
            and all(count(data[k]) for k in ("now", "start", "end", "as_of", "max_age"))):
        return result
    if not (data["start"] <= data["as_of"] <= data["now"] < data["end"]
            and data["now"] - data["as_of"] <= data["max_age"]):
        result["reason"] = "stale, future or out-of-period snapshot"
        return result
    result["available"] = headroom(data["balances"], data["commitments"])
    if data["complete"] is True:
        result["maximum"] = worst_case(data["steps"], data["quote"])
    runner = data["runner_confirmed"]
    if result["available"] is None:
        result["reason"] = "invalid balances or unbounded commitments"
    elif result["maximum"] is None:
        result["reason"] = "incomplete steps, prices or attempt bounds"
    elif data["hosted"] and runner is not True:
        result["reason"] = "hosted runner allowance not confirmed"
    elif not data["hosted"] and runner is not None:
        result["reason"] = "inconsistent runner evidence"
    elif result["maximum"] > result["available"]:
        result["reason"] = "insufficient allowance"
    else:
        result.update(fit=True, reason="fits supplied balances")
    return result


def main():
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8"), object_pairs_hook=unique_object)
    except (ValueError, RecursionError, OSError):
        data = None
    result = report(data)
    print(json.dumps(result))
    return 0 if result["fit"] else 1


if __name__ == "__main__":
    sys.exit(main())
