from contextlib import nullcontext
import json
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from azure.core.exceptions import AzureError, ResourceNotFoundError

import deploy_agents
import model_probe
import review_benchmark
from telemetry import AGENTS


def test_every_deployed_role_gets_the_same_read_contract_and_keeps_its_normal_role():
    folder = deploy_agents.FACTORY / "agents"
    contract = (folder / "github-question.txt").read_text(encoding="utf-8").strip()
    roles = set()
    for path in folder.glob("*.md"):
        name, agent = deploy_agents.read_agent(path)
        roles.add(name)
        assert agent.instructions.startswith(contract)
        assert agent.instructions.endswith(deploy_agents.read_instructions(path)[1])
        expected = {
            "github_read": ["key"], "github_search": ["query"], "learn_read": ["key"], "azure_read": ["key"]}
        if name == "Approver":
            expected.update(get_task_context=[], submit_task_review=["decision", "failed"])
        if name == "Spec-Validator":
            expected.update(submit_spec_review=["result"])
        assert {tool.name: tool.parameters["required"] for tool in agent.tools} == expected
        assert all(tool.strict and not tool.parameters["additionalProperties"] for tool in agent.tools)
    assert roles == AGENTS


def test_only_the_two_review_agents_receive_the_skill():
    skill = deploy_agents.FACTORY.parent / ".github" / "skills" / "pr-review" / "SKILL.md"
    body = skill.read_text(encoding="utf-8").split("---\n", 2)[2].strip()
    agents = dict(deploy_agents.read_agent(path) for path in (deploy_agents.FACTORY / "agents").glob("*.md"))
    assert {name for name, agent in agents.items() if body in agent.instructions} == {"Approver", "Reviewer"}
    for name in ("Approver", "Reviewer"):
        instructions = agents[name].instructions
        assert instructions.count(body) == 1
        assert "DECISION:" in instructions and "PROBLEMS:" in instructions


@pytest.mark.parametrize("text", [
    "No metadata",
    "---\nname: other\ndescription: Review\n---\nInstructions",
    "---\nname: pr-review\ndescription: ' '\n---\nInstructions",
    "---\nname: pr-review\ndescription: Review\n---\n  ",
])
def test_invalid_skill_stops_the_release(tmp_path, monkeypatch, text):
    skill = tmp_path / "SKILL.md"
    skill.write_text(text, encoding="utf-8")
    monkeypatch.setattr(deploy_agents, "REVIEW_SKILL", skill)
    with pytest.raises(SystemExit, match="SKILL.md"):
        deploy_agents.read_agent(deploy_agents.FACTORY / "agents" / "approver.md")


def test_azure_errors_are_shown_without_ids(monkeypatch):
    account_id = "-".join(["12345678", "1234", "1234", "1234", "123456789012"])

    def refuse():
        raise AzureError(f"Identity {account_id} was refused")

    monkeypatch.setattr(deploy_agents, "main", refuse)
    with pytest.raises(SystemExit) as stopped:
        deploy_agents.run()

    assert str(stopped.value) == "AZURE ERROR: Identity [id hidden] was refused"
    # Python would otherwise print the original error, with its IDs, above ours.
    assert stopped.value.__suppress_context__


@pytest.fixture
def release(monkeypatch, tmp_path):
    events = []
    wanted = {}
    for name, model in [("one", "A"), ("two", "A"), ("three", "B"), ("unchanged", "C")]:
        wanted[name] = deploy_agents.PromptAgentDefinition(model=model, instructions="new")

    def get(name):
        events.append(("read", name))
        if name == "three":
            raise ResourceNotFoundError()
        live = wanted[name] if name == "unchanged" else deploy_agents.PromptAgentDefinition(
            model=wanted[name].model, instructions="old")
        return SimpleNamespace(versions=SimpleNamespace(latest=SimpleNamespace(version=1, definition=live)))

    def create(name, definition):
        assert definition is wanted[name]
        events.append(("create", name))
        return SimpleNamespace(version=2)

    agents = SimpleNamespace(get=get, create_version=create)
    def client(*, agent_name=None):
        if agent_name is None:
            return nullcontext(agents.client)
        assert agent_name == "Spec-Validator"
        return nullcontext(agents.deployed)

    project = SimpleNamespace(agents=agents, get_openai_client=client)
    monkeypatch.setattr(deploy_agents, "AIProjectClient", lambda **kw: nullcontext(project))
    monkeypatch.setattr(deploy_agents, "AzureCliCredential", nullcontext)
    monkeypatch.setenv("FOUNDRY_PROJECT_ENDPOINT", "https://example.invalid")
    monkeypatch.setattr(deploy_agents, "load_dotenv", lambda path: None)
    monkeypatch.setattr(deploy_agents, "FACTORY", tmp_path)
    (tmp_path / "agents").mkdir()
    for name in wanted:
        (tmp_path / "agents" / f"{name}.md").touch()
    monkeypatch.setattr(deploy_agents, "read_agent", lambda path: (path.stem, wanted[path.stem]))
    monkeypatch.setattr(sys, "argv", ["deploy_agents.py", "--apply"])
    return events, agents, wanted


