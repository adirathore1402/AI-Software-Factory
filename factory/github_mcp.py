"""Read pinned factory content and explicitly selected live records through GitHub MCP."""

import asyncio
import json
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.shared.exceptions import McpError

from specs import FACTORY_REPO

TOOL = "get_file_contents"
SEARCH = "search_code"
ISSUE = "issue_read"
PULL = "pull_request_read"
RECORD = re.compile(r"(issue|pr|checks):([1-9][0-9]{0,8})")
MAX_FILE_BYTES = 64 * 1024


class ReadError(Exception):
    """Only fixed, public-safe messages may reach the workflow log."""


class SearchUnavailable(ReadError):
    """The index declined a query; pinned reads may still be available."""


@asynccontextmanager
async def connect(*, records=(), discovery=False):
    token = os.environ.get("GITHUB_PERSONAL_ACCESS_TOKEN")
    if not token:
        raise ReadError("GitHub MCP access unavailable")
    required = {TOOL: {"owner", "repo", "path", "ref"}}
    if discovery:
        required[SEARCH] = {"query", "perPage"}
    for key in records:
        if not RECORD.fullmatch(key):
            raise ReadError("Invalid live record")
        if key.startswith("issue:"):
            required[ISSUE] = {"owner", "repo", "method", "issue_number"}
        else:
            required[PULL] = {"owner", "repo", "method", "pullNumber"}
    server = StdioServerParameters(command="github-mcp-server", args=["stdio", "--read-only", "--tools", ",".join(required)],
                                   env={"GITHUB_PERSONAL_ACCESS_TOKEN": token})
    try:
        with open(os.devnull, "w") as errors:
            async with stdio_client(server, errlog=errors) as streams, ClientSession(*streams) as session:
                await session.initialize()
                tools = {tool.name: tool.inputSchema for tool in (await session.list_tools()).tools}
                if any(not fields <= tools.get(name, {}).get("properties", {}).keys() for name, fields in required.items()):
                    raise ReadError("GitHub MCP content tool unavailable")
                yield session
    except* McpError:
        raise ReadError("GitHub MCP protocol failure") from None


async def search(session, query):
    if os.environ["GITHUB_REPOSITORY"] != FACTORY_REPO or not re.fullmatch(r"[\w][\w. -]{0,79}", query, re.ASCII):
        raise ReadError("Invalid search scope")
    # The index tracks the default branch, not the immutable run SHA. Never return snippets.
    result = await session.call_tool(SEARCH, {"query": f'"{query}" repo:{FACTORY_REPO}', "perPage": 8})
    if result.isError:
        raise SearchUnavailable("GitHub MCP search unavailable")
    if len(result.content) != 1 or result.content[0].type != "text":
        raise ReadError("GitHub MCP search failed")
    raw = result.content[0].text
    if len(raw) > MAX_FILE_BYTES:
        raise ReadError("Search response too large")
    data = json.loads(raw)
    if not isinstance(data, dict) or not isinstance(data.get("items"), list) or len(data["items"]) > 8:
        raise ReadError("Invalid search results")
    paths = []
    for item in data["items"]:
        # The pinned MCP server flattens repository to a string; REST-shaped results keep full_name.
        repository = item.get("repository") if isinstance(item, dict) else None
        if isinstance(repository, dict):
            repository = repository.get("full_name")
        if repository != FACTORY_REPO:
            raise ReadError("Unexpected search scope")
        path = item.get("path")
        if isinstance(path, str) and path and valid_path(path):
            paths.append(path)
    return paths


