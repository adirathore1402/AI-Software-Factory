import pytest

from release_identity import matches
from specs import FACTORY_REPO


A, B = "a" * 40, "b" * 40


@pytest.fixture(params=[("app", "release.yml"), ("agents", "release-agents.yml")])
def evidence(request):
    target, name = request.param
    scope = dict(repository=FACTORY_REPO, ref="refs/heads/main", target=target)
    workflow = f"{FACTORY_REPO}/.github/workflows/{name}@refs/heads/main"
    identity = dict(scope, run="20", attempt="2", workflow=workflow)
    return dict(
        target=target, run="20", attempt="2", checkpoint="1",
        request=dict(identity, event="workflow_dispatch", source="merge", revision=A, confirmed_merge=A),
        workflow=dict(identity, event="workflow_dispatch", source="merge", revision=A),
        build=dict(identity, job="build", conclusion="success", revision=A),
        observation=dict(identity, checkpoint="1", checkout=A, main=A),
    )


def test_merge_must_bind_every_commit(evidence):
    assert matches(**evidence)
    for section, field in (("request", "confirmed_merge"), ("request", "revision"),
                           ("workflow", "revision"), ("build", "revision"),
                           ("observation", "checkout"), ("observation", "main")):
        record = evidence[section]
        record[field] = B
        assert not matches(**evidence)
        del record[field]
        assert not matches(**evidence)
        record[field] = A


def test_request_cannot_be_reused_for_another_run_or_attempt(evidence):
    for key, value in (("run", "21"), ("attempt", "3")):
        evidence[key] = value
        for part in ("workflow", "build", "observation"):
            evidence[part][key] = value
        assert not matches(**evidence)
        evidence["request"][key] = value
        assert matches(**evidence)


def test_manual_dispatch_needs_explicit_commit_even_if_all_other_records_agree(evidence):
    request = evidence["request"]
    request["source"] = "manual"
    assert not matches(**evidence)
    del request["confirmed_merge"]
    assert not matches(**evidence)
    evidence["workflow"]["source"] = "manual"
    assert matches(**evidence)
    del request["revision"]
    assert not matches(**evidence)
    for invalid in ("main", A[:7], A.upper(), A + "\n", "0" * 40, None, 1):
        request["revision"] = invalid
        evidence["workflow"]["revision"] = evidence["build"]["revision"] = invalid
        evidence["observation"].update(checkout=invalid, main=invalid)
        assert not matches(**evidence)


def test_push_uses_resulting_commit_and_same_run_build(evidence, capsys):
    request = evidence["request"]
    del request["source"], request["confirmed_merge"], request["revision"]
    request.update(event="push", after=A)
    assert not matches(**evidence)
    evidence["workflow"]["event"] = "push"
    del evidence["workflow"]["source"]
    assert matches(**evidence)
    for section, field, other in (
        ("request", "after", B), ("request", "event", "pull_request"),
        ("request", "repository", "private"), ("workflow", "ref", "refs/heads/other"),
        ("request", "workflow", "other.yml"), ("observation", "workflow", "other.yml"),
        ("workflow", "workflow", "other.yml"), ("workflow", "target", "other"),
        ("build", "run", "21"), ("build", "attempt", "1"), ("build", "job", "other"),
        ("build", "conclusion", "failure"), ("build", "conclusion", "skipped"),
        ("observation", "repository", "other"), ("observation", "run", "1"),
    ):
        changed = dict(evidence[section], **{field: other})
        assert not matches(**dict(evidence, **{section: changed}))
    assert capsys.readouterr() == ("", "")


def test_wait_and_next_activation_need_independent_observations(evidence):
    assert matches(**evidence)
    for checkpoint in ("2", "3"):
        evidence["checkpoint"] = checkpoint
        assert not matches(**evidence)
        assert not matches(**dict(evidence, observation=None))
        current = dict(evidence["observation"], checkpoint=checkpoint, main=B)
        assert not matches(**dict(evidence, observation=current))
        evidence["observation"] = dict(current, main=A)
        assert matches(**evidence)
