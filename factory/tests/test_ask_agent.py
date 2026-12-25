import asyncio
import json
import os
import subprocess
import sys
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import httpx
import pytest

import ask_agent as questions
from checks import Problem
from mcp_clients import azure as azure_mcp
from mcp_clients.github import ReadError


@pytest.mark.parametrize("available", [True, False])
def test_version_command_output_and_exit_status(tmp_path, available):
    script = Path(questions.__file__).resolve()
    driver = """
import runpy, sys
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace as Item
from unittest.mock import AsyncMock, Mock

_, script, available = sys.argv
sys.path.insert(0, str(Path(script).parent))
import dotenv, orchestrator
from mcp_clients import azure

dotenv.load_dotenv = Mock()
azure.project_endpoint = Mock()
azure.lookup = AsyncMock(return_value="Developer version 8",
                         side_effect=None if available == "True" else azure.Unavailable())
read = Item(type="function_call", name="azure_read", arguments='{"key":"version"}', call_id="1")
reply = Item(type="message", phase="final_answer", content=[Item(type="output_text", text='{"version":true}')])
ask = Mock(side_effect=[Item(output=[read]), Item(output=[reply])])
orchestrator.connect = Mock(return_value=nullcontext(ask))
sys.argv = [script, "--azure-version", "Developer"]
runpy.run_path(script, run_name="__main__")
"""
    env = {k: v for k, v in os.environ.items() if k not in {"GITHUB_ACTIONS", "RECORDS", "LEARN_TOPIC"}}
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", driver, script, str(available)],
        cwd=tmp_path, env=env, input="Latest version?\n", capture_output=True, text=True, timeout=30,
    )
    if available:
        assert (result.returncode, result.stdout, result.stderr) == (
            0, "Question: Developer version 8 (live Azure MCP)\n", "",
        )
    else:
        assert (result.returncode, result.stdout, result.stderr) == (
            1, "Question: ", "Azure version unavailable. No fallback used.\n",
        )


def test_connected_project_uses_trusted_clients_and_its_own_product_scope(tmp_path):
    factory = Path(questions.__file__).resolve().parent
    (tmp_path / "factory.toml").write_text('source="lib/app"\ntests="checks"\n', encoding="utf-8")
    allowed = ["lib/app/add.py", "checks/test_add.py"]
    excluded = ["checks/web/test_app.py", "factory/ask_agent.py", "product/src/calculator.py"]
    for name in allowed + excluded:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()

    # Project settings are loaded at import time, before any question is asked.
    probe = """
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import ask_agent, orchestrator, project
clients = (ask_agent.azure_mcp, ask_agent.github_mcp, ask_agent.learn_mcp)
print(json.dumps({
    "roots": [str(Path(c.__file__).resolve().parent) for c in clients],
    "read": sorted(orchestrator.read_files()),
    "write": sorted(p for p in sys.argv[2:] if project.PROJECT.allows(p)),
}))
"""
    output = subprocess.check_output(
        [sys.executable, "-I", "-B", "-c", probe, factory, *allowed, *excluded],
        cwd=tmp_path, env={**os.environ, "PROJECT_DIR": str(tmp_path)}, timeout=30,
    )
    assert json.loads(output) == {
        "roots": [str(factory / "mcp_clients")] * 3,
        "read": sorted(allowed),
        "write": sorted(allowed),
    }


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.setenv("GITHUB_SHA", "a" * 40)
    read = AsyncMock(side_effect=[["src/"], ["flow.py"], "first\nsecond\n"])
    monkeypatch.setattr(questions.github_mcp, "read", read)
    return read


def responses(*replies):
    turns = []
    for i, reply in enumerate(replies):
        if "read" in reply or "search" in reply:
            name, args = (("github_read", {"key": reply["read"]}) if "read" in reply
                          else ("github_search", {"query": reply["search"]}))
            item = SimpleNamespace(type="function_call", name=name, arguments=json.dumps(args), call_id=str(i))
        else:
            text = SimpleNamespace(type="output_text", text=json.dumps(reply))
            item = SimpleNamespace(type="message", phase="final_answer", content=[text])
        turns.append(SimpleNamespace(output=[item]))
    return Mock(side_effect=turns)