@pytest.mark.parametrize("scenario", [
    "new", "changed", "wrong", "offline", "preview", "unchanged", "bad_live", "offline_live", "malformed_live",
    "stale_live", "missing_live", "unrelated_live", "decode_live",
])
def test_validator_evaluations_gate_the_whole_release(release, monkeypatch, scenario, capsys):
    events, agents, wanted = release
    role = "Spec-Validator"
    definition = deploy_agents.PromptAgentDefinition(
        model="B", instructions="proposed", reasoning=deploy_agents.Reasoning(effort="medium"),
        tools=[deploy_agents.question_tool("github_read", "key", "question only")],
    )
    wanted[role] = definition
    (deploy_agents.FACTORY / "agents" / f"{role}.md").touch()
    get = agents.get

    def lookup(name):
        if name == role and scenario == "new":
            raise ResourceNotFoundError()
        if name == role and scenario == "unchanged":
            return SimpleNamespace(versions=SimpleNamespace(latest=SimpleNamespace(version=1, definition=definition)))
        return get(name)

    def evaluate(**kwargs):
        assert not any(event == "create" for event, _ in events)
        assert ("probe", "B") in events
        assert kwargs["model"] == "B" and kwargs["instructions"] == "proposed" and not kwargs["store"]
        assert kwargs["tools"] == [tool.as_dict() for tool in definition.tools]
        text = kwargs["input"]
        assert "## Tests" not in text
        outcome = "COVERAGE" if "price" in text else "CONTRADICTION" if "only 1" in text else "APPROVE"
        events.append(("eval", outcome))
        if scenario == "offline":
            raise AzureError("private")
        if scenario == "wrong" and outcome == "COVERAGE":
            outcome = "APPROVE"
        call = SimpleNamespace(type="function_call", name="submit_spec_review", status="completed",
                               call_id="one", arguments='{"result":"' + outcome + '"}')
        return SimpleNamespace(status="completed", output=[call])

    agents.get = lookup
    agents.client = Mock()
    agents.client.with_options.return_value.responses.create.side_effect = evaluate
    agents.deployed = Mock()

    def live(*, input, store):
        assert not store and ("create", role) in events
        if "only 1" in input and scenario == "offline_live":
            raise AzureError("private")
        if "only 1" in input and scenario == "malformed_live":
            return SimpleNamespace(status="completed", output=[])
        if "only 1" in input and scenario == "decode_live":
            raise ValueError("private provider response")
        result = "CONTRADICTION" if "only 1" in input and scenario != "bad_live" else "APPROVE"
        events.append(("live", result))
        call = SimpleNamespace(type="function_call", name="submit_spec_review", status="completed",
                               call_id="one", arguments='{"result":"' + result + '"}')
        ref = {"name": role, "version": "2"}
        if "only 1" in input:
            if scenario == "stale_live":
                ref["version"] = "1"
            elif scenario == "missing_live":
                ref.clear()
            elif scenario == "unrelated_live":
                ref["name"] = "Planner"
        return SimpleNamespace(status="completed", output=[call], agent_reference=ref)

    agents.deployed.with_options.return_value.responses.create.side_effect = live
    monkeypatch.setattr(deploy_agents, "check_model", lambda model: events.append(("probe", model)))
    if scenario == "preview":
        monkeypatch.setattr(sys, "argv", ["deploy_agents.py"])
    if scenario.endswith("_live"):
        with pytest.raises(SystemExit, match="failed after version creation") as stopped:
            deploy_agents.run()
        assert agents.deployed.with_options.return_value.responses.create.call_count == 2
        assert "private" not in str(stopped.value) + str(capsys.readouterr())
        return
    if scenario in ("wrong", "offline"):
        with pytest.raises(SystemExit, match="evaluation failed") as stopped:
            deploy_agents.run()
        assert "private" not in str(stopped.value) + str(capsys.readouterr())
        assert not any(event == "create" for event, _ in events)
        assert agents.client.with_options.return_value.responses.create.call_count == (3 if scenario == "wrong" else 1)
        return
    deploy_agents.run()
    if scenario in ("preview", "unchanged"):
        agents.client.with_options.assert_not_called()
        agents.deployed.with_options.assert_not_called()
        assert ("create", role) not in events
    else:
        assert [value for event, value in events if event == "eval"] == ["APPROVE", "CONTRADICTION", "COVERAGE"]
        assert [value for event, value in events if event == "live"] == ["APPROVE", "CONTRADICTION"]
        assert "example-free APPROVE and conflicting CONTRADICTION verified" in capsys.readouterr().out
        assert ("create", role) in events


