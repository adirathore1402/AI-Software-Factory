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
                      {"steps": [{"text": "Step two.", "path": "src/flow.py", "start": 2, "end": 2}]})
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


def test_budget_stops_before_an_extra_read(reader, monkeypatch):
    monkeypatch.setattr(questions, "MAX_READS", 1)
    assert run({"read": ""}, {"read": "src"})[0] == questions.INSUFFICIENT
    reader.assert_awaited_once()
    reader.side_effect = ["x" * 1000]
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
