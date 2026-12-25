"""Let a deployed agent request evidence from one selected MCP source."""

import asyncio
import html
import json
import os
import re
import sys
from pathlib import Path

from azure.core.exceptions import AzureError
from mcp.shared.exceptions import McpError
from openai import OpenAIError, RateLimitError

import orchestrator
from checks import Problem, check_secrets
from mcp_clients import azure as azure_mcp, github as github_mcp, learn as learn_mcp
from specs import FACTORY_REPO
from telemetry import AGENTS

MAX_READS = 12
MAX_CONTEXT = 80_000
INSUFFICIENT = "Insufficient evidence in the inspected repository."
ATTEMPTS = "Tool attempt limit reached. No supported answer published."
CONTEXT = "Conversation context limit reached. No supported answer published."
AZURE_INSUFFICIENT = "Insufficient Azure version evidence."


def render(steps, lines, links=None, excerpts=None):
    if not isinstance(steps, list) or not 1 <= len(steps) <= 8:
        raise Problem("Invalid answer")
    output = []
    for number, step in enumerate(steps, 1):
        if not isinstance(step, dict) or step.keys() != {"text", "path", "start", "end"}:
            raise Problem("Invalid citation")
        path, start, end, text = (step[key] for key in ("path", "start", "end", "text"))
        if not (isinstance(path, str) and path in lines and type(start) is type(end) is int
                and 1 <= start <= end <= lines[path]):
            raise Problem("Citation outside the supplied lines")
        if excerpts is not None:
            # Only publish the public source, never prose that may echo the question.
            text = " ".join(" ".join(excerpts[path][start-1:end]).split())[:400]
            text = re.sub(r"https?://\S+|[@`<>\[\]\\*_~]", "", text, flags=re.I)
        if not (isinstance(text, str) and 0 < len(text.strip()) and len(text) <= 400 and text.isprintable()
                and not re.search(r"[@`<>\[\]\\]|https?://", text, re.I)):
            raise Problem("Invalid explanation")
        check_secrets({"Explanation": text})
        base = f"https://github.com/{FACTORY_REPO}"
        if links is not None:
            link = f"[Microsoft Learn {path}]({links[path]})"
        elif match := github_mcp.RECORD.fullmatch(path):
            kind, value = match.groups()
            target = {"issue": f"issues/{value}", "pr": f"pull/{value}", "checks": f"pull/{value}/checks"}[kind]
            link = f"[Live {path}]({base}/{target})"
        else:
            url = f"{base}/blob/{os.environ['GITHUB_SHA']}/{path}#L{start}-L{end}"
            link = f"[{path}:{start}-{end}]({url})"
        output.append(f"{number}. {html.escape(text)} {link}")
    return "\n".join(output)


def validate_selection(agent, records):
    if agent not in AGENTS or len(records) > MAX_READS or any(not github_mcp.RECORD.fullmatch(k) for k in records):
        raise Problem("Unknown agent or invalid record selection")