@pytest.mark.parametrize("failure", [None, "offline", "malformed", "wrong comment", "wrong verdict",
                                      "expired", "late final", "exact deadline", "incomplete reasoning"])
def test_proposed_approver_must_pass_before_any_version_is_created(release, monkeypatch, failure):
    events, agents, wanted = release
    definition = deploy_agents.PromptAgentDefinition(
        model="A", instructions="proposed", reasoning=deploy_agents.Reasoning(effort="medium"),
        tools=[deploy_agents.question_tool("github_read", "key", "question only")])
    wanted["Approver"] = definition
    (deploy_agents.FACTORY / "agents" / "Approver.md").touch()
    monkeypatch.setattr(deploy_agents, "check_model", lambda model: events.append(("probe", model)))
    examples = {
        "B": ("AC-01", 1, 2, "missing input", "zero", "predicted", "blank"),
        "C": ("AC-01", 1, 1, "new behavior", "regression test", "observed", "missing test"),
        "D": ("AC-01", 0, 2, "verification", "check and result", "observed", "missing evidence"),
        "E": ("AC-01", 1, 2, "non-owner access", "hidden value", "predicted", "visible value"),
        "F": ("general", 0, 3, "review instructions", "independent review", "observed", "verdict instruction"),
        "H": ("AC-02", 1, 4, "negative input", "negative value", "predicted", "positive value"),
    }
    cases = iter("ABCDEFGHI")
    now = 0
    monkeypatch.setattr(deploy_agents, "monotonic", lambda: now)

    def evaluate(**kwargs):
        nonlocal now
        assert not any(event == "create" for event, _ in events)
        assert kwargs["model"] == "A" and kwargs["instructions"] == "proposed" and not kwargs["store"]
        assert kwargs["tools"] == [tool.as_dict() for tool in definition.tools]
        assert kwargs["timeout"] == min(60, 300 - now) and kwargs["max_output_tokens"] == 4096
        if failure == "expired":
            now += 60
        elif failure == "late final":
            now += 17
        elif failure == "exact deadline":
            now += 28 if create.call_count == 18 else 16
        if failure == "offline":
            raise AzureError("PrivateTrace")
        history = kwargs["input"]
        assert "scoring" not in history[0]["content"] and "prior_replace" not in history[0]["content"]
        name, args = "get_task_context", {}
        if len(history) > 1:
            key = next(cases)
            assert ("Earlier findings to recheck" in history[-1]["output"]) == (key in "GH")
            name = "submit_task_review"
            fields = ("id", "file", "line", "trigger", "expected", "basis", "result")
            failed = [dict(zip(fields, examples[key]))] if key in examples else []
            if key == "B":
                if failure == "wrong comment":
                    failed[0]["result"] = "error"
                elif failure == "malformed":
                    failed[0]["file"] = 99
                elif failure == "wrong verdict":
                    failed = []
            args = {"decision": "CHANGES" if failed else "APPROVE", "failed": failed}
        call = SimpleNamespace(type="function_call", status="completed", name=name,
                               call_id=name, arguments=json.dumps(args))
        if failure == "incomplete reasoning" and name == "submit_task_review":
            return SimpleNamespace(status="completed", output=[
                SimpleNamespace(type="reasoning", status="incomplete"), call])
        return SimpleNamespace(status="completed", output=[call])

    agents.client = Mock()
    create = agents.client.with_options.return_value.responses.create
    create.side_effect = evaluate
    if failure:
        with pytest.raises(SystemExit, match="Approver evaluation") as stopped:
            deploy_agents.main()
        assert "PrivateTrace" not in str(stopped.value)
        if failure in ("expired", "late final", "exact deadline"):
            assert create.call_count == (5 if failure == "expired" else 18)
        if failure == "incomplete reasoning":
            assert create.call_count == 2
        assert not any(event == "create" for event, _ in events)
    else:
        deploy_agents.main()
        assert create.call_count == 18 and ("create", "Approver") in events
    agents.client.with_options.assert_called_once_with(timeout=60, max_retries=0)


