import subprocess
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock
from types import SimpleNamespace

import pytest

import spec_issues as jobs
from specs import Spec, parse

SPEC = Spec("SPEC-002-r1", "Record the revision.", {"AC-01": "Keep A.", "AC-02": "Show B."},
            {"T01": ["AC-01"], "T02": ["AC-02"]})


@pytest.fixture
def github(monkeypatch):
    state = SimpleNamespace(tags={}, issues=[], lost=False, writes=0, start=None)
    lock = Lock()

    def api(path, *args):
        if path.startswith("git/matching-refs/"):
            with lock:
                result = [{"ref": tag, "object": {"sha": sha}} for tag, sha in state.tags.items()
                          if tag.startswith(path.replace("git/matching-refs/", "refs/"))]
            if state.start and not result:
                state.start.wait(timeout=5)
            return result
        if path == "git/refs":
            tag = args[3].removeprefix("ref=")
            with lock:
                if tag in state.tags:
                    raise subprocess.CalledProcessError(1, "gh")
                state.tags[tag] = args[5].removeprefix("sha=")
            return
        if path == "issues":
            state.writes += 1
            item = {"number": state.writes, "id": state.writes + 10, "user": {"login": jobs.BOT_LOGIN},
                    "body": args[-1].removeprefix("body=")}
            state.issues.append(item)
            if state.lost:
                raise TimeoutError()
            return item
        if path.startswith("issues/"):
            return state.issues[int(path.split("/")[1]) - 1]
        pytest.fail(path)

    monkeypatch.setattr(jobs, "api", api)
    monkeypatch.setattr(jobs, "api_list", lambda path: list(state.issues))
    return state


def test_simultaneous_empty_reads_only_one_post(github):
    github.start = Barrier(2)
    with ThreadPoolExecutor(2) as pool:
        calls = [pool.submit(jobs.handoff, SPEC, "abc", "T01") for _ in range(2)]
        assert [call.result() for call in calls] == [1, 1]
    assert github.writes == 1


def test_partial_batch_reuses_closed_issue_without_trusting_edits(github):
    jobs.handoff(SPEC, "abc", "T01")
    first = github.issues[0]
    assert SPEC.ask in first["body"] and "AC-01: Keep A." in first["body"] and "AC-02" not in first["body"]
    assert "/blob/abc/specs/SPEC-002-r1.md" in first["body"]
    first.update(state="closed", title="renamed", body="edited")
    assert [jobs.handoff(SPEC, "abc", task) for task in SPEC.tasks] == [1, 2]
    assert github.writes == 2 and first["state"] == "closed"


@pytest.mark.parametrize("with_examples", [True, False])
def test_plain_request_replay_and_review_keep_approved_examples(github, monkeypatch, with_examples):
    examples = """## Tests
- Start on A. Expect A.
- Publish B. Still expect A.
""" if with_examples else ""
    spec = parse("specs/SPEC-002-r1.md", f"""# SPEC-002-r1
## Product ask
Show the tested version.
{examples}## Acceptance criteria
- Show A.
- Keep A after B.
""")
    assert jobs.handoff(spec, "abc", "T01") == 1
    issue, = github.issues
    assert ("Tests:" in issue["body"]) == with_examples
    expected = [spec.ask, *spec.tests, "AC-01: Show A.", "AC-02: Keep A after B."]
    positions = [issue["body"].index(line) for line in expected]
    assert positions == sorted(positions)
    issue.update(state="open", body="Use B instead.")
    assert jobs.handoff(spec, "abc", "T01") == 1 and github.writes == 1
    monkeypatch.setattr(jobs, "tracked", lambda key, task: ("abc", 1))
    monkeypatch.setattr(jobs, "load_spec", lambda key, ref: spec if ref == "abc" else None)
    monkeypatch.setattr(jobs, "active", lambda spec, sha: None)
    branch = "task/SPEC-002-r1/T01"
    body = "Closes #1\n- AC-01: Saw A."
    with pytest.raises(SystemExit, match="Missing evidence for AC-02"):
        jobs.task_context(branch, body, {"README.md"})
    context = jobs.task_context(branch, body + "\n- AC-02: Still saw A.", {"README.md"})
    assert issue["body"] not in context
    assert ("Tests:" in context) == with_examples
    positions = [context.index(line) for line in expected]
    assert positions == sorted(positions)


