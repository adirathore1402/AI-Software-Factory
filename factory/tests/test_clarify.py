import base64
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import clarify
import deploy_agents
import specs
from checks import Problem
from review_replies import spec

PATH = "specs/SPEC-002-r1.md"
TEXT = """# SPEC-002-r1
## Product ask
Make reports easier to read.
## Tests
- A report has a missing price.
"""
GOAL = "Distinguish missing prices from zero."
QUESTIONS = [
    {"kind": "goal", "question": "Should reports distinguish missing prices from zero?", "suggestion": GOAL},
    {"kind": "detail", "question": "What should users see for a missing price?", "suggestion": "Unknown"},
]


@pytest.fixture
def draft(monkeypatch):
    monkeypatch.setenv("GH_REPO", specs.FACTORY_REPO)
    pr = {"user": {"id": 7}, "draft": True, "changed_files": 1, "state": "open", "base": {"ref": "main"},
          "head": {"repo": {"full_name": specs.FACTORY_REPO}, "ref": "proposal", "sha": "abc"}}
    event = {"repository": {"full_name": specs.FACTORY_REPO, "owner": {"id": 7}},
             "sender": {"id": 7}, "pull_request": pr}
    entry = {"path": PATH, "mode": "100644", "sha": "file"}
    reads = {"pulls/1": pr, "pulls/1/files": [{"status": "added", "filename": PATH, "sha": "file"}],
             "git/trees/abc?recursive=1": {"tree": [entry], "truncated": False},
             "git/blobs/file": {"encoding": "base64", "size": len(TEXT),
                                "content": base64.b64encode(TEXT.encode()).decode()}}
    comments = []

    def api(path, *args):
        if args:
            expected = ("issues/comments/9", "PATCH") if comments else ("issues/1/comments", "POST")
            assert (path, args[1]) == expected
            comments[:] = [{"id": 9, "user": {"login": clarify.BOT_LOGIN}, "body": args[-1].removeprefix("body=")}]
        else:
            return reads[path]

    monkeypatch.setattr(clarify, "api", api)
    monkeypatch.setattr(clarify, "api_list", lambda path: comments)
    return SimpleNamespace(pr=pr, event=event, entry=entry, comments=comments)


def planner_example(current, state, label):
    _, planner = deploy_agents.read_agent(deploy_agents.FACTORY / "agents" / "planner.md")
    example = planner.instructions.split(f"{label} draft example:\n", 1)[1].splitlines()

    def contract(agent, prompt):
        mode, payload = prompt.split("\n")
        assert agent == "Planner" and mode == "DRAFT SPEC"
        assert json.loads(payload) == json.loads(example[0])
        return example[1]

    return clarify.proposal(current, state, contract)


def test_pending_answers_are_bound_to_owner_round_and_head(draft, monkeypatch):
    event = draft.event
    current = clarify.snapshot(1, event)
    state = clarify.conversation(current, event)
    monkeypatch.setenv("GITHUB_RUN_ID", "11")
    result = planner_example(current, state, "Unclear")
    assert result == {"questions": QUESTIONS}
    clarify.publish(current, state, result)
    current = clarify.snapshot(1, event)
    assert "Unknown" in current["body"] and GOAL in current["body"]
    assert not clarify.conversation(current, event)
    del event["pull_request"]
    event["comment"] = {"user": {"id": 8}, "body": "/answer 11\n2: Not available"}
    assert not clarify.conversation(current, event)
    event["comment"]["user"]["id"] = 7
    assert not clarify.conversation(dict(current, head="other"), event)
    partial = clarify.conversation(current, event)
    monkeypatch.setenv("GITHUB_RUN_ID", "12")
    remaining = clarify.proposal(current, partial, lambda *_: pytest.fail("Do not regenerate outstanding questions"))
    clarify.publish(current, partial, remaining)
    current = clarify.snapshot(1, event)
    assert len(draft.comments) == 1 and GOAL in current["body"] and "Unknown" not in current["body"]
    assert not clarify.conversation(current, event)
    event["comment"]["body"] = "/answer 12\n1: yes"
    answered = clarify.conversation(current, event)
    planner = Mock(return_value=json.dumps({"tests": ["Missing: Not available.", "Zero: 0."],
                                            "criteria": ["Do not show zero for missing prices."]}))
    result = clarify.proposal(current, answered, planner)
    assert "Not available" in planner.call_args.args[1] and GOAL in planner.call_args.args[1]
    monkeypatch.setattr(clarify.subprocess, "run", lambda *_a, **_kw: pytest.fail("Unexpected write"))
    with pytest.raises(SystemExit, match="Repeated"):
        clarify.publish(current, clarify.conversation(current, event), {"questions": QUESTIONS[1:]})
    assert draft.comments[0]["body"] == current["body"]
    final = specs.parse(PATH, clarify.completed(current, answered, result))
    assert final.ask == GOAL and final.tests == (
        "A report has a missing price.",
        "Owner decision: What should users see for a missing price? Answer: Not available",
    )
    assert final.criteria == {"AC-01": "Do not show zero for missing prices."}


