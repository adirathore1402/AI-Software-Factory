"""Compare supplied release records offline. No provider access or activation authority."""

import re

from specs import FACTORY_REPO

WORKFLOWS = {"app": "release.yml", "agents": "release-agents.yml"}
MAIN = "refs/heads/main"


def _record(record, fields):
    return (type(record) is dict and record.keys() == fields
            and all(type(value) is str for value in record.values()))


def matches(*, target, run, attempt, checkpoint, request, workflow, build, observation) -> bool:
    """Require a fresh checkout and main observation for this exact run attempt and checkpoint."""
    if type(target) is not str or target not in WORKFLOWS:
        return False
    if not all(type(n) is str and re.fullmatch("[1-9][0-9]*", n) for n in (run, attempt, checkpoint)):
        return False
    if type(request) is not dict or type(request.get("event")) is not str:
        return False
    scope = {"repository": FACTORY_REPO, "ref": MAIN, "target": target}
    if request["event"] == "push":
        if not _record(request, scope.keys() | {"event", "after"}):
            return False
        intended = request["after"]
    elif request["event"] == "workflow_dispatch":
        fields = scope.keys() | {"event", "source", "revision"}
        if request.get("source") == "merge":
            if not _record(request, fields | {"confirmed_merge"}) or request["confirmed_merge"] != request["revision"]:
                return False
        elif not _record(request, fields) or request["source"] != "manual":
            return False
        intended = request["revision"]
    else:
        return False
    if not re.fullmatch("[0-9a-f]{40}", intended) or intended == "0" * 40:
        return False
    if any(request[key] != value for key, value in scope.items()):
        return False

    identity = dict(scope, run=run, attempt=attempt)
    release = f"{FACTORY_REPO}/.github/workflows/{WORKFLOWS[target]}@{MAIN}"
    required = (
        (workflow, dict(identity, workflow=release, event=request["event"], revision=intended)),
        (build, dict(identity, workflow=release, job="build", conclusion="success", revision=intended)),
        (observation, dict(identity, checkpoint=checkpoint, checkout=intended, main=intended)),
    )
    return all(_record(actual, expected.keys()) and actual == expected for actual, expected in required)