class Investigation:
    links = None
    excerpts = None

    def __init__(self, session, agent, records):
        self.session = session
        self.agent = agent
        self.records = records
        self.entries = {"": True}
        self.seen = set()
        self.lines = {}

    async def execute(self, call):
        args = json.loads(call.arguments)
        field = {"github_search": "query", "github_read": "key"}.get(call.name)
        if not field or not isinstance(args, dict) or args.keys() != {field} or not isinstance(args[field], str):
            raise Problem("Invalid tool request")
        value = args[field]
        if (field, value) in self.seen:
            print("Duplicate request")
            return "Already read. Use the previous result or choose another key."
        if field == "query":
            check_secrets({"Search": value})
            try:
                paths = await github_mcp.search(self.session, value)
            except github_mcp.SearchUnavailable:
                print("GitHub MCP search unavailable")
                return "Search unavailable. Browse pinned files using github_read from the root."
            self.seen.add((field, value))
            print(f"{self.agent} -> {github_mcp.SEARCH}: {len(paths)} hints")
            if not paths:
                return "No matches. Try another term or browse with an empty key."
            return "Hints only. List parents from root before reading: " + json.dumps(paths)
        if value in self.records:
            data = await github_mcp.record(self.session, value, self.records)
            check_secrets({"Live record": data})
            tool = github_mcp.ISSUE if value.startswith("issue:") else github_mcp.PULL
            evidence = f"{tool}: {value} (live)"
        elif value in self.entries:
            directory = self.entries[value]
            data = await github_mcp.read(self.session, value, directory=directory)
            if isinstance(data, list) != directory:
                raise github_mcp.ReadError("Unexpected repository entry type")
            evidence = f"{github_mcp.TOOL}: {value or '/'} at {os.environ['GITHUB_SHA']}"
        elif github_mcp.valid_path(value):
            print("Undiscovered path")
            return "Not listed. List the parent first, starting with the empty root key. Use only listed paths."
        else:
            raise Problem("Unauthorized read")
        self.seen.add((field, value))
        print(f"{self.agent} -> {evidence}")
        if isinstance(data, list):
            names = [name for name in data if re.fullmatch(r"[\w.-]+/?", name, re.ASCII)
                     and name.rstrip("/") not in (".", "..")]
            for name in names:
                self.entries[(value + "/" if value else "") + name.rstrip("/")] = name.endswith("/")
            return json.dumps(names)
        source = data.split("\n")
        if source[-1] == "":
            source.pop()
        # Files and live records share a numbered evidence index; listings and hints never enter it.
        self.lines[value] = len(source)
        return "\n".join(f"{i}: {line}" for i, line in enumerate(source, 1))


async def answer(question, ask, session, *, agent, records=(), topic="", azure=False):
    validate_selection(agent, records)
    if not question.strip() or not question.isprintable() or len(question) > 500:
        raise Problem("Invalid question")
    check_secrets({"Question": question})
    if (topic and records) or (azure and (topic or records)):
        raise Problem("Select only one evidence source")
    if azure:
        if not azure_mcp.supports(question, agent):
            return AZURE_INSUFFICIENT
        investigation = azure_mcp.Azure(agent)
        prompt = json.dumps({"question": "What is your latest Foundry version?", "azure_role": agent})
    else:
        investigation = learn_mcp.Learn(session, topic) if topic else Investigation(session, agent, records)
        prompt = json.dumps({"question": question, "records": records, "learn_topic": topic}, ensure_ascii=False)
    history = [{"role": "user", "content": "FACTORY QUESTION\n" + prompt}]
    remaining = MAX_READS
    corrected = False
    waited = False
    while True:
        if len(json.dumps(history, ensure_ascii=False)) > MAX_CONTEXT:
            return CONTEXT
        try:
            response = ask(agent, history.copy())
        except RateLimitError:
            if waited:
                raise
            waited = True
            print("Agent rate limited; waiting once before retrying the same model turn.")
            await asyncio.sleep(60)
            continue
        calls = [item for item in response.output if item.type == "function_call"]
        if not calls:
            try:
                reply = json.loads(orchestrator.final_answer(response))
                if isinstance(reply, dict) and reply.keys() == {"insufficient"} and reply["insufficient"] is True:
                    if not remaining:
                        return ATTEMPTS
                    if azure:
                        return AZURE_INSUFFICIENT
                    return "Insufficient evidence in Microsoft Learn." if topic else INSUFFICIENT
                if isinstance(investigation, azure_mcp.Azure):
                    return investigation.publish(reply)
                if not isinstance(reply, dict) or reply.keys() != {"steps"}:
                    raise Problem("Expected a supported answer")
                result = render(reply["steps"], investigation.lines, investigation.links, investigation.excerpts)
                if not set(records) <= {step["path"] for step in reply["steps"]}:
                    raise Problem("Missing selected record citations")
            except (Problem, json.JSONDecodeError):
                if isinstance(investigation, azure_mcp.Azure) or corrected or not investigation.lines or not remaining:
                    raise
                corrected = True
                print("Answer validation failed; requesting one corrected answer.")
                history.append({"role": "user", "content": (
                    "Read any outstanding selected records and cite each one. "
                    "Return only a JSON object containing steps using numbered evidence actually read. "
                    "Use exact keys and valid line ranges. Plain text only, up to 400 characters per step. "
                    "No Markdown, backticks, links, code, brackets, private values or special formatting."
                )})
                continue
            return result
        for call in calls:
            if not remaining:
                return ATTEMPTS
            remaining -= 1
            async with asyncio.timeout(30):
                output = await investigation.execute(call)
            history.append({"type": "function_call", "name": call.name, "arguments": call.arguments,
                            "call_id": call.call_id})
            history.append({"type": "function_call_output", "call_id": call.call_id,
                            "output": f"{remaining} attempts left.\n{output}"})
            if len(json.dumps(history, ensure_ascii=False)) > MAX_CONTEXT:
                return CONTEXT