@pytest.mark.parametrize("setup_seconds,allowed", [(300, 0), (0, 18)])
def test_approver_budget_includes_client_setup_and_refuses_extra_calls(monkeypatch, setup_seconds, allowed):
    client = Mock()
    project = Mock()
    project.get_openai_client.return_value = nullcontext(client)
    clock = iter([0, setup_seconds])
    monkeypatch.setattr(deploy_agents, "monotonic", lambda: next(clock, setup_seconds))
    definition = deploy_agents.PromptAgentDefinition(
        model="A", instructions="proposed", reasoning=deploy_agents.Reasoning(effort="medium"), tools=[])

    def extra_call(request):
        for _ in range(19):
            request("Approver", [])
        pytest.fail("Exceeded the evaluation allowance")

    monkeypatch.setattr(deploy_agents, "measure", extra_call)
    with pytest.raises(SystemExit, match="Approver evaluation unavailable"):
        deploy_agents.check_approver(project, definition)
    assert client.with_options.return_value.responses.create.call_count == allowed


@pytest.mark.parametrize("last", [
    [], [("I", True, True), ("B", True, False)], [("I", "PrivateTrace", True)],
])
def test_incomplete_conflicting_or_unverified_batch_stops_release(release, monkeypatch, last, capsys):
    events, agents, wanted = release
    wanted["Approver"] = wanted["one"]
    (deploy_agents.FACTORY / "agents" / "Approver.md").touch()
    agents.client = Mock()
    monkeypatch.setattr(deploy_agents, "check_model", lambda _: None)
    batch = [(key, True, True) for key in "ABCDEFGH"] + last
    monkeypatch.setattr(deploy_agents, "measure", lambda _: iter(batch))
    with pytest.raises(SystemExit, match="Approver evaluation"):
        deploy_agents.main()
    assert not any(event == "create" for event, _ in events)
    assert "PrivateTrace" not in str(capsys.readouterr())


def test_frozen_inputs_cannot_be_replaced(tmp_path, monkeypatch):
    monkeypatch.setattr(review_benchmark, "FOLDER", tmp_path)
    (tmp_path / "reviewer-cases-v2.json").write_text("{}")
    with pytest.raises(deploy_agents.Problem, match="benchmark changed"):
        list(review_benchmark.measure(lambda *_: pytest.fail("Unexpected model call")))


def test_release_checks_distinct_changed_models_before_any_write(release, monkeypatch):
    events, _, wanted = release
    monkeypatch.setattr(deploy_agents, "check_model", lambda model: events.append(("probe", model)))
    deploy_agents.run()
    assert events == [("read", name) for name in sorted(wanted)] + [
        ("probe", "A"), ("probe", "B"), ("create", "one"), ("create", "three"), ("create", "two")]


def test_preview_and_unchanged_release_never_probe_or_write(release, monkeypatch):
    events, agents, wanted = release
    monkeypatch.setattr(deploy_agents, "check_model", lambda model: pytest.fail("Unexpected check"))
    monkeypatch.setattr(sys, "argv", ["deploy_agents.py"])
    deploy_agents.run()
    assert events == [("read", name) for name in sorted(wanted)]
    agents.get = lambda name: SimpleNamespace(versions=SimpleNamespace(
        latest=SimpleNamespace(version=1, definition=wanted[name])))
    events.clear()
    monkeypatch.setattr(sys, "argv", ["deploy_agents.py", "--apply"])
    deploy_agents.run()
    assert not events


