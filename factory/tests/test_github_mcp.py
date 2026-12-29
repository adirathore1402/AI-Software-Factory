import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from mcp.types import ErrorData

import github_mcp
from mcp_clients import github as mcp


@pytest.mark.parametrize("failure", ["missing", "schema", "protocol", "missing_search", None])
def test_connection_contract(monkeypatch, failure):
    monkeypatch.setenv("GITHUB_PERSONAL_ACCESS_TOKEN", "test-only")
    transport = MagicMock()
    transport.return_value.__aenter__.return_value = ("in", "out")
    monkeypatch.setattr(mcp, "stdio_client", transport)
    client = MagicMock()
    session = AsyncMock()
    client.return_value.__aenter__.return_value = session
    monkeypatch.setattr(mcp, "ClientSession", client)
    fields = dict.fromkeys(["owner", "repo", "path", "ref"], {})
    if failure == "schema":
        del fields["ref"]
    tool = SimpleNamespace(name="get_file_contents", inputSchema={"properties": fields})
    session.list_tools.return_value = SimpleNamespace(tools=[] if failure == "missing" else [tool])
    if failure == "protocol":
        session.initialize.side_effect = mcp.McpError(ErrorData(code=-32603, message="private error"))

    async def open_session():
        async with mcp.connect(discovery=failure == "missing_search") as opened:
            assert opened is session

    if failure:
        with pytest.raises(mcp.ReadError, match="^GitHub MCP (protocol failure|content tool unavailable)$"):
            asyncio.run(open_session())
    else:
        asyncio.run(open_session())
    server = transport.call_args.args[0]
    tools = "get_file_contents,search_code" if failure == "missing_search" else "get_file_contents"
    assert server.args == ["stdio", "--read-only", "--tools", tools]
    assert server.env == {"GITHUB_PERSONAL_ACCESS_TOKEN": os.environ["GITHUB_PERSONAL_ACCESS_TOKEN"]}
    session.call_tool.assert_not_awaited()


@pytest.fixture
def session(monkeypatch):
    monkeypatch.setenv("GITHUB_SHA", "a" * 40)
    monkeypatch.setenv("GITHUB_REPOSITORY", mcp.FACTORY_REPO)
    root = SimpleNamespace(type="text", text='[{"name":"README.md","type":"file","size":15}]')
    file = SimpleNamespace(type="resource", resource=SimpleNamespace(text="private fixture"))
    return SimpleNamespace(call_tool=AsyncMock(side_effect=[
        SimpleNamespace(isError=False, content=[item]) for item in (root, file)
    ]))


def test_check_uses_two_scoped_reads_and_logs_no_content(session, capsys):
    asyncio.run(mcp.check(session, "private fixture"))
    owner, repo = mcp.FACTORY_REPO.split("/")
    assert [c.args for c in session.call_tool.call_args_list] == [
        ("get_file_contents", {"owner": owner, "repo": repo, "ref": "a" * 40, "path": path})
        for path in ("", "README.md")
    ]
    output = capsys.readouterr().out
    assert "private fixture" not in output and "a" * 40 in output


@pytest.mark.parametrize("root,content,code,output", [
    (["README.md"], "same", 0, "get_file_contents: / and README.md verified at " + "a" * 40),
    (["README.md"], "different", 1, "GitHub MCP README mismatch"),
    ([], "same", 1, "GitHub MCP root missing README"),
])
def test_github_command_without_azure(tmp_path, root, content, code, output):
    # A fresh interpreter cannot reuse the Azure modules loaded by the question tests.
    script = Path(github_mcp.__file__).resolve()
    (tmp_path / "README.md").write_text("same", encoding="utf-8")
    driver = """
import json, runpy, sys
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import AsyncMock

script, root, content = sys.argv[1:]
sys.modules["azure"] = None
sys.path.insert(0, str(Path(script).parent))
from mcp_clients import github
github.connect = lambda: nullcontext(None)
github.read = AsyncMock(side_effect=[json.loads(root), content])
runpy.run_path(script, run_name="__main__")
"""
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", driver, script, json.dumps(root), content],
        cwd=tmp_path, env={**os.environ, "GITHUB_SHA": "a" * 40, "GITHUB_PERSONAL_ACCESS_TOKEN": ""},
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == code
    assert (result.stdout, result.stderr) == (("", output + "\n") if code else (output + "\n", ""))