def test_paraphrases_keep_all_owner_decisions_for_independent_review(draft, monkeypatch):
    current = clarify.snapshot(1, draft.event)
    state = clarify.conversation(current, draft.event)
    monkeypatch.setenv("GITHUB_RUN_ID", "13")
    clarify.publish(current, state, {"questions": [
        {"kind": "detail", "question": "Which workflows?", "suggestion": "Only approved workflows on main."},
        {"kind": "detail", "question": "What happens next?", "suggestion": "Wait."},
    ]})
    current = clarify.snapshot(1, draft.event)
    state = clarify.conversation(current, {"repository": draft.event["repository"],
                                           "comment": {"user": {"id": 7}, "body": "/answer 13\n1: yes\n2: Open a PR."}})
    result = {"tests": ["An unapproved workflow cannot run."],
              "criteria": ["Only approved workflows on main can open a PR."]}
    text = clarify.completed(current, state, result)
    tests = specs.parse(PATH, text).tests
    assert "Owner decision: Which workflows? Answer: Only approved workflows on main." in tests
    assert "Owner decision: What happens next? Answer: Open a PR." in tests
    result["criteria"] = ["Any workflow can open a PR."]
    conflict = clarify.completed(current, state, result)
    refs = [(n, phrase) for n, line in enumerate(conflict.splitlines(), 1)
            for phrase in ("Only approved workflows on main", "Any workflow") if phrase in line]
    validator = Mock(return_value=spec("CONTRADICTION", refs, "permission", "An unapproved workflow opens a PR"))
    result, report = specs.validate(validator, conflict)
    assert result == "CONTRADICTION" and "Who may perform the action" in report
    reviewed = validator.call_args.args[1]
    assert "Only approved workflows on main." in reviewed and "Any workflow can open a PR." in reviewed


def test_goal_only_draft_needs_no_example_and_preserves_confirmed_decisions(draft):
    current = clarify.snapshot(1, draft.event)
    goal = "Show Unknown for a missing price and 0 for zero."
    current["request"] = clarify.draft(PATH, f"# SPEC-002-r1\n## Product ask\n{goal}\n")
    state = clarify.conversation(current, draft.event)
    result = planner_example(current, state, "Goal-only")
    text = clarify.completed(current, state, result)
    assert "## Tests" not in text
    spec = specs.submission(PATH, text)
    assert spec.ask == goal and not spec.tests and len(spec.criteria) == 2
    assert clarify.completed(current, state, {"criteria": result["criteria"]}) == text
    result["tests"] = ["Open a report with no price and expect Unknown."]
    assert clarify.completed(current, state, result) == text
    state["answers"] = [{"kind": "detail", "question": "What if missing?", "answer": "Unknown"}]
    updated = specs.submission(PATH, clarify.completed(current, state, result))
    assert updated.tests == ("Owner decision: What if missing? Answer: Unknown",)
    with pytest.raises(SystemExit):
        clarify.completed(current, state, {"tests": [], "criteria": []})


def test_clear_example_in_planner_contract_completes_without_questions(draft):
    current = clarify.snapshot(1, draft.event)
    current["request"] = clarify.draft(PATH, TEXT.replace("Make reports easier to read.", GOAL)
                                       .replace("A report has a missing price.", "Missing: Unknown. Zero: 0."))
    state = clarify.conversation(current, draft.event)
    result = planner_example(current, state, "Clear")
    assert "questions" not in result
    spec = specs.parse(PATH, clarify.completed(current, state, result))
    assert spec.ask == GOAL and spec.criteria and "Unknown" in spec.tests[0]


def test_only_a_single_owner_draft_can_start(draft):
    for field, value in [("draft", False), ("changed_files", 2), ("user", {"id": 8}), ("state", "closed")]:
        assert not clarify.eligible(dict(draft.pr, **{field: value}), 7)
    draft.event["sender"]["id"] = 8
    assert clarify.snapshot(1, draft.event) is None
    draft.event["sender"]["id"] = 7
    draft.entry["mode"] = "120000"
    with pytest.raises(SystemExit, match="regular spec"):
        clarify.snapshot(1, draft.event)