async def record(session, key, allowed):
    match = RECORD.fullmatch(key)
    if not match or key not in allowed or os.environ["GITHUB_REPOSITORY"] != FACTORY_REPO:
        raise ReadError("Live record not authorized")
    kind, value = match.groups()
    owner, repo = FACTORY_REPO.split("/")
    tool = ISSUE if kind == "issue" else PULL
    method = "get_check_runs" if kind == "checks" else "get"
    number = int(value)
    field = "issue_number" if kind == "issue" else "pullNumber"
    result = await session.call_tool(tool, {"owner": owner, "repo": repo, "method": method, field: number})
    if result.isError or len(result.content) != 1 or result.content[0].type != "text":
        raise ReadError("Live GitHub MCP read failed")
    raw = result.content[0].text
    if len(raw) > MAX_FILE_BYTES:
        raise ReadError("Live record too large")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ReadError("Invalid live record")
    if kind == "checks":
        runs = data.get("check_runs")
        count = data.get("total_count")
        if (not isinstance(runs, list) or type(count) is not int or count != len(runs)
                or not all(isinstance(run, dict) for run in runs)):
            raise ReadError("Incomplete check results")
        return json.dumps([{k: run.get(k) for k in ("name", "status", "conclusion")} for run in runs], indent=2)
    if type(data.get("number")) is not int or data["number"] != number or (kind == "issue" and data.get("pull_request")):
        raise ReadError("Wrong live record")
    fields = ("number", "title", "state", "body", "merged", "draft", "updated_at")
    return json.dumps({k: data[k] for k in fields if k in data}, indent=2, ensure_ascii=False)


def valid_path(path):
    return isinstance(path, str) and len(path) <= 240 and (not path or all(
        re.fullmatch(r"[.\w-]+", part, re.ASCII) and part not in (".", "..") for part in path.split("/")
    ))


async def read(session, path, *, directory=False):
    """Only the path is caller-controlled. The runner supplies the immutable scope."""
    sha = os.environ["GITHUB_SHA"]
    if os.environ["GITHUB_REPOSITORY"] != FACTORY_REPO or not re.fullmatch("[0-9a-f]{40}", sha):
        raise ReadError("Invalid factory revision")
    if not valid_path(path):
        raise ReadError("Invalid repository path")
    owner, repo = FACTORY_REPO.split("/")
    result = await session.call_tool(TOOL, {"owner": owner, "repo": repo, "ref": sha, "path": path})
    if result.isError:
        raise ReadError("GitHub MCP read failed")
    for item in result.content:
        if item.type == "resource" and hasattr(item.resource, "text"):
            return item.resource.text
    if len(result.content) == 1 and result.content[0].type == "text":
        text = result.content[0].text
        if path and not directory:
            return text
        try:
            entries = json.loads(text)
        except json.JSONDecodeError:
            raise ReadError("Invalid GitHub MCP directory listing") from None
        if isinstance(entries, list) and all(isinstance(item, dict) and "name" in item and "type" in item for item in entries):
            # The agent can only request children listed at this immutable commit.
            return [
                entry["name"] + ("/" if entry["type"] == "dir" else "")
                for entry in entries
                if entry["type"] == "dir" or (
                    entry["type"] == "file" and type(entry.get("size")) is int
                    and 0 <= entry["size"] <= MAX_FILE_BYTES
                )
            ]
    raise ReadError("Unexpected GitHub MCP response")


async def check(session, expected):
    root = await read(session, "")
    if not isinstance(root, list) or "README.md" not in root:
        raise ReadError("GitHub MCP root missing README")
    if await read(session, "README.md") != expected:
        raise ReadError("GitHub MCP README mismatch")
    print(f"{TOOL}: / and README.md verified at {os.environ['GITHUB_SHA']}")


async def main():
    try:
        async with asyncio.timeout(60), connect() as session:
            await check(session, Path("README.md").read_bytes().decode("utf-8"))
    except* TimeoutError:
        raise SystemExit("GitHub MCP verification timed out") from None
    except* ReadError as errors:
        cause = errors
        while isinstance(cause, BaseExceptionGroup):
            cause = cause.exceptions[0]
        raise SystemExit(str(cause)) from None


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (ExceptionGroup, OSError, ValueError, KeyError) as error:
        raise SystemExit(f"GitHub MCP verification failed ({type(error).__name__}); check access, server and revision.") from None