def run(*replies, agent="Developer"):
    ask = responses(*replies)
    result = asyncio.run(questions.answer("What happens?", ask, None, agent=agent))
    return result, ask


def azure_turns(*replies, args=None):
    ask = responses({"read": ""}, *replies)
    turns = list(ask.side_effect)
    call = turns[0].output[0]
    call.name = "azure_read"
    call.arguments = json.dumps({"key": "version"} if args is None else args)
    return Mock(side_effect=turns)


@pytest.fixture
def local_project(monkeypatch):
    endpoint = "https://example.invalid"
    monkeypatch.setattr(azure_mcp, "project_endpoint", lambda: endpoint)
    for key in ("GITHUB_ACTIONS", "LEARN_TOPIC", "RECORDS"):
        monkeypatch.delenv(key, raising=False)
    return endpoint


@pytest.mark.parametrize("agent", sorted(questions.AGENTS))
def test_local_version_only_returns_verified_role_and_version(monkeypatch, capsys, agent, local_project):
    metadata = {"name": agent, "versions": {"latest": {"name": agent, "version": "8",
                                                      "definition": "private definition"}}}
    block = SimpleNamespace(type="text", text=json.dumps(metadata))
    session = AsyncMock()
    session.call_tool.return_value = SimpleNamespace(isError=False, content=[block])
    monkeypatch.setattr(azure_mcp, "lookup", lambda role: azure_mcp.read_version(session, role))
    ask = azure_turns({"version": True})
    monkeypatch.setattr(questions.orchestrator, "connect", lambda question: nullcontext(ask))
    result = asyncio.run(questions.local_version(agent, f"Latest version of {agent}? Reference: private-marker"))
    assert "private-marker" not in str(ask.call_args)
    assert result == f"{agent} version 8 (live Azure MCP)"
    assert ask.call_args.args[1][-1]["output"] == f"11 attempts left.\n{agent} version 8"
    tool, request = session.call_tool.await_args.args
    assert tool == "foundry" and request["command"] == "agent_get"
    assert request["parameters"] == {"projectEndpoint": local_project, "agentName": agent}
    assert "private" not in str(request) + str(capsys.readouterr())


@pytest.mark.parametrize("failure", ["denied", "wrong role", "missing", "invalid"])
def test_azure_unavailable_does_not_expose_metadata(monkeypatch, capsys, failure, local_project):
    latest = {"name": "Planner" if failure == "wrong role" else "Developer"}
    if failure != "missing":
        latest["version"] = True if failure == "invalid" else "8"
    data = {"name": "Developer", "versions": {"latest": latest}, "detail": "private marker"}
    session = AsyncMock()
    block = SimpleNamespace(type="text", text=json.dumps(data))
    session.call_tool.return_value = SimpleNamespace(isError=failure == "denied", content=[block])
    monkeypatch.setattr(azure_mcp, "lookup", lambda role: azure_mcp.read_version(session, role))
    monkeypatch.setattr(questions.orchestrator, "connect", lambda question: nullcontext(azure_turns()))
    with pytest.raises(SystemExit, match="Azure version unavailable") as stopped:
        asyncio.run(questions.local_version("Developer", "Latest version?"))
    assert "private" not in str(stopped.value) + str(capsys.readouterr())
    session.call_tool.assert_awaited_once()