@pytest.mark.parametrize("answered", [False, True])
def test_complete_request_goes_to_build_and_review_not_merge(draft, monkeypatch, answered):
    current = clarify.snapshot(1, draft.event)
    if answered:
        monkeypatch.setenv("GITHUB_RUN_ID", "123")
        clarify.publish(current, clarify.conversation(current, draft.event), {"questions": QUESTIONS})
        current = clarify.snapshot(1, draft.event)
        state = clarify.conversation(current, {"repository": draft.event["repository"],
                                               "comment": {"user": {"id": 7}, "body": "/answer 123\n1: yes\n2: yes"}})
    else:
        current["request"] = clarify.draft(PATH, TEXT.replace("Make reports easier to read.", GOAL)
                                           .replace("A report has a missing price.", "Missing: Unknown. Zero: 0."))
        state = clarify.conversation(current, draft.event)
    planner = Mock(return_value=json.dumps({"tests": ["Missing: Unknown.", "Zero: 0."],
                                            "criteria": ["Never substitute zero."]}))
    result = clarify.proposal(current, state, planner)
    agent, prompt = planner.call_args.args
    assert agent == "Planner" and GOAL in prompt and current["request"]["examples"][0] in prompt
    calls = []

    def run(command, check, **options):
        assert check
        if "graphql" in command:
            commit = json.loads(options["input"])["variables"]["input"]
            assert commit["expectedHeadOid"] == "abc" and commit["branch"]["branchName"] == "proposal"
            addition, = commit["fileChanges"]["additions"]
            assert addition["path"] == PATH
            spec = specs.parse(PATH, base64.b64decode(addition["contents"]).decode())
            assert spec.ask == GOAL
            decisions = [test for test in spec.tests if test.startswith("Owner decision:")]
            assert decisions == (["Owner decision: What should users see for a missing price? Answer: Unknown"]
                                 if answered else [])
            draft.pr["head"]["sha"] = "def"
            return SimpleNamespace(stdout=b'{"data":{"createCommitOnBranch":{"commit":{"oid":"def"}}}}')
        calls.append(command)

    monkeypatch.setattr(clarify.subprocess, "run", run)
    clarify.publish(current, state, result)
    assert calls == [["gh", "pr", "ready", "1"], ["gh", "workflow", "run", "build.yml", "--ref", "proposal"],
                     ["gh", "workflow", "run", "approve.yml", "--ref", "main", "-f", "pr=1", "-f", "revision=def"]]
    if answered:
        comment, = draft.comments
        assert "complete" in comment["body"] and "Pending" not in comment["body"] and "/answer" not in comment["body"]
    else:
        assert not draft.comments


@pytest.mark.parametrize("observed", ["delayed", "stale", "edited", "closed", "ready", "retargeted"])
def test_only_retry_reads_of_the_previous_draft(draft, monkeypatch, observed):
    current = clarify.snapshot(1, draft.event)
    state = clarify.conversation(current, draft.event)
    result = {"tests": ["Missing: Unknown."], "criteria": ["Do not substitute zero."]}
    run = Mock(return_value=SimpleNamespace(stdout=b'{"data":{"createCommitOnBranch":{"commit":{"oid":"def"}}}}'))
    monkeypatch.setattr(clarify.subprocess, "run", run)
    sleep = Mock()
    monkeypatch.setattr("time.sleep", sleep)
    if observed == "delayed":
        sleep.side_effect = lambda _: draft.pr["head"].update(sha="def")
        clarify.publish(current, state, result)
        assert [call.args[0][2] for call in run.call_args_list] == ["graphql", "ready", "run", "run"]
        assert run.call_args.args[0][-1] == "revision=def"
        return

    if observed == "edited":
        draft.pr["head"]["sha"] = "other"
    elif observed == "closed":
        draft.pr["state"] = "closed"
    elif observed == "ready":
        draft.pr["draft"] = False
    elif observed == "retargeted":
        draft.pr["base"]["ref"] = "other"
    with pytest.raises(SystemExit, match="Draft moved|not visible"):
        clarify.publish(current, state, result)
    assert run.call_count == 1 and "graphql" in run.call_args.args[0]
    assert bool(sleep.call_count) == (observed == "stale")


def test_invalid_result_cannot_be_published(draft, monkeypatch):
    current = clarify.snapshot(1, draft.event)
    state = clarify.conversation(current, draft.event)
    monkeypatch.setattr(clarify.subprocess, "run", lambda *_a, **_kw: pytest.fail("Unexpected write"))
    for value in ("", "Text\n## Another section", "person" + "@example.org"):
        with pytest.raises((Problem, SystemExit)):
            clarify.publish(current, state, {"tests": [value], "criteria": ["OK"]})
    state["open"] = QUESTIONS
    with pytest.raises(SystemExit, match="Unanswered"):
        clarify.publish(current, state, {"tests": ["Try it."], "criteria": ["OK"]})
