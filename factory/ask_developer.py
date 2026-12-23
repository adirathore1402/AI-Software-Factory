"""Give the deployed Developer one read-only tool, never the job credential."""

import asyncio
import html
import json
import os
import re
from pathlib import Path

from azure.core.exceptions import AzureError
from openai import OpenAIError

import github_mcp
import orchestrator
from checks import Problem, check_secrets
from specs import FACTORY_REPO

MAX_READS = 12
MAX_CONTEXT = 80_000
INSUFFICIENT = "Insufficient evidence in the inspected repository."


def render(steps, lines):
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
        if not (isinstance(text, str) and 0 < len(text.strip()) and len(text) <= 400 and text.isprintable()
                and not re.search(r"[@`<>\[\]\\]|https?://", text, re.I)):
            raise Problem("Invalid explanation")
        check_secrets({"Explanation": text})
        url = f"https://github.com/{FACTORY_REPO}/blob/{os.environ['GITHUB_SHA']}/{path}#L{start}-L{end}"
        output.append(f"{number}. {html.escape(text)} [{path}:{start}-{end}]({url})")
    return "\n".join(output)


async def answer(question, ask, session):
    if not question.strip() or not question.isprintable() or len(question) > 500:
        raise Problem("Invalid question")
    check_secrets({"Question": question})
    reads, lines = {}, {}
    directories = {"": True}
    for remaining in range(MAX_READS, -1, -1):
        prompt = json.dumps({"question": question, "reads": reads, "remaining": remaining}, ensure_ascii=False)
        if len(prompt) > MAX_CONTEXT:
            return INSUFFICIENT
        reply = json.loads(ask("Developer", "FACTORY QUESTION\n" + prompt))
        if reply == {"insufficient": True}:
            return INSUFFICIENT
        if isinstance(reply, dict) and reply.keys() == {"steps"}:
            return render(reply["steps"], lines)
        if not isinstance(reply, dict) or reply.keys() != {"read"}:
            raise Problem("Expected a content read")
        path = reply["read"]
        if not remaining or not isinstance(path, str) or path not in directories or path in reads:
            return INSUFFICIENT
        async with asyncio.timeout(30):
            data = await github_mcp.read(session, path, directory=directories[path])
        if isinstance(data, list) != directories[path]:
            raise ReadError("Unexpected repository entry type")
        if isinstance(data, list):
            names = [name for name in data if re.fullmatch(r"[\w.-]+/?", name, re.ASCII)
                     and name.rstrip("/") not in (".", "..")]
            for name in names:
                directories[(path + "/" if path else "") + name.rstrip("/")] = name.endswith("/")
            reads[path] = names
        else:
            if len(data) > MAX_CONTEXT:
                return INSUFFICIENT
            source = data.split("\n")
            if source[-1] == "":
                source.pop()
            lines[path] = len(source)
            reads[path] = "\n".join(f"{i}: {line}" for i, line in enumerate(source, 1))
        print(f"Developer -> {github_mcp.TOOL}: {path or '/'} at {os.environ['GITHUB_SHA']}")
    return INSUFFICIENT


async def main():
    try:
        async with github_mcp.connect() as session:
            with orchestrator.connect() as ask:
                result = await answer(os.environ["QUESTION"], ask, session)
    except* (github_mcp.ReadError, OSError, TimeoutError):
        raise SystemExit("GitHub MCP or agent unavailable. No fallback used.") from None
    except* (Problem, ValueError, orchestrator.Stopped, OpenAIError, AzureError):
        raise SystemExit("Developer question failed. No supported answer published.") from None
    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as report:
        print("## Developer answer\n", result, sep="\n", file=report)
    for path, start, end in re.findall(r"\[([\w./-]+):(\d+)-(\d+)\]", result):
        print(f"Cited {path}:{start}-{end}")
    print("Published cited steps." if result != INSUFFICIENT else INSUFFICIENT)


if __name__ == "__main__":
    asyncio.run(main())