def test_azure_questions_reject_other_sources_and_invented_evidence(monkeypatch):
    lookup = AsyncMock()
    monkeypatch.setattr(azure_mcp, "lookup", lookup)

    def query(ask, question="Latest version?", **options):
        return asyncio.run(questions.answer(question, ask, None, agent="Developer", **options))

    assert query(responses({"insufficient": True}), azure=True) == "Insufficient Azure version evidence."
    for text in ("Is deployment healthy?", "What is the latest version of Planner?", "Spec Validator version?",
                 "What is the latest version of Python?", "Your latest Foundry version and health?"):
        ask = azure_turns()
        assert query(ask, text, azure=True) == "Insufficient Azure version evidence."
        ask.assert_not_called()
    for ask in (responses({"version": True}), responses({"read": ""}),
                azure_turns(args={"key": "version", "projectEndpoint": "other"})):
        with pytest.raises(Problem):
            query(ask, azure=True)
    for options in ({}, {"topic": "azure-functions"}, {"records": ["issue:1"], "azure": True}):
        with pytest.raises(Problem):
            query(azure_turns(), **options)
    lookup.assert_not_awaited()


def test_local_mcp_keeps_cli_path_and_selected_profile_without_question(monkeypatch):
    monkeypatch.setenv("PATH", "local-tools")
    monkeypatch.setenv("AZURE_CONFIG_DIR", "selected-profile")
    monkeypatch.setenv("QUESTION", "private marker")
    monkeypatch.setenv("GITHUB_PERSONAL_ACCESS_TOKEN", "not forwarded")
    start = Mock(side_effect=FileNotFoundError)
    monkeypatch.setattr(azure_mcp, "stdio_client", start)
    with pytest.raises(FileNotFoundError):
        asyncio.run(azure_mcp.lookup("Developer"))
    env = start.call_args.args[0].env
    assert env["PATH"] == "local-tools" and env["AZURE_CONFIG_DIR"] == "selected-profile"
    assert env["AZURE_TOKEN_CREDENTIALS"] == azure_mcp.AzureCliCredential.__name__
    assert "QUESTION" not in env and "GITHUB_PERSONAL_ACCESS_TOKEN" not in env


@pytest.mark.parametrize("agent", sorted(questions.AGENTS))
def test_agent_selects_paths_and_only_sees_results_after_each_read(reader, capsys, agent):
    result, ask = run({"read": ""}, {"read": "src"}, {"read": "src/flow.py"},
                      {"steps": [{"text": "Step one.", "path": "src/flow.py", "start": 1, "end": 1},
                                 {"text": "Step two.", "path": "src/flow.py", "start": 2, "end": 2}]}, agent=agent)
    assert [call.args[1] for call in reader.await_args_list] == ["", "src", "src/flow.py"]
    assert all(call.args[0] == agent for call in ask.call_args_list)
    first = ask.call_args_list[0].args[1]
    assert len(first) == 1 and first[0]["content"].startswith("FACTORY QUESTION\n")
    history = ask.call_args.args[1]
    assert history[2]["output"].endswith('["src/"]')
    assert history[-1]["output"].endswith("1: first\n2: second")
    assert history[-1]["call_id"] == history[-2]["call_id"] == "2"
    assert f"/blob/{'a' * 40}/src/flow.py#L2-L2" in result
    assert [line.split(" [")[0] for line in result.splitlines()] == ["1. Step one.", "2. Step two."]
    assert "second" not in capsys.readouterr().out


@pytest.mark.parametrize("path,start,end", [("src", 1, 1), ("other.py", 1, 1),
                                              ("src/flow.py", 0, 1), ("src/flow.py", 2, 3)])
def test_reject_unread_or_invented_lines(reader, path, start, end):
    invalid = {"steps": [{"path": path, "text": "Unsupported.", "start": start, "end": end}]}
    with pytest.raises(Problem, match="Citation"):
        run({"read": ""}, {"read": "src"}, {"read": "src/flow.py"}, invalid, invalid)


def test_no_writes_or_fallback(reader):
    with pytest.raises(Problem):
        run({"write": "file"})
    with pytest.raises(Problem):
        run({"read": "../other"})
    assert run({"insufficient": True})[0] == questions.INSUFFICIENT
    reader.assert_not_awaited()
    reader.side_effect = ReadError("Unavailable")
    with pytest.raises(ReadError):
        run({"read": ""})


