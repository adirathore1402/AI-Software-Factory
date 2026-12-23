"""Local, read-only Azure MCP lookup for one factory role in the configured project."""

import json
import os
import re

from azure.identity import AzureCliCredential
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import get_default_environment, stdio_client

from checks import Problem
from telemetry import AGENTS


class Unavailable(Exception):
    pass


def supports(question, agent):
    words = set(re.findall(r"[a-z0-9]+", question.casefold()))
    others = {role.casefold().replace("-", "") for role in AGENTS if role != agent}
    compact = re.sub(r"[\s_-]+", "", question.casefold())
    return ("version" in words and not words.intersection({"health", "healthy", "status", "project"})
            and not any(role in compact for role in others))


def project_endpoint():
    endpoint = os.environ.get("FOUNDRY_PROJECT_ENDPOINT", "")
    if not re.fullmatch(r"https://[a-zA-Z0-9-]+\.services\.ai\.azure\.com/api/projects/[a-zA-Z0-9_-]+/?", endpoint):
        raise Unavailable()
    return endpoint


async def read_version(session, agent):
    if agent not in AGENTS:
        raise Problem("Unknown agent")
    result = await session.call_tool("foundry", {
        "intent": "Read the latest version of the selected factory agent",
        "command": "agent_get",
        "parameters": {"projectEndpoint": project_endpoint(), "agentName": agent},
    })
    if result.isError or len(result.content) != 1 or result.content[0].type != "text":
        raise Unavailable()
    try:
        data = json.loads(result.content[0].text)
        latest = data["versions"]["latest"]
        version = latest["version"]
        if data["name"] != agent or latest["name"] != agent:
            raise Unavailable()
    except (KeyError, TypeError, ValueError) as error:
        raise Unavailable() from error
    if not isinstance(version, str) or not re.fullmatch(r"[1-9][0-9]{0,8}", version):
        raise Unavailable()
    return f"{agent} version {version}"


async def lookup(agent):
    # Keep the SDK's platform and executable search paths, not the full caller environment.
    env = get_default_environment()
    env.update(AZURE_TOKEN_CREDENTIALS=AzureCliCredential.__name__, AZURE_MCP_COLLECT_TELEMETRY="false")
    if "AZURE_CONFIG_DIR" in os.environ:
        env["AZURE_CONFIG_DIR"] = os.environ["AZURE_CONFIG_DIR"]
    server = StdioServerParameters(
        command="azmcp.cmd" if os.name == "nt" else "azmcp",
        args=["server", "start", "--read-only", "--namespace", "foundry"], env=env,
    )
    with open(os.devnull, "w") as errors:
        async with stdio_client(server, errlog=errors) as streams, ClientSession(*streams) as session:
            await session.initialize()
            if not any(tool.name == "foundry" for tool in (await session.list_tools()).tools):
                raise Unavailable()
            return await read_version(session, agent)


class Azure:
    def __init__(self, agent):
        self.agent = agent
        self.evidence = None

    async def execute(self, call):
        if call.name != "azure_read" or json.loads(call.arguments) != {"key": "version"}:
            raise Problem("Expected an Azure version read")
        if self.evidence is None:
            self.evidence = await lookup(self.agent)
        return self.evidence

    def publish(self, reply):
        if not self.evidence or not isinstance(reply, dict) or reply.keys() != {"version"} or reply["version"] is not True:
            raise Problem("Expected a verified Azure version")
        return f"{self.evidence} (live Azure MCP)"
