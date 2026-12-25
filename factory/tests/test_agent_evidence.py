from copy import deepcopy

import pytest

import deploy_agents
from agent_evidence import compare


@pytest.fixture
def snapshots():
    expected = []
    for path in sorted((deploy_agents.FACTORY / "agents").glob("*.md")):
        name, definition = deploy_agents.read_agent(path)
        expected.append(dict(role=name, version=4, definition=definition.as_dict()))
    observed = [dict(deepcopy(row), enabled=True, active=True, draft=False) for row in reversed(expected)]
    return expected, observed


def test_release_needs_changed_and_unchanged_roles(snapshots):
    expected, observed = snapshots
    for row in expected[:2]:
        row["version"] = 5
    observed[-1]["version"] = 5
    assert not compare(expected, observed).matched
    observed[-2]["version"] = 5
    observed[0]["definition"] = dict(reversed(observed[0]["definition"].items()))
    assert compare(expected, observed).matched
    observed[0]["definition"]["instructions"] = "private change"
    assert not compare(expected, observed).matched


@pytest.mark.parametrize("side", [0, 1])
def test_exact_role_coverage_and_version_types(snapshots, side):
    records = snapshots[side]
    original = records.pop()
    assert not compare(*snapshots).matched
    records.append(records[0])
    assert not compare(*snapshots).matched
    records[-1] = dict(original, role="unknown")
    assert not compare(*snapshots).matched
    records.append(original)
    assert not compare(*snapshots).matched
    records.pop()
    for invalid in (True, 4.0, "4", 0, -1, None):
        records[-1] = dict(original, version=invalid)
        assert not compare(*snapshots).matched


def test_rollback_needs_exact_active_version(snapshots):
    expected, observed = snapshots
    planner = next(row for row in observed if row["role"] == "Planner")
    assert compare(expected, observed).matched
    for key, value in (("version", 5), ("draft", True), ("enabled", False), ("active", False),
                       ("enabled", 1), ("draft", 0), ("active", None)):
        original = planner.pop(key)
        assert not compare(expected, observed).matched
        planner[key] = value
        assert not compare(expected, observed).matched
        planner[key] = original


def test_definition_is_complete_and_type_sensitive(snapshots):
    expected, observed = snapshots
    definition = observed[0]["definition"]
    definition["tools"].reverse()
    assert not compare(expected, observed).matched
    definition["tools"].reverse()
    definition["tools"][0]["strict"] = 1
    assert not compare(expected, observed).matched
    definition["tools"][0]["strict"] = True
    assert compare(expected, observed).matched
    for extra in (None, "", [], {}):
        definition["optional"] = extra
        assert not compare(expected, observed).matched
    del definition["optional"]
    for key in ("instructions", "model", "reasoning", "tools"):
        incomplete = {k: v for k, v in definition.items() if k != key}
        observed[0]["definition"] = expected[-1]["definition"] = incomplete
        assert not compare(expected, observed).matched


def test_absence_is_not_an_acknowledgement_or_failed_lookup(snapshots, capsys):
    expected, observed = snapshots
    role = expected[0]["role"]
    expected[0] = dict(role=role, absent=True)
    assert not compare(expected, observed).matched
    for fields in ({"acknowledged": True}, {"error": "private"}, {"confirmed_absent": 1},
                   {"confirmed_absent": True, "pending": True}):
        observed[-1] = dict(role=role, **fields)
        result = compare(expected, observed)
        assert not result.matched and result.reason and "private" not in result.reason
    observed[-1] = dict(role=role, confirmed_absent=True)
    assert compare(expected, observed).matched
    assert capsys.readouterr() == ("", "")


def test_update_receipt_does_not_confirm_activation(snapshots):
    expected, observed = snapshots
    observed[0]["pending"] = True
    assert not compare(expected, observed).matched
    observed[0] = dict(role=observed[0]["role"], acknowledged=True)
    assert not compare(expected, observed).matched
