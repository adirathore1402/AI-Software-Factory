"""Compare two offline factory agent snapshots. A match is not release authority."""

import json
from dataclasses import dataclass

from telemetry import AGENTS


@dataclass(frozen=True)
class Comparison:
    matched: bool
    reason: str


def _roles(records):
    if type(records) is not list or len(records) != len(AGENTS):
        return None
    indexed = {}
    for row in records:
        if type(row) is not dict or type(row.get("role")) is not str:
            return None
        role = row["role"]
        if role not in AGENTS or role in indexed:
            return None
        indexed[role] = row
    return indexed


def _json_value(value):
    # JSON encoding alone would silently turn tuples into lists and numeric keys into strings.
    if type(value) is dict:
        return all(type(k) is str and _json_value(v) for k, v in value.items())
    if type(value) is list:
        return all(_json_value(item) for item in value)
    return value is None or type(value) in (str, bool, int, float)


def _text(value):
    return type(value) is str and bool(value.strip())


def _definition(value):
    if (type(value) is not dict or not _json_value(value) or value.get("kind") != "prompt"
            or not _text(value.get("model")) or not _text(value.get("instructions"))
            or type(value.get("reasoning")) is not dict or not _text(value["reasoning"].get("effort"))
            or type(value.get("tools")) is not list):
        return None
    for tool in value["tools"]:
        if (type(tool) is not dict or tool.get("type") != "function"
                or not _text(tool.get("name")) or not _text(tool.get("description"))
                or type(tool.get("strict")) is not bool or type(tool.get("parameters")) is not dict):
            return None
    # Python equality would match True, 1 and 1.0. Keep every field, including optional ones.
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode("utf-8")


def compare(expected, observed) -> Comparison:
    """Check every role against an independent observation, not an update receipt."""
    wanted, actual = _roles(expected), _roles(observed)
    if wanted is None or actual is None:
        return Comparison(False, "Expected one record per factory role on each side.")
    for role in sorted(AGENTS):
        before, seen = wanted[role], actual[role]
        if before.keys() == {"role", "absent"} and before["absent"] is True:
            if seen.keys() != {"role", "confirmed_absent"} or seen["confirmed_absent"] is not True:
                return Comparison(False, "Absence not confirmed.")
            continue
        fields = {"role", "version", "definition"}
        if before.keys() != fields or seen.keys() != fields | {"enabled", "active", "draft"}:
            return Comparison(False, "Incomplete or conflicting evidence.")
        if seen["enabled"] is not True or seen["active"] is not True or seen["draft"] is not False:
            return Comparison(False, "Active non-draft version not confirmed.")
        if (type(before["version"]) is not int or before["version"] <= 0
                or type(seen["version"]) is not int or seen["version"] != before["version"]):
            return Comparison(False, "Invalid or different version.")
        try:
            definition = _definition(before["definition"])
            if definition is None or definition != _definition(seen["definition"]):
                return Comparison(False, "Incomplete or different definition.")
        except (ValueError, RecursionError):
            return Comparison(False, "Invalid definition data.")
    return Comparison(True, "All factory roles match. Offline comparison only.")