def test_empty_file_has_no_citable_line(reader):
    reader.side_effect = [["empty.py"], ""]
    invalid = {"steps": [{"path": "empty.py", "text": "Unsupported.", "start": 1, "end": 1}]}
    with pytest.raises(Problem, match="Citation outside"):
        run({"read": ""}, {"read": "empty.py"}, invalid, invalid)


def test_index_failure_and_rejected_format_can_recover(reader, monkeypatch, capsys):
    search = AsyncMock(side_effect=questions.github_mcp.SearchUnavailable("private failure"))
    monkeypatch.setattr(questions.github_mcp, "search", search)
    step = {"path": "src/flow.py", "start": 1, "end": 1}
    output, ask = run({"search": "flow"}, {"read": ""}, {"read": "src"}, {"read": "src/flow.py"},
                      {"steps": [{**step, "text": "`private answer`"}]},
                      {"steps": [{**step, "text": "Corrected."}]})
    history = ask.call_args.args[1]
    assert "Search unavailable" in history[2]["output"]
    assert "Plain text" in history[-1]["content"]
    assert "Corrected." in output and reader.await_count == 3
    captured = capsys.readouterr().out + json.dumps(history)
    assert "private answer" not in captured and "private failure" not in captured


def test_throttling_retries_only_one_model_turn(reader, monkeypatch):
    sleep = AsyncMock()
    monkeypatch.setattr(questions.asyncio, "sleep", sleep)
    response = httpx.Response(429, request=httpx.Request("GET", "https://example.org"))
    error = questions.RateLimitError("limited", response=response, body=None)
    ask = Mock(side_effect=[responses({"read": ""})(), error, error])
    with pytest.raises(questions.RateLimitError):
        asyncio.run(questions.answer("Check.", ask, None, agent="Planner"))
    sleep.assert_awaited_once()
    reader.assert_awaited_once()
    assert ask.call_args_list[1] == ask.call_args_list[2]


@pytest.mark.parametrize("invalid,error", [("{", json.JSONDecodeError), ('{"wrong":[]}', Problem)])
@pytest.mark.parametrize("corrected", [True, False])
def test_invalid_final_response_has_one_correction(reader, invalid, error, corrected):
    reply = responses({})()
    reply.output[0].content[0].text = invalid
    valid = responses({"steps": [{"text": "Done.", "path": "src/flow.py", "start": 1, "end": 1}]})()
    reads = responses({"read": ""}, {"read": "src"}, {"read": "src/flow.py"})
    ask = Mock(side_effect=[reads(), reads(), reads(), reply, valid if corrected else reply])
    attempt = questions.answer("Check.", ask, None, agent="Planner")
    if corrected:
        assert "src/flow.py#L1-L1" in asyncio.run(attempt)
    else:
        with pytest.raises(error):
            asyncio.run(attempt)
    assert ask.call_count == 5 and reader.await_count == 3


def test_budget_stops_before_an_extra_read(reader, monkeypatch):
    monkeypatch.setattr(questions, "MAX_READS", 1)
    assert run({"read": ""}, {"read": "src"})[0] == questions.ATTEMPTS
    reader.assert_awaited_once()
    reader.side_effect = [["x" * 1000]]
    monkeypatch.setattr(questions, "MAX_CONTEXT", 200)
    assert run({"read": ""})[0] == questions.CONTEXT


@pytest.mark.parametrize("size", [65537, None, -1])
def test_file_size_checked_before_requesting_content(monkeypatch, size):
    monkeypatch.setenv("GITHUB_SHA", "a" * 40)
    monkeypatch.setenv("GITHUB_REPOSITORY", questions.FACTORY_REPO)
    entry = {"name": "large.py", "type": "file", "size": size}
    listing = SimpleNamespace(type="text", text=json.dumps([entry]))
    session = SimpleNamespace(call_tool=AsyncMock(return_value=SimpleNamespace(isError=False, content=[listing])))
    ask = responses({"read": ""}, {"read": "large.py"}, {"insufficient": True})
    assert asyncio.run(questions.answer("Explain it.", ask, session, agent="Reviewer")) == questions.INSUFFICIENT
    session.call_tool.assert_awaited_once()
    assert session.call_tool.await_args.args[1]["path"] == ""


