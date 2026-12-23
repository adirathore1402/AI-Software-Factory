import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

import ask_developer as questions
from checks import Problem
from github_mcp import ReadError


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.setenv("GITHUB_SHA", "a" * 40)
    read = AsyncMock(side_effect=[["src/"], ["flow.py"], "first\nsecond\n"])
    monkeypatch.setattr(questions.github_mcp, "read", read)
    return read


def run(*replies):
    ask = Mock(side_effect=[json.dumps(reply) for reply in replies])
    result = asyncio.run(questions.answer("What happens?", ask, None))
    return result, ask


def test_developer_selects_paths_and_only_sees_results_after_each_read(reader, capsys):
    result, ask = run({"read": ""}, {"read": "src"}, {"read": "src/flow.py"},
                      {"steps": [{"text": "Step one.", "path": "src/flow.py", "start": 1, "end": 1},
                                 {"text": "Step two.", "path": "src/flow.py", "start": 2, "end": 2}]})
    assert [call.args[1] for call in reader.await_args_list] == ["", "src", "src/flow.py"]
    requests = []
    for call in ask.call_args_list:
        name, message = call.args
        mode, data = message.split("\n", 1)
        assert name == "Developer" and mode == "FACTORY QUESTION"
        requests.append(json.loads(data)["reads"])
    assert not requests[0] and requests[1] == {"": ["src/"]}
    assert requests[-1]["src/flow.py"] == "1: first\n2: second"
    assert f"/blob/{'a' * 40}/src/flow.py#L2-L2" in result
    assert [line.split(" [")[0] for line in result.splitlines()] == ["1. Step one.", "2. Step two."]
    assert "second" not in capsys.readouterr().out


@pytest.mark.parametrize("path,start,end", [("src", 1, 1), ("other.py", 1, 1),
                                              ("src/flow.py", 0, 1), ("src/flow.py", 2, 3)])
def test_reject_unread_or_invented_lines(reader, path, start, end):
    with pytest.raises(Problem, match="Citation"):
        run({"read": ""}, {"read": "src"}, {"read": "src/flow.py"},
            {"steps": [{"path": path, "text": "Unsupported.", "start": start, "end": end}]})


def test_no_writes_or_fallback(reader):
    with pytest.raises(Problem):
        run({"write": "file"})
    assert run({"read": "other/repo"})[0] == questions.INSUFFICIENT
    assert run({"insufficient": True})[0] == questions.INSUFFICIENT
    reader.assert_not_awaited()
    reader.side_effect = ReadError("Unavailable")
    with pytest.raises(ReadError):
        run({"read": ""})


def test_empty_file_has_no_citable_line(reader):
    reader.side_effect = [["empty.py"], ""]
    with pytest.raises(Problem, match="Citation outside"):
        run({"read": ""}, {"read": "empty.py"},
            {"steps": [{"text": "Unsupported.", "path": "empty.py", "start": 1, "end": 1}]})


def test_budget_stops_before_an_extra_read(reader, monkeypatch):
    monkeypatch.setattr(questions, "MAX_READS", 1)
    assert run({"read": ""}, {"read": "src"})[0] == questions.INSUFFICIENT
    reader.assert_awaited_once()
    reader.side_effect = [["x" * 1000]]
    monkeypatch.setattr(questions, "MAX_CONTEXT", 200)
    assert run({"read": ""})[0] == questions.INSUFFICIENT


@pytest.mark.parametrize("size", [65537, None, -1])
def test_file_size_checked_before_requesting_content(monkeypatch, size):
    monkeypatch.setenv("GITHUB_SHA", "a" * 40)
    monkeypatch.setenv("GITHUB_REPOSITORY", questions.FACTORY_REPO)
    entry = {"name": "large.py", "type": "file", "size": size}
    listing = SimpleNamespace(type="text", text=json.dumps([entry]))
    session = SimpleNamespace(call_tool=AsyncMock(return_value=SimpleNamespace(isError=False, content=[listing])))
    ask = Mock(side_effect=['{"read":""}', '{"read":"large.py"}'])
    assert asyncio.run(questions.answer("Explain it.", ask, session)) == questions.INSUFFICIENT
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
    ask = Mock(side_effect=['{"read":""}', '{"read":"config.json"}',
                            '{"steps":[{"text":"A target.","path":"config.json","start":1,"end":1}]}'])
    assert "config.json#L1-L1" in asyncio.run(questions.answer("What is configured?", ask, session))
    assert json.loads(ask.call_args.args[1].split("\n", 1)[1])["reads"]["config.json"] == "1: " + content


def test_unavailable_mcp_stops_before_calling_developer(monkeypatch, tmp_path):
    summary = tmp_path / "summary"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setattr(questions.github_mcp, "connect", Mock(side_effect=ReadError("private error")))
    agent = Mock()
    monkeypatch.setattr(questions.orchestrator, "connect", agent)
    with pytest.raises(SystemExit, match=r"^GitHub MCP or agent unavailable\. No fallback used\.$"):
        asyncio.run(questions.main())
    agent.assert_not_called()
    assert not summary.exists()