def test_search_limits_scope_and_only_returns_paths(session):
    for query in ("repo:other/repo", 'term" OR other', ""):
        with pytest.raises(mcp.ReadError):
            asyncio.run(mcp.search(session, query))
    session.call_tool.assert_not_called()
    body = '{"items":[{"path":"file.py","repository":"%s","text_matches":["private"]}]}'
    session.call_tool.side_effect = [SimpleNamespace(isError=False, content=[
        SimpleNamespace(type="text", text=body % repo)]) for repo in (mcp.FACTORY_REPO, "other/repo")]
    assert asyncio.run(mcp.search(session, "flow")) == ["file.py"]
    session.call_tool.assert_awaited_once_with("search_code", {
        "query": f'"flow" repo:{mcp.FACTORY_REPO}', "perPage": 8})
    with pytest.raises(mcp.ReadError):
        asyncio.run(mcp.search(session, "flow"))


def test_only_index_refusal_is_recoverable(session):
    session.call_tool.side_effect = [SimpleNamespace(isError=True)]
    with pytest.raises(mcp.SearchUnavailable):
        asyncio.run(mcp.search(session, "handoff"))


@pytest.mark.parametrize("repo", [mcp.FACTORY_REPO, "other/repo", None])
def test_search_repository_object_must_identify_the_factory(session, repo):
    item = {"path": "factory/specs.py", "repository": {"full_name": repo}}
    text = json.dumps({"items": [item]})
    session.call_tool.side_effect = [SimpleNamespace(isError=False, content=[SimpleNamespace(type="text", text=text)])]
    if repo == mcp.FACTORY_REPO:
        assert asyncio.run(mcp.search(session, "specs")) == ["factory/specs.py"]
    else:
        with pytest.raises(mcp.ReadError, match="scope"):
            asyncio.run(mcp.search(session, "specs"))


def test_read_plain_file_and_timeout(session, monkeypatch):
    session.call_tool.side_effect = [SimpleNamespace(isError=False, content=[SimpleNamespace(type="text", text="# Title")])]
    assert asyncio.run(mcp.read(session, "README.md")) == "# Title"
    monkeypatch.setattr(mcp, "connect", lambda: (_ for _ in ()).throw(TimeoutError("private error")))
    with pytest.raises(SystemExit, match="^GitHub MCP verification timed out$"):
        asyncio.run(github_mcp.main())


@pytest.mark.parametrize("path", [{"tool": "create_issue"}, {"repo": "other"}, {"sha": "main"}])
def test_no_tool_or_scope_override(session, path):
    with pytest.raises(mcp.ReadError):
        asyncio.run(mcp.read(session, path))
    session.call_tool.assert_not_called()


def test_no_fallback_on_failure_or_mismatch(session):
    with pytest.raises(mcp.ReadError, match="mismatch"):
        asyncio.run(mcp.check(session, "different"))
    session.call_tool.side_effect = [SimpleNamespace(isError=True)]
    with pytest.raises(mcp.ReadError, match="read failed"):
        asyncio.run(mcp.check(session, "private fixture"))


def test_invalid_scope_never_reaches_server(session, monkeypatch):
    for path in ("../README.md", "/README.md", "README.md?ref=main"):
        with pytest.raises(mcp.ReadError):
            asyncio.run(mcp.read(session, path))
    monkeypatch.setenv("GITHUB_SHA", "main")
    with pytest.raises(mcp.ReadError):
        asyncio.run(mcp.read(session, "README.md"))
    monkeypatch.setenv("GITHUB_SHA", "a" * 40)
    monkeypatch.setenv("GITHUB_REPOSITORY", "other/repo")
    with pytest.raises(mcp.ReadError):
        asyncio.run(mcp.read(session, "README.md"))
    session.call_tool.assert_not_called()


def test_record_scope_and_responses_fail_closed(session, monkeypatch):
    for key in ("issue:2", "other/repo:1", "write:1", "pr:1"):
        with pytest.raises(mcp.ReadError):
            asyncio.run(mcp.record(session, key, ["issue:1"]))
    monkeypatch.setenv("GITHUB_REPOSITORY", "other/repo")
    with pytest.raises(mcp.ReadError):
        asyncio.run(mcp.record(session, "issue:1", ["issue:1"]))
    session.call_tool.assert_not_called()


@pytest.mark.parametrize("key,body", [
    ("issue:1", '{"number":2}'),
    ("issue:1", '{"number":true}'),
    ("issue:1", '{"number":1.0}'),
    ("pr:1", '{"number":true}'),
    ("pr:1", '{"number":1.0}'),
    ("checks:1", '{"total_count":false,"check_runs":[]}'),
    ("checks:1", '{"total_count":2,"check_runs":[]}'),
    ("pr:1", "x" * 65537),
])
def test_wrong_incomplete_or_oversized_live_data_is_not_evidence(session, key, body):
    session.call_tool.side_effect = [SimpleNamespace(isError=False, content=[SimpleNamespace(type="text", text=body)])]
    with pytest.raises(mcp.ReadError):
        asyncio.run(mcp.record(session, key, [key]))
