"""Read factory content at the workflow commit through the official GitHub MCP server."""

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
MAX_FILE_BYTES = 64 * 1024


class ReadError(Exception):
    """Only fixed, public-safe messages may reach the workflow log."""


@asynccontextmanager
async def connect():
    token = os.environ.get("GITHUB_PERSONAL_ACCESS_TOKEN")
    if not token:
        raise ReadError("GitHub MCP access unavailable")
    server = StdioServerParameters(command="github-mcp-server", args=["stdio", "--read-only", "--tools", TOOL],
                                   env={"GITHUB_PERSONAL_ACCESS_TOKEN": token})
    try:
        with open(os.devnull, "w") as errors:
            async with stdio_client(server, errlog=errors) as streams, ClientSession(*streams) as session:
                await session.initialize()
                tools = {tool.name: tool.inputSchema for tool in (await session.list_tools()).tools}
                if not {"owner", "repo", "path", "ref"} <= tools.get(TOOL, {}).get("properties", {}).keys():
                    raise ReadError("GitHub MCP content tool unavailable")
                yield session
    except* McpError:
        raise ReadError("GitHub MCP protocol failure") from None


async def read(session, path):
    """Only the path is caller-controlled. The runner supplies the immutable scope."""
    sha = os.environ["GITHUB_SHA"]
    if os.environ["GITHUB_REPOSITORY"] != FACTORY_REPO or not re.fullmatch("[0-9a-f]{40}", sha):
        raise ReadError("Invalid factory revision")
    if not isinstance(path, str) or len(path) > 240 or (
        path and any(not re.fullmatch(r"[.\w-]+", part, re.ASCII) or part in (".", "..") for part in path.split("/"))
    ):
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
        if path and not text.lstrip().startswith("["):
            return text
        try:
            entries = json.loads(text)
        except json.JSONDecodeError:
            if path:
                return text
            raise ReadError("Invalid GitHub MCP root listing") from None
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
        if path:
            return text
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