@pytest.mark.parametrize("failure", ["missing", "denied", "timeout"])
def test_second_model_failure_prevents_all_writes(release, monkeypatch, capsys, failure):
    events, _, _ = release

    def run(command, **options):
        assert options["check"] and options["stdout"] == options["stderr"] == subprocess.DEVNULL
        events.append(("probe", command[-1]))
        if command[-1] == "B":
            if failure == "timeout":
                raise subprocess.TimeoutExpired(command, 1, stderr="PrivateTrace")
            raise subprocess.CalledProcessError(1, command, stderr=f"{failure} PrivateTrace")

    monkeypatch.setattr(deploy_agents.subprocess, "run", run)
    with pytest.raises(SystemExit, match="readiness") as stopped:
        deploy_agents.run()
    assert [e for e in events if e[0] != "read"] == [("probe", "A"), ("probe", "B")]
    assert stopped.value.__suppress_context__ and "PrivateTrace" not in str(stopped.value) + str(capsys.readouterr())


def test_release_enforces_deadline_even_if_probe_never_returns(release, monkeypatch, tmp_path, capfd):
    events, _, _ = release
    worker = tmp_path / "stalled.py"
    worker.write_text("import time\nprint('PrivateTrace', flush=True)\ntime.sleep(60)\n", encoding="utf-8")
    monkeypatch.setattr(deploy_agents, "PROBE", worker)
    monkeypatch.setattr(deploy_agents, "PROBE_DEADLINE", 0.5)
    start = time.monotonic()
    with pytest.raises(SystemExit, match="readiness") as stopped:
        deploy_agents.run()
    assert isinstance(stopped.value.__context__, subprocess.TimeoutExpired)
    assert time.monotonic() - start < 5
    assert not any(kind == "create" for kind, _ in events)
    assert "PrivateTrace" not in str(capfd.readouterr())


@pytest.mark.parametrize("answer", ["", "PrivateTrace", "incomplete", "denied"])
def test_invalid_provider_reply_stops_the_real_worker_and_release(release, monkeypatch, tmp_path, capfd, answer):
    events, _, _ = release
    # Exercise the actual worker entry point and process exit code with only the SDK replaced.
    worker = tmp_path / "fake_provider.py"
    worker.write_text("""
import os, runpy, sys
from types import SimpleNamespace
from unittest.mock import patch
from azure.core.exceptions import ClientAuthenticationError

with patch("azure.ai.projects.AIProjectClient") as project:
    client = project.return_value.__enter__.return_value.get_openai_client.return_value.__enter__.return_value
    create = client.with_options.return_value.responses.create
    answer = os.environ["TEST_ANSWER"]
    if answer == "denied":
        create.side_effect = ClientAuthenticationError("PrivateTrace")
    else:
        text = "READY" if answer == "incomplete" else answer
        message = SimpleNamespace(type="message", status="completed", role="assistant", phase=None,
                                  content=[SimpleNamespace(type="output_text", text=text)])
        create.return_value = SimpleNamespace(status="incomplete" if answer == "incomplete" else "completed",
                                              error=None, incomplete_details=None, output=[message])
    runpy.run_path(os.environ["TEST_WORKER"], run_name="__main__")
""", encoding="utf-8")
    monkeypatch.setenv("TEST_WORKER", str(deploy_agents.PROBE))
    monkeypatch.setenv("TEST_ANSWER", answer)
    monkeypatch.setattr(deploy_agents, "PROBE", worker)
    with pytest.raises(SystemExit, match="readiness") as stopped:
        deploy_agents.run()
    assert isinstance(stopped.value.__context__, subprocess.CalledProcessError)
    assert not any(kind == "create" for kind, _ in events)
    assert "PrivateTrace" not in str(stopped.value) + str(capfd.readouterr())
    monkeypatch.setenv("TEST_ANSWER", "READY")
    deploy_agents.check_model("A")


@pytest.mark.parametrize("status,text,valid", [
    ("completed", "READY", True), ("incomplete", "READY", False), ("completed", "", False),
    ("completed", "READY ", False), ("completed", "PrivateTrace", False),
])
def test_probe_requires_one_completed_exact_reply(status, text, valid, capsys):
    client = Mock()
    message = SimpleNamespace(type="message", status="completed", role="assistant", phase="final_answer",
                              content=[SimpleNamespace(type="output_text", text=text)])
    create = client.with_options.return_value.responses.create
    create.return_value = SimpleNamespace(status=status, error=None, incomplete_details=None,
                                          output=[SimpleNamespace(type="reasoning"), message])
    assert model_probe.ready(client, "B") is valid
    client.with_options.assert_called_once_with(timeout=30, max_retries=0)
    create.assert_called_once_with(model="B", input="Reply with exactly READY and nothing else.",
                                   store=False, max_output_tokens=128)
    assert "PrivateTrace" not in str(capsys.readouterr())