@pytest.mark.parametrize("matches", [0, 1, 2])
def test_reconcile_after_response_loss_without_a_second_post(github, monkeypatch, matches):
    monkeypatch.setattr(jobs.time, "sleep", lambda _: None)
    github.lost = True
    with pytest.raises(TimeoutError):
        jobs.handoff(SPEC, "abc", "T01")
    github.issues *= matches
    if matches == 1:
        assert jobs.handoff(SPEC, "abc", "T01") == 1
    else:
        with pytest.raises(SystemExit, match="Blocked"):
            jobs.handoff(SPEC, "abc", "T01")
    assert github.writes == 1


def test_storage_failure_cannot_create_issue(github, monkeypatch):
    def unavailable(*args):
        raise ConnectionError()

    monkeypatch.setattr(jobs, "reserve", unavailable)
    with pytest.raises(ConnectionError):
        jobs.handoff(SPEC, "abc", "T01")
    assert github.writes == 0


def test_unmerged_and_replaced_specs_cannot_dispatch(monkeypatch):
    monkeypatch.setattr(jobs, "api", lambda path: {"merged": False})
    with pytest.raises(SystemExit, match="automated"):
        jobs.approved_spec("64")
    tree = [{"path": f"specs/SPEC-002-r{n}.md"} for n in (1, 2)]
    monkeypatch.setattr(jobs, "api", lambda path: {"truncated": False, "tree": tree})
    with pytest.raises(SystemExit, match="superseded"):
        jobs.active(SPEC, "abc")


def test_completed_draft_needs_a_trusted_review_for_its_exact_head():
    run = {"event": "workflow_dispatch", "path": ".github/workflows/approve.yml", "head_branch": "main",
           "actor": {"login": jobs.BOT_LOGIN}, "display_title": "Check spec 42 at abc"}
    assert jobs.trusted_review(run, "42", "abc")
    assert not jobs.trusted_review(run, "42", "other")
    assert not jobs.trusted_review(run, "43", "abc")
    for change in ({"actor": {"login": "other"}}, {"head_branch": "branch"}, {"path": "other"}):
        assert not jobs.trusted_review(run | change, "42", "abc")
    standard = {"event": "pull_request_target", "head_sha": "abc", "path": run["path"]}
    assert jobs.trusted_review(standard, "42", "abc")
    assert not jobs.trusted_review(standard, "42", "other")


def test_review_uses_pinned_task_and_requires_all_evidence(monkeypatch):
    branch = "task/SPEC-002-r1/T01"
    paths = {"factory/review_pr.py"}
    body = "Closes #32\n- AC-01: Revision test passed, showing A."
    monkeypatch.setattr(jobs, "tracked", lambda key, task: ("abc", 32))
    monkeypatch.setattr(jobs, "load_spec", lambda key, ref: SPEC if ref == "abc" else None)
    monkeypatch.setattr(jobs, "active", lambda spec, sha: None)
    monkeypatch.setattr(jobs, "api", lambda path: {"state": "open", "body": "Edited requirement"})
    assert jobs.task_context(branch, body, paths) == "SPEC-002-r1 / T01: Record the revision.\nAC-01: Keep A."
    with pytest.raises(SystemExit, match="Missing evidence for AC-01"):
        jobs.task_context(branch, "Closes #32\n<!-- - AC-01: hidden -->", paths)
    with pytest.raises(SystemExit, match="Closes #32"):
        jobs.task_context(branch, body.replace("#32", "#33"), paths)
    with pytest.raises(SystemExit, match="tracked task"):
        jobs.task_context("feature/change", body, paths)
    assert jobs.task_context("agent/issue-1", "", {"product/src/app.py"}) == ""


def test_replacement_links_all_prior_work_and_only_closes_unfinished_tasks(github, monkeypatch):
    replacement = parse("specs/SPEC-002-r2.md", """# SPEC-002-r2
## Product ask
Show the tested version.
## Tests
- Run on A. Expect A.
## Acceptance criteria
- Show A.
""")
    monkeypatch.setattr(jobs, "load_spec", lambda key, ref: SPEC)
    monkeypatch.setattr(jobs, "tracked", lambda key, task: ("abc", {"T01": 31, "T02": 32}[task]))
    writes = []
    original = jobs.api

    def api(path, *args):
        if path in ("issues/31", "issues/32"):
            if args:
                writes.append((path, args))
            return {"state": "open" if path == "issues/31" else "closed"}
        return original(path, *args)

    monkeypatch.setattr(jobs, "api", api)
    numbers = jobs.supersede(replacement)
    [(path, args)] = writes
    assert path == "issues/31" and "state=closed" in args and "state_reason=not_planned" in args
    assert "superseded by SPEC-002-r2" in args[-1]
    jobs.handoff(replacement, "def", "T01", numbers)
    assert "Previous tasks: #31, #32" in github.issues[0]["body"]
