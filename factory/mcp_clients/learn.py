"""Read public pages for one owner-selected topic. Never forward model text."""

import asyncio
import json
import re
from contextlib import asynccontextmanager

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import McpError

from checks import Problem

TOPICS = {
    "managed-identities": "What are managed identities for Azure resources",
    "azure-functions": "Azure Functions overview",
}
SEARCH = "microsoft_docs_search"
FETCH = "microsoft_docs_fetch"


class Unavailable(Exception):
    pass


@asynccontextmanager
async def connect():
    try:
        async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=30) as client:
            async with streamable_http_client("https://learn.microsoft.com/api/mcp", http_client=client) as (r, w, _):
                async with ClientSession(r, w) as session:
                    async with asyncio.timeout(30):
                        await session.initialize()
                        if not {SEARCH, FETCH} <= {tool.name for tool in (await session.list_tools()).tools}:
                            raise Unavailable()
                    yield session
    except* (McpError, httpx.HTTPError, TimeoutError):
        raise Unavailable() from None


class Learn:
    def __init__(self, session, topic):
        if topic not in TOPICS:
            raise Problem("Unknown Learn topic")
        self.session = session
        self.topic = topic
        self.pages = None
        self.lines = {}
        self.links = {}
        self.excerpts = {}

    async def execute(self, call):
        args = json.loads(call.arguments)
        if call.name != "learn_read" or not isinstance(args, dict) or args.keys() != {"key"}:
            raise Problem("Expected a Learn read")
        key = args["key"]
        if not isinstance(key, str):
            raise Problem("Invalid Learn key")
        if key == "search":
            if self.pages is not None:
                return "Already searched. Choose a page from the earlier results."
            result = await self.session.call_tool(SEARCH, {"query": TOPICS[self.topic]})
            data = result.structuredContent
            if result.isError or not isinstance(data, dict) or not isinstance(data.get("results"), list):
                raise Unavailable()
            self.pages = {}
            titles = {}
            for item in data["results"][:10]:
                if not isinstance(item, dict) or not isinstance(item.get("contentUrl"), str):
                    continue
                url = item["contentUrl"].partition("#")[0]
                if not re.fullmatch(r"https://learn\.microsoft\.com/[\w/-]{1,300}", url, re.ASCII):
                    continue
                if url not in self.pages.values() and isinstance(item.get("title"), str):
                    page = f"learn:{len(self.pages) + 1}"
                    self.pages[page] = url
                    titles[page] = item["title"][:180]
            print(f"{SEARCH}: {len(titles)} public pages")
            return json.dumps(titles) if titles else "No matching public pages."
        if not self.pages or key not in self.pages:
            return "Search first. Only returned page keys can be read."
        if key in self.lines:
            return "Already read. Use the earlier numbered page."
        url = self.pages[key]
        result = await self.session.call_tool(FETCH, {"url": url})
        if result.isError or len(result.content) != 1 or result.content[0].type != "text":
            raise Unavailable()
        lines = result.content[0].text.splitlines()
        if not any(line.strip() for line in lines):
            raise Unavailable()
        self.lines[key] = len(lines)
        self.excerpts[key] = lines
        self.links[key] = url
        print(f"{FETCH}: {key}")
        return "\n".join(f"{i}: {line}" for i, line in enumerate(lines, 1))