def test_json_that_looks_like_a_listing_is_still_a_file(monkeypatch):
    monkeypatch.setenv("GITHUB_SHA", "a" * 40)
    monkeypatch.setenv("GITHUB_REPOSITORY", questions.FACTORY_REPO)
    listing = '[{"name":"config.json","type":"file","size":60}]'
    content = '[{"name":"target","type":"file","size":10}]'
    session = SimpleNamespace(call_tool=AsyncMock(side_effect=[
        SimpleNamespace(isError=False, content=[SimpleNamespace(type="text", text=value)])
        for value in (listing, content)
    ]))
    ask = responses({"read": ""}, {"read": "config.json"},
                    {"steps": [{"text": "A target.", "path": "config.json", "start": 1, "end": 1}]})
    assert "config.json#L1-L1" in asyncio.run(questions.answer("What is configured?", ask, session, agent="Planner"))
    assert ask.call_args.args[1][-1]["output"].endswith("1: " + content)


def test_unavailable_mcp_stops_before_calling_agent(monkeypatch, tmp_path):
    monkeypatch.setenv("AGENT", "Approver")
    summary = tmp_path / "summary"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setattr(questions.github_mcp, "connect", Mock(side_effect=ReadError("private error")))
    agent = Mock()
    monkeypatch.setattr(questions.orchestrator, "connect", agent)
    with pytest.raises(SystemExit, match=r"^GitHub MCP or agent unavailable\. No fallback used\.$"):
        asyncio.run(questions.main())
    agent.assert_not_called()
    assert not summary.exists()


@pytest.mark.parametrize("key,tool,method,field,url", [
    ("issue:12", "issue_read", "get", "issue_number", "issues/12"),
    ("pr:12", "pull_request_read", "get", "pullNumber", "pull/12"),
    ("checks:12", "pull_request_read", "get_check_runs", "pullNumber", "pull/12/checks"),
])
def test_explicit_live_record_uses_matching_read_and_link(monkeypatch, key, tool, method, field, url):
    monkeypatch.setenv("GITHUB_REPOSITORY", questions.FACTORY_REPO)
    data = {"number": 12, "state": "closed", "total_count": 1, "check_runs": [{"name": "test", "status": "completed"}]}
    result = SimpleNamespace(isError=False, content=[SimpleNamespace(type="text", text=json.dumps(data))])
    session = SimpleNamespace(call_tool=AsyncMock(return_value=result))
    ask = responses({"read": key}, {"steps": [{"text": "Done.", "path": key, "start": 1, "end": 3}]})
    output = asyncio.run(questions.answer("Status?", ask, session, agent="Planner", records=[key]))
    owner, repo = questions.FACTORY_REPO.split("/")
    session.call_tool.assert_awaited_once_with(tool, {"owner": owner, "repo": repo, field: 12, "method": method})
    assert f"[Live {key}](https://github.com/{questions.FACTORY_REPO}/{url})" in output


def test_unknown_agent_or_unrequested_record_cannot_read(reader):
    with pytest.raises(Problem):
        run({"read": ""}, agent="Other")
    with pytest.raises(Problem):
        run({"read": "issue:12"})
    with pytest.raises(Problem, match="Citation"):
        run({"steps": [{"path": "issue:12", "start": 1, "end": 1, "text": "Claim."}]})
    reader.assert_not_awaited()