async def local_version(agent, question):
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    if os.environ.get("GITHUB_ACTIONS") or os.environ.get("LEARN_TOPIC") or os.environ.get("RECORDS"):
        raise SystemExit("Azure version questions require a local, single-source session")
    try:
        azure_mcp.project_endpoint()
        with orchestrator.connect(question=True) as ask:
            return await answer(question, ask, None, agent=agent, azure=True)
    except* (Problem, ValueError):
        raise SystemExit("Invalid question, tool request or answer. No version published.") from None
    except* (azure_mcp.Unavailable, McpError, OSError, TimeoutError, OpenAIError, AzureError, orchestrator.Stopped):
        raise SystemExit("Azure version unavailable. No fallback used.") from None


async def main():
    agent = os.environ.get("AGENT", "")
    records = os.environ.get("RECORDS", "").split()
    topic = os.environ.get("LEARN_TOPIC", "")
    if topic and (topic not in learn_mcp.TOPICS or records):
        raise SystemExit("Invalid Learn topic or mixed evidence selection")
    try:
        validate_selection(agent, records)
    except Problem as error:
        raise SystemExit(str(error)) from None
    try:
        connection = learn_mcp.connect() if topic else github_mcp.connect(records=records, discovery=True)
        async with connection as session:
            with orchestrator.connect(question=True) as ask:
                result = await answer(os.environ["QUESTION"], ask, session, agent=agent, records=records, topic=topic)
    except* learn_mcp.Unavailable:
        raise SystemExit("Microsoft Learn unavailable. No fallback used.") from None
    except* github_mcp.ReadError as errors:
        cause = errors.exceptions[0]
        while isinstance(cause, BaseExceptionGroup):
            cause = cause.exceptions[0]
        safe = str(cause) if str(cause) in {
            "Invalid search scope", "Unexpected search scope", "Invalid search results",
            "GitHub MCP search failed", "Search response too large", "GitHub MCP read failed",
            "Invalid GitHub MCP directory listing", "Unexpected GitHub MCP response"
        } else "GitHub MCP or agent unavailable"
        raise SystemExit(f"{safe}. No fallback used.") from None
    except* (OSError, TimeoutError):
        raise SystemExit("GitHub MCP or agent unavailable. No fallback used.") from None
    except* RateLimitError:
        raise SystemExit("Agent rate limit persisted. No supported answer published.") from None
    except* (OpenAIError, AzureError, orchestrator.Stopped):
        raise SystemExit("Agent request failed. No supported answer published.") from None
    except* (Problem, ValueError):
        raise SystemExit("Invalid question, tool request or answer. No supported answer published.") from None
    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as report:
        print(f"## {agent} answer (advisory only)\n", result, sep="\n", file=report)
    for path, start, end in re.findall(r"\[([\w./-]+):(\d+)-(\d+)\]", result):
        print(f"Cited {path}:{start}-{end}")
    for key in re.findall(r"\[Live ([a-z]+:\d+)\]", result):
        print(f"Cited live {key}")
    for key in re.findall(r"\[Microsoft Learn (learn:\d+)\]", result):
        print(f"Cited {key}")
    print("Published cited steps." if result.startswith("1. ") else result)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        asyncio.run(main())
    elif len(sys.argv) == 3 and sys.argv[1] == "--azure-version" and sys.argv[2] in AGENTS:
        print(asyncio.run(local_version(sys.argv[2], input("Question: "))))
    else:
        raise SystemExit("Expected --azure-version and one factory role")
