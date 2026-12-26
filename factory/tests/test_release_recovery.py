from copy import deepcopy

import pytest

from release_recovery import replay
from telemetry import AGENTS


def app():
    old = dict(deployment="previous", package="a" * 64, revision="a" * 40)
    new = dict(deployment="next", package="b" * 64, revision="b" * 40)
    return dict(kind="app", run=42, revision=new["revision"], operation="c" * 32,
                attempted=True, affected=["app"], previous=old, previous_verified=True, intended=new)


def receipt(record, observed):
    identity = {k: record[k] for k in ("kind", "run", "revision", "operation")}
    return dict(identity, observed=observed, settled=True)


def test_stop_no_change_activation_and_restoration_are_distinct():
    record = app()
    current = receipt(record, dict(record["intended"], served=record["revision"], smoke=True))
    stopped = dict(record, attempted=False)
    assert replay(stopped)["outcome"] == "stopped"
    assert replay(stopped, {"acknowledged": True})["outcome"] == "stopped"
    assert replay(stopped, {"acknowledged": True})["blocked"]
    assert replay(stopped, current)["outcome"] == "unchanged"
    unchanged = replay(dict(stopped, previous=record["intended"], affected=[]), current)
    assert unchanged["outcome"] == "unchanged" and unchanged["verified"] == ["app"]
    del stopped["operation"]
    assert replay(stopped)["outcome"] == "stopped" and replay(stopped)["blocked"]
    assert replay(record, current)["outcome"] == "activated"
    previous = record["previous"]
    restored = receipt(record, dict(previous, served=previous["revision"], smoke=True))
    before = replay(dict(record, attempted=False), restored)
    assert before["outcome"] == "stopped" and before["verified"] == ["app"]
    assert not before["blocked"] and before["unresolved"] == []
    result = replay(record, restored)
    assert result["outcome"] == "restored" and not result["blocked"]
    assert result["verified"] == ["app"] and result["unresolved"] == []
    assert result["run"] == 42 and result["revision"] == record["revision"]
    assert replay(record, restored) == result


def test_lost_reply_and_unrelated_or_incomplete_proof_keep_both_blocked(capsys):
    record = app()
    current = receipt(record, dict(record["intended"], served=record["revision"], smoke=True))
    cases = [None, {"acknowledged": True}, {"workflow": "success"},
             dict(current, operation="e" * 32), dict(current, run=41), dict(current, kind="agents")]
    for field, value in (("smoke", False), ("served", "c" * 40), ("deployment", "private"),
                         ("package", "e" * 64), ("revision", "a" * 40)):
        cases.append(dict(current, observed=dict(current["observed"], **{field: value})))
    for evidence in cases:
        result = replay(record, evidence)
        assert result["outcome"] == "uncertain" and result["blocked"]
        assert result["unresolved"] == ["app"] and "private" not in str(result)
    assert capsys.readouterr() == ("", "")


def test_stopped_run_does_not_wait_for_operation_settlement():
    record = dict(app(), attempted=False)
    for snapshot, outcome in (("previous", "stopped"), ("intended", "unchanged")):
        state = record[snapshot]
        proof = receipt(record, dict(state, served=state["revision"], smoke=True))
        result = replay(record, dict(proof, settled=False))
        assert result["outcome"] == outcome and not result["blocked"]
        assert result["verified"] == ["app"] and result["unresolved"] == []


@pytest.mark.parametrize("snapshot", ["previous", "intended"])
def test_pending_operation_is_not_resolved_by_exact_app_observation(snapshot):
    record = app()
    state = record[snapshot]
    proof = receipt(record, dict(state, served=state["revision"], smoke=True))
    result = replay(record, dict(proof, settled=False))
    assert result["blocked"] and result["outcome"] == "uncertain"
    assert result["verified"] == ["app"] and result["unresolved"] == []
    assert "settlement" in result["next_action"]
    assert not replay(record, proof)["blocked"]


@pytest.mark.parametrize("field", ["previous", "intended", "affected", "operation", "previous_verified"])
def test_incomplete_intent_cannot_be_cleared_by_healthy_service(field):
    record = app()
    current = receipt(record, dict(record["intended"], served=record["revision"], smoke=True))
    del record[field]
    report = replay(record, current)
    assert report["blocked"] and report["run"] == 42 and report["revision"] == record["revision"]
    assert report["verified"] == []


@pytest.mark.parametrize("field", ["deployment", "package"])
def test_conflicting_app_identity_cannot_be_cleared(field):
    record = app()
    record["previous"][field] = record["intended"][field]
    current = receipt(record, dict(record["intended"], served=record["revision"], smoke=True))
    assert replay(record, current)["blocked"]