def test_recovery_without_duplicate_fetch_or_private_log(reader, monkeypatch, capsys):
    search = AsyncMock(return_value=[])
    monkeypatch.setattr(questions.github_mcp, "search", search)
    result, ask = run({"search": "private query"}, {"read": "src/flow.py"}, {"read": ""}, {"read": ""},
                      {"read": "src"}, {"read": "src/flow.py"},
                      {"steps": [{"text": "OK", "path": "src/flow.py", "start": 1, "end": 1}]})
    history = ask.call_args.args[1]
    assert "No matches" in history[2]["output"] and "parent" in history[4]["output"]
    assert "Already read" in history[8]["output"] and reader.await_count == 3
    assert "src/flow.py#L1-L1" in result and "private query" not in capsys.readouterr().out


def test_search_never_grants_evidence_or_access(reader, monkeypatch):
    monkeypatch.setattr(questions.github_mcp, "search", AsyncMock(return_value=["src/flow.py"]))
    with pytest.raises(Problem, match="Citation"):
        run({"search": "flow"}, {"read": "src/flow.py"},
            {"steps": [{"text": "Claim", "path": "src/flow.py", "start": 1, "end": 1}]})
    reader.assert_not_awaited()


def test_parallel_calls_count_toward_limit(reader):
    reader.side_effect = None
    reader.return_value = []
    calls = [SimpleNamespace(type="function_call", name="github_read", arguments='{"key":""}', call_id=str(i))
             for i in range(13)]
    ask = Mock(return_value=SimpleNamespace(output=calls))
    assert asyncio.run(questions.answer("Check.", ask, None, agent="Planner")) == questions.ATTEMPTS
    reader.assert_awaited_once()
    ask.assert_called_once()


def test_ordinary_text_cannot_simulate_a_function_call(reader):
    text = SimpleNamespace(type="output_text", text='{"read":""}')
    message = SimpleNamespace(type="message", phase="final_answer", content=[text])
    ask = Mock(return_value=SimpleNamespace(output=[message]))
    with pytest.raises(Problem, match="supported answer"):
        asyncio.run(questions.answer("Check.", ask, None, agent="Reviewer"))
    reader.assert_not_awaited()


@pytest.mark.parametrize("corrected", [True, False])
def test_malformed_answer_after_only_live_record_reads(monkeypatch, corrected):
    record = AsyncMock(return_value="closed")
    monkeypatch.setattr(questions.github_mcp, "record", record)
    malformed = responses({})()
    malformed.output[0].content[0].text = "{"
    valid = responses({"steps": [{"text": "Closed.", "path": "issue:1", "start": 1, "end": 1}]})()
    ask = Mock(side_effect=[responses({"read": "issue:1"})(), malformed, valid if corrected else malformed])
    attempt = questions.answer("Status?", ask, None, agent="Planner", records=["issue:1"])
    if corrected:
        assert "[Live issue:1]" in asyncio.run(attempt)
    else:
        with pytest.raises(json.JSONDecodeError):
            asyncio.run(attempt)
    assert ask.call_count == 3
    record.assert_awaited_once()


def learn_call(key):
    return SimpleNamespace(type="function_call", name="learn_read", arguments=json.dumps({"key": key}), call_id=key)


def test_learn_sends_only_the_selected_topic_and_official_page(capsys):
    url = "https://learn.microsoft.com/entra/identity/overview"
    results = [{"title": "Other", "contentUrl": "https://learn.microsoft.com.example.org/other"},
               {"title": "Overview", "contentUrl": url + "#intro"}]
    search = SimpleNamespace(isError=False, structuredContent={"results": results})
    page = SimpleNamespace(isError=False, content=[SimpleNamespace(type="text", text="Example page")])
    session = SimpleNamespace(call_tool=AsyncMock(side_effect=[search, page]))
    calls = [learn_call(key) for key in ("search", "learn:2", "learn:1", "learn:1")]
    final = responses({"steps": [{"path": "learn:1", "text": "private marker", "start": 1, "end": 1}]})()
    ask = Mock(side_effect=[SimpleNamespace(output=calls), final])
    result = asyncio.run(questions.answer("private marker", ask, session, agent="Planner", topic="managed-identities"))
    assert url in result and "Example page" in result
    assert "private marker" not in result + capsys.readouterr().out
    assert [call.args for call in session.call_tool.await_args_list] == [
        ("microsoft_docs_search", {"query": "What are managed identities for Azure resources"}),
        ("microsoft_docs_fetch", {"url": url})]


