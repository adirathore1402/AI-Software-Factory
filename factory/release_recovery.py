"""Replay a single trusted release record offline. Never activate or clear a live journal."""

import re

import agent_evidence
from telemetry import AGENTS


def _hex(value, size):
    return (type(value) is str and len(value) == size and value != "0" * size
            and re.fullmatch("[0-9a-f]+", value) is not None)


def _app(state, observed):
    fields = {"deployment", "package", "revision"}
    if observed:
        fields |= {"served", "smoke"}
    if (type(state) is not dict or state.keys() != fields
            or type(state["deployment"]) is not str or not state["deployment"].strip()
            or not _hex(state["package"], 64) or not _hex(state["revision"], 40)):
        return None
    if observed and (state["smoke"] is not True or state["served"] != state["revision"]):
        return None
    return {"app": (state["deployment"], state["package"], state["revision"])}


_UNVERIFIED = object()


def _agent(row, observed):
    absent = "confirmed_absent" if observed else "absent"
    if row.keys() == {"role", absent} and row[absent] is True:
        return None
    fields = {"role", "version", "definition"}
    if observed:
        fields |= {"active", "enabled", "draft"}
        if row.get("active") is not True or row.get("enabled") is not True or row.get("draft") is not False:
            return _UNVERIFIED
    if row.keys() != fields or type(row["version"]) is not int or row["version"] <= 0:
        return _UNVERIFIED
    try:
        definition = agent_evidence._definition(row["definition"])
    except (ValueError, RecursionError):
        return _UNVERIFIED
    return _UNVERIFIED if definition is None else (row["version"], definition)


def _agents(rows, observed):
    if type(rows) is not list:
        return None
    states = {}
    for row in rows:
        if type(row) is not dict or type(row.get("role")) is not str:
            return None
        role = row["role"]
        if role not in AGENTS or role in states:
            return None
        # A failed lookup for one role cannot invalidate another role's observation.
        states[role] = _agent(row, observed)
        if not observed and states[role] is _UNVERIFIED:
            return None
    if not observed and states.keys() != AGENTS:
        return None
    return states


def replay(record, evidence=None):
    """Return a safe summary. A single recovery block covers both release workflows."""
    report = dict(outcome="uncertain", blocked=True, run=None, revision=None,
                  affected=[], verified=[], unresolved=[], next_action="Check the release record.")
    fields = {"kind", "run", "revision", "operation", "attempted", "affected",
              "previous", "previous_verified", "intended"}
    if type(record) is not dict:
        return report
    if record.get("attempted") is False:
        report.update(outcome="stopped", next_action="Review the stopped run and incomplete evidence.")
    if record.keys() != fields:
        return report
    kind, run, revision = record["kind"], record["run"], record["revision"]
    if (type(kind) is not str or kind not in ("app", "agents") or type(run) is not int or not 0 < run < 10**20
            or not _hex(revision, 40) or not _hex(record["operation"], 32)
            or type(record["attempted"]) is not bool or record["previous_verified"] is not True):
        return report
    targets = record["affected"]
    valid = {"app"} if kind == "app" else AGENTS
    if (type(targets) is not list or not all(type(t) is str and t in valid for t in targets)
            or len(set(targets)) != len(targets)):
        return report
    report.update(run=run, revision=revision, affected=sorted(targets), unresolved=sorted(targets))
    state = _app if kind == "app" else _agents
    previous = state(record["previous"], False)
    intended = state(record["intended"], False)
    if previous is None or intended is None:
        return report
    if kind == "app" and intended["app"][2] != revision:
        return report
    changed = {t for t in valid if previous[t] != intended[t]}
    if changed != set(targets) or (record["attempted"] and not changed):
        return report
    # A deployment ID or a role's version cannot identify two different snapshots.
    for target in changed:
        old, new = previous[target], intended[target]
        if old is not None and new is not None and old[0] == new[0]:
            return report
    if kind == "app" and previous["app"][1] == intended["app"][1] and previous["app"][2] != revision:
        return report

    if not record["attempted"] and evidence is None:
        return dict(report, blocked=False, unresolved=[], next_action="Review the stopped run.")
    if record["attempted"]:
        report["next_action"] = "Block app and agent activation; reconcile this operation."
    identity = {key: record[key] for key in ("kind", "run", "revision", "operation")}
    if (type(evidence) is not dict or evidence.keys() != identity.keys() | {"settled", "observed"}
            or type(evidence["run"]) is not int or type(evidence["settled"]) is not bool
            or any(evidence[key] != value for key, value in identity.items())):
        return report
    current = state(evidence["observed"], True)
    if current is None:
        return report
    if record["attempted"] and not evidence["settled"] and current in (previous, intended):
        # An exact snapshot is evidence about targets, not proof the operation has ended.
        return dict(report, verified=sorted(valid), unresolved=[],
                    next_action="Block app and agent activation; wait for settlement and observe again.")
    if not record["attempted"]:
        if not evidence["settled"] or current not in (previous, intended):
            return report
        if current == previous and previous != intended:
            return dict(report, blocked=False, unresolved=[], next_action="Review the stopped run.")
        outcome = "unchanged"
    elif evidence["settled"] and current == previous:
        outcome = "restored"
    elif evidence["settled"] and current == intended:
        outcome = "activated"
    else:
        confirmed = {t for t in changed if t in current and current[t] == intended[t]}
        if confirmed == changed:
            outstanding = {t for t in valid - changed if t not in current or current[t] != intended[t]}
            report.update(verified=sorted(confirmed), unresolved=sorted(outstanding))
        elif confirmed:
            report.update(outcome="partial", verified=sorted(confirmed), unresolved=sorted(changed - confirmed))
        return report
    return dict(report, outcome=outcome, blocked=False, verified=sorted(valid),
                unresolved=[], next_action="Review verified state; no activation performed.")