def test_partial_agent_release_requires_all_versions_and_settings_to_settle():
    definition = dict(kind="prompt", instructions="private", model="test", tools=[], reasoning={"effort": "low"})
    previous = [dict(role=r, version=1, definition=definition) for r in sorted(AGENTS)]
    new = deepcopy(previous)
    for row in new[:2]:
        row["version"] = 2
    first, second = (row["role"] for row in new[:2])
    record = dict(app(), kind="agents", previous=previous, intended=new, affected=[first, second])
    observed = [dict(deepcopy(row), enabled=True, active=True, draft=False) for row in new]
    partial = receipt(record, observed[:1])
    result = replay(record, partial)
    assert result["outcome"] == "partial" and result["blocked"]
    assert result["verified"] == [first] and result["unresolved"] == sorted(AGENTS - {first})
    assert "private" not in str(result)
    pending = dict(partial, settled=False, observed=[observed[0], dict(role=second, acknowledged=True)])
    assert replay(record, pending) == result
    assert replay(record, dict(pending, settled=True)) == result
    for other in (dict(role=second, unavailable=True), dict(observed[1], draft=True),
                  dict(observed[1], active=False), dict(observed[1], definition={})):
        assert replay(record, dict(pending, observed=[observed[0], other])) == result
    duplicate = dict(pending, observed=pending["observed"] + observed[1:])
    assert replay(record, duplicate)["outcome"] == "uncertain"
    full = receipt(record, observed)
    assert replay(record, full)["outcome"] == "activated"
    conflict = deepcopy(previous)
    conflict[0] = dict(new[0], definition=dict(definition, instructions="different"))
    assert replay(dict(record, previous=conflict), full)["blocked"]
    incomplete = replay(record, dict(full, observed=observed[:-1], settled=False))
    assert incomplete["blocked"] and incomplete["verified"] == sorted(AGENTS)[:-1]
    assert incomplete["unresolved"] == [observed[-1]["role"]]
    complete = replay(record, dict(full, settled=False))
    assert complete["blocked"] and complete["outcome"] == "uncertain"
    assert complete["verified"] == sorted(AGENTS) and complete["unresolved"] == []
    assert "settlement" in complete["next_action"]
    observed[-1]["definition"]["instructions"] = "different"
    mismatch = replay(record, full)
    assert mismatch["blocked"] and mismatch["outcome"] == "partial"
    assert mismatch["verified"] == sorted(AGENTS)[:-1]
    assert mismatch["unresolved"] == [observed[-1]["role"]]
    observed[-1]["definition"]["instructions"] = "private"
    observed[1]["version"] = 1
    mixed = replay(record, full)
    assert mixed["outcome"] == "partial" and mixed["blocked"]
    assert mixed["verified"] == sorted(AGENTS - {second}) and mixed["unresolved"] == [second]
    observed[0]["version"] = 1
    assert replay(record, full)["outcome"] == "restored"
    observed[0]["draft"] = True
    assert replay(record, full)["blocked"]


def test_unavailable_is_not_confirmed_absence():
    old = [dict(role=r, absent=True) for r in sorted(AGENTS)]
    definition = dict(kind="prompt", instructions="private", model="test", tools=[], reasoning={"effort": "low"})
    role = old[0]["role"]
    new = [dict(role=role, version=1, definition=definition), *old[1:]]
    record = dict(app(), kind="agents", previous=old, intended=new, affected=[role])
    observed = [dict(role=r["role"], confirmed_absent=True) for r in old]
    assert replay(record, receipt(record, observed))["outcome"] == "restored"
    observed[0] = dict(role=role, unavailable=True)
    result = replay(record, receipt(record, observed))
    assert result["blocked"] and result["unresolved"] == [role]
    assert replay(dict(record, previous=observed), receipt(record, observed))["blocked"]


def test_changed_and_unchanged_targets_are_accounted_for_together():
    first, second, *others = sorted(AGENTS)
    old = [dict(role=r, absent=True) for r in sorted(AGENTS)]
    definition = dict(kind="prompt", instructions="private", model="test", tools=[], reasoning={"effort": "low"})
    updates = [dict(role=r, version=1, definition=definition) for r in (first, second)]
    record = dict(app(), kind="agents", previous=old, intended=updates + old[2:], affected=[first, second])
    observed = [dict(updates[0], enabled=True, active=True, draft=False), dict(role=second, acknowledged=True)]
    observed.extend(dict(role=r, confirmed_absent=True) for r in others[:-1])
    observed.append(dict(role=others[-1], unavailable=True))
    result = replay(record, receipt(record, observed))
    assert result["outcome"] == "partial" and result["blocked"]
    assert result["verified"] == [first, *others[:-1]]
    assert result["unresolved"] == [second, others[-1]]
    assert result["affected"] == [first, second]
    assert replay(record, receipt(record, observed[::-1])) == result