def test_learn_rejects_mixed_sources_unread_citations_and_missing_service(monkeypatch):
    with pytest.raises(Problem):
        asyncio.run(questions.answer("Question", Mock(), None, agent="Planner", records=["pr:1"], topic="azure-functions"))
    ask = responses({"steps": [{"path": "learn:1", "text": "Answer.", "start": 1, "end": 1}]})
    with pytest.raises(Problem, match="Citation"):
        asyncio.run(questions.answer("Question", ask, None, agent="Planner", topic="azure-functions"))
    monkeypatch.setenv("AGENT", "Planner")
    monkeypatch.setenv("LEARN_TOPIC", "azure-functions")
    monkeypatch.setattr(questions.learn_mcp, "connect", Mock(side_effect=questions.learn_mcp.Unavailable()))
    with pytest.raises(SystemExit, match="Microsoft Learn unavailable"):
        asyncio.run(questions.main())


def test_large_page_stops_remaining_parallel_fetches():
    results = [{"title": key, "contentUrl": "https://learn.microsoft.com/" + key} for key in ("one", "two")]
    search = SimpleNamespace(isError=False, structuredContent={"results": results})
    page = SimpleNamespace(isError=False, content=[SimpleNamespace(type="text", text="x" * 80001)])
    session = SimpleNamespace(call_tool=AsyncMock(side_effect=[search, page]))
    calls = [learn_call(key) for key in ("search", "learn:1", "learn:2")]
    ask = Mock(return_value=SimpleNamespace(output=calls))
    result = asyncio.run(questions.answer("Check.", ask, session, agent="Planner", topic="azure-functions"))
    assert result == questions.CONTEXT and session.call_tool.await_count == 2
    ask.assert_called_once()


def test_learn_cannot_answer_live_deployment_status(reader):
    ask = responses({"insufficient": True})
    session = SimpleNamespace(call_tool=AsyncMock())
    question = "Is the production deployment running now?"
    output = asyncio.run(questions.answer(question, ask, session, agent="Reviewer", topic="azure-functions"))
    assert output == "Insufficient evidence in Microsoft Learn."
    assert json.loads(ask.call_args.args[1][0]["content"].split("\n", 1)[1])["learn_topic"] == "azure-functions"
    reader.assert_not_awaited()
    session.call_tool.assert_not_awaited()
    with pytest.raises(Problem, match="Expected a Learn read"):
        asyncio.run(questions.answer(question, responses({"read": ""}), session,
                                     agent="Reviewer", topic="azure-functions"))
    reader.assert_not_awaited()


def test_answer_must_cite_each_requested_record(monkeypatch):
    record = AsyncMock(return_value="open")
    monkeypatch.setattr(questions.github_mcp, "record", record)
    pr = {"text": "Open.", "path": "pr:1", "start": 1, "end": 1}
    incomplete = {"steps": [pr]}
    ask = responses({"read": "pr:1"}, incomplete, incomplete)
    with pytest.raises(Problem, match="Missing selected record"):
        asyncio.run(questions.answer("Status?", ask, None, agent="Reviewer", records=["pr:1", "checks:1"]))
    checks = {"text": "Pending.", "path": "checks:1", "start": 1, "end": 1}
    record.side_effect = ["open", "pending"]
    ask = responses({"read": "pr:1"}, incomplete, {"read": "checks:1"}, {"steps": [pr, checks]})
    result = asyncio.run(questions.answer("Status?", ask, None, agent="Reviewer", records=["pr:1", "checks:1"]))
    assert "[Live pr:1]" in result and "[Live checks:1]" in result
