"""Run the agents as a team.

python factory/orchestrator.py "what you want built"

Set PROJECT_DIR to work on a project in another folder. It needs its own factory.toml.

Security-Guard -> Planner -> Developer -> fixed checks -> Security-Guard -> tests -> Reviewer

Failed checks, failed tests and CHANGES go back to the Developer, up to MAX_RETRIES times.
Files are saved in the project's folders only after the Reviewer approves them.
"""

import json
import os
import re
import sys
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from checks import Problem, check_safe_to_run, check_secrets, parse_files, run_tests
from project import FACTORY, PROJECT, ROOT, real_path

MAX_RETRIES = 3
RETRY = ContextVar("retry", default=0)


class Stopped(Exception):
    """The factory stopped and a person needs to look."""


class RetriesExhausted(Stopped):
    """The full reason includes private test or review feedback."""


def ask_attempt(ask, agent, message, attempt):
    """Keep retry metadata out of the prompt and the two-argument agent interface."""
    token = RETRY.set(attempt)
    try:
        return ask(agent, message)
    finally:
        RETRY.reset(token)


def build(ask, request, existing):
    """Return the approved files. `ask(agent, message)` returns an agent's reply."""
    guard(ask, f"{folders()}\n\nRequest: {request}")
    plan = ask_for_plan(ask, request)

    current, problems = dict(existing), ""
    for attempt in range(MAX_RETRIES + 1):
        reply = ask_attempt(ask, "Developer", developer_message(request, plan, current, problems), attempt)
        try:
            changed, _ = parse_files(reply)
            if not changed:
                raise Stopped("The Developer made no changes")
            candidate = {**current, **changed}
            check_secrets(candidate)
            check_safe_to_run(candidate)
        except Problem as problem:
            problems = str(problem)
            continue
        current = candidate

        changes = {path: text for path, text in current.items() if existing.get(path) != text}
        if not changes:
            raise Stopped("The Developer's files are the same as the ones already there")
        review = f"Request: {request}\n\n"
        if existing:
            review += f"Files before the change:\n{show(existing)}\n\n"
        review += f"Code change:\n{show(changes)}"

        guard(ask, f"{folders()}\n\n{review}")

        passed, output = run_tests(current)
        print("Tests passed" if passed else "Tests failed")
        if not passed:
            problems = f"The tests failed:\n{output}"
            continue

        verdict, reply = ask_for_decision(
            ask, "Reviewer", f"{review}\n\nTest results: all passed", ["APPROVE", "CHANGES", "REJECT"]
        )
        if verdict == "APPROVE":
            return changes
        if verdict == "REJECT":
            raise Stopped("The Reviewer rejected this change")
        problems = f"The Reviewer asked for changes:\n{reply}"

    raise RetriesExhausted(f"Still not right after {MAX_RETRIES} retries. Last problem:\n{problems}")


def guard(ask, message):
    verdict, _ = ask_for_decision(ask, "Security-Guard", message, ["ALLOW", "BLOCK"])
    if verdict == "BLOCK":
        raise Stopped("The Security Guard blocked this")


def ask_for_decision(ask, agent, message, allowed):
    for attempt in range(2):
        reply = ask_attempt(ask, agent, message, attempt)
        first_line = reply.partition("\n")[0].strip()
        for word in allowed:
            if first_line == f"DECISION: {word}":
                return word, reply
    raise Stopped(f"{agent} did not give a clear decision")


def ask_for_plan(ask, request):
    for attempt in range(2):
        plan = ask_attempt(ask, "Planner", request, attempt)
        if plan.startswith("1."):
            return plan
    raise Stopped("The Planner did not give a numbered plan")


def folders():
    return f"Project folders: code in {PROJECT.source}/, tests in {PROJECT.tests}/"


def developer_message(request, plan, current, problems):
    parts = [folders(), f"Request: {request}", f"Plan:\n{plan}"]
    if current:
        parts.append(f"Current files:\n{show(current)}")
    if problems:
        parts.append(f"Problems to fix:\n{problems}")
    return "\n\n".join(parts)


def show(files):
    return "\n\n".join(f"# {path}\n{content}" for path, content in sorted(files.items()))


def read_files():
    paths = [
        path.relative_to(ROOT).as_posix()
        for folder in (PROJECT.source, PROJECT.tests)
        for path in sorted((ROOT / folder).glob("*.py"))
    ]
    return {path: real_path(ROOT, path).read_text(encoding="utf-8") for path in paths}


def save(files):
    for path, content in files.items():
        target = real_path(ROOT, path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")
        print(f"saved {path}")


AZURE_ADDRESS = r"(?i)[\w-]+(\.[\w-]+)*\.(azure[\w-]*\.[a-z]+|windows\.net)\b"


def hide_azure_details(text):
    """Azure errors can contain account IDs and addresses, and GitHub logs may be public."""
    text = re.sub(AZURE_ADDRESS, "[address hidden]", text)
    return re.sub(r"(?i)[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", "[id hidden]", text)


def final_answer(response, *, verbatim=False):
    """Models may first say what they are about to do. `response.output_text` joins that to the answer."""
    text = "".join(
        part.text
        for item in response.output
        if item.type == "message" and item.phase in (None, "final_answer")
        for part in item.content
        if part.type == "output_text"
    )
    return text if verbatim else text.strip()


def agent_model(agent):
    """The model named in the agent's settings, or "unknown" for any other name."""
    for path in sorted((FACTORY / "agents").glob("*.md")):
        settings = path.read_text(encoding="utf-8").partition("\n---\n")[0]
        if re.search(rf"^name: {re.escape(agent)}$", settings, re.M):
            found = re.search(r"^model: ([\w.-]+)$", settings, re.M)
            return found[1] if found else "unknown"
    return "unknown"


def reject_lookups(calls, reason):
    for call in calls:
        label = call.name if call.name in ("get_task_context", "github_read", "github_search",
                                           "learn_read", "azure_read") else "unknown"
        print(f"{label}: failed")
    raise Stopped(reason)


def contains_verdict(items):
    # Parse blocks with message breaks, then restore the exact part boundaries
    # so a decision or an inline example split mid-word stays intact.
    messages = [[part.text for part in item.content if part.type == "output_text"]
                for item in items if item.type == "message"]
    blocks, positions = [], []
    offset = 0
    for parts in messages:
        text = "".join(parts)
        if not text:
            continue
        # Keep partial Markdown prefixes (including nested lists and quotes)
        # together with the rest of the block marker.
        if blocks and not (text.startswith(("`", "~", ">", "-", "*", "+", " ", "\t"))
                           and re.fullmatch(r"(?:[ \t>+*`~-]|\d+[.)])*", blocks[-1].split("\n")[-1])):
            blocks.append("\n")
            offset += 1
        blocks.append(text)
        for part in parts:
            positions.append(slice(offset, offset + len(part)))
            offset += len(part)
    stream = mask_fences("".join(blocks))
    return has_declaration([stream[position] for position in positions])


def mask_fences(stream):
    """Use Markdown's block boundaries without changing text-part offsets."""
    if "```" not in stream and "~~~" not in stream:
        return stream
    from markdown_it import MarkdownIt

    lines = re.findall(r"[^\r\n]*(?:\r\n?|\n|$)", stream)
    for token in MarkdownIt().parse(stream):
        if token.type != "fence":
            continue
        start, end = token.map
        # A fence can continue in another message. Leave open blocks intact.
        body_lines = token.content.count("\n") + int(bool(token.content) and not token.content.endswith("\n"))
        if end - start != body_lines + 2:
            continue
        for i in range(start, end):
            lines[i] = re.sub(r"[^\r\n]", " ", lines[i])
    return "".join(lines)


def has_declaration(chunks):
    # A boundary may start or end a declaration, or split it mid-word.
    stream = mask_fences("".join(chunks))
    # Remaining block openers cannot open inline spans across blocks.
    stream = re.sub(r"(?m)^(?: {0,3}>[ \t]?)* {0,3}`{3,}(?=[^`\r\n]*$)",
                    lambda match: " " * len(match[0]), stream)
    # Match complete inline examples across parts, never across logical lines.
    breaks = "\r\n\v\f\x1c\x1d\x1e\x85\u2028\u2029"
    # Consume escapes in pairs so an even number of backslashes leaves a real delimiter.
    stream = re.sub(r'''\\[\\`"'\u2018\u2019\u201c\u201d]''', "~~", stream)
    stream = re.sub(r"(?<=\w)['\u2019](?=\w)", "~", stream)
    examples = re.compile(
        r'(?<!`)(`+)(?!`)(?:[^\r\n]|\r?\n(?![ \t]*\r?\n))*?(?<!`)\1(?!`)'
        rf'|"[^"{breaks}]+"|(?<!\w)\'[^\'{breaks}]+\'(?!\w)'
        rf'|\u201c[^\u201d{breaks}]+\u201d|\u2018[^\u2019{breaks}]+\u2019'
    )
    stream = examples.sub(lambda match: " " * len(match[0]), stream)
    boundaries = {0}
    end = 0
    for chunk in chunks:
        end += len(chunk)
        boundaries.add(end)
    # Markdown emphasis may wrap the label, value or both. Keep offsets intact.
    stream = re.sub(r"[*_~]", " ", stream)
    declaration = re.compile(r"DECISION\s*:\s*(?:APPROVE|CHANGES|REJECT)", re.I)
    for match in declaration.finditer(stream):
        start, end = match.span()
        if start not in boundaries and stream[start - 1].isalnum():
            continue
        if end in boundaries or not stream[end].isalnum():
            return True
    return False


def invalid_message(item):
    return item.type == "message" and (
        getattr(item, "status", "completed") != "completed"
        or any(part.type != "output_text" for part in item.content)
    )


def tracked_review(request, message, requirements):
    """Only a fresh, argument-free read of this review's verified assignment can precede a verdict."""
    history = [{"role": "user", "content": "REVIEW MODE: TRACKED TASK\n" + message}]
    response = request("Approver", history.copy())
    calls = [item for item in response.output if item.type == "function_call"]
    if (any(invalid_message(item) for item in response.output)
            or any(item.type == "message" and item.phase != "commentary" for item in response.output)
            or contains_verdict(response.output)):
        reject_lookups(calls, "Unexpected verdict before task lookup")
    if (response.status != "completed" or len(calls) != 1 or calls[0].name != "get_task_context" or not calls[0].call_id
            or getattr(calls[0], "status", None) not in (None, "completed")
            or not re.fullmatch(r"[ \t\r\n]*\{[ \t\r\n]*\}[ \t\r\n]*", calls[0].arguments or "")):
        if not calls:
            print("get_task_context: missing")
        reject_lookups(calls, "Expected one get_task_context call without arguments")
    call = calls[0]
    # Stateless continuation needs the encrypted reasoning items alongside the original call.
    history.extend(response.output)
    history.append({"type": "function_call_output", "call_id": call.call_id, "output": requirements})
    print("get_task_context: success")
    result = request("Approver", history)
    repeats = [item for item in result.output if item.type == "function_call"]
    if repeats:
        reject_lookups(repeats, "Unexpected tool request after task lookup")
    if result.status != "completed":
        raise Stopped("Tracked task review did not complete")
    messages = [item for item in result.output if item.type == "message"]
    if (not messages or any(invalid_message(item) for item in messages)
            or messages[-1].phase not in (None, "final_answer")
            or any(item.phase != "commentary" for item in messages[:-1])
            or contains_verdict(messages[:-1])):
        raise Stopped("Expected one final tracked review verdict")
    return final_answer(result, verbatim=True)


@contextmanager
def connect(*, on_usage=None, verbatim=False, question=False, task_requirements=""):
    """Sign in to Foundry and give back `ask(agent, message)`."""
    from azure.ai.projects import AIProjectClient
    from azure.identity import AzureCliCredential
    from dotenv import load_dotenv
    from openai import BadRequestError, NotFoundError
    from telemetry import record_usage, trace_run

    # The factory's own settings, never those of the project.
    load_dotenv(FACTORY.parent / ".env")

    with trace_run() as call, AzureCliCredential() as credential, AIProjectClient(
        endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"], credential=credential, allow_preview=True
    ) as project:

        def request(agent, message):
            with call(agent) as span:
                span.set_attribute("factory.retry", RETRY.get())
                try:
                    # Each agent's own endpoint needs only permission to talk to it, not to edit it.
                    with project.get_openai_client(agent_name=agent) as client:
                        options = {"include": ["reasoning.encrypted_content"]} if task_requirements else {}
                        response = client.responses.create(input=message, store=False, **options)
                except BadRequestError as error:
                    if error.code != "content_filter":
                        raise
                    raise Stopped("Azure's safety filter blocked this") from None
                except NotFoundError as error:
                    if error.code != "DeploymentNotFound":
                        raise
                    # Never retry on another model: that would change quality and cost unnoticed.
                    raise Stopped(f"Model {agent_model(agent)} is not deployed in Foundry") from None
                record_usage(span, response)
                if on_usage is not None:
                    on_usage(span.attributes)
                return response

        def ask(agent, message):
            if task_requirements and agent == "Approver" and not question and not verbatim:
                return tracked_review(request, message, task_requirements)
            response = request(agent, message)
            calls = [item for item in response.output if item.type == "function_call"]
            if any(item.name == "get_task_context" for item in calls):
                reject_lookups(calls, "Unexpected tool request outside tracked review")
            if question:
                return response
            if calls:
                reject_lookups(calls, "Unexpected tool request outside question mode")
            return final_answer(response, verbatim=verbatim)

        yield ask


def main():
    from azure.core.exceptions import AzureError
    from openai import OpenAIError

    if len(sys.argv) != 2 or not sys.argv[1].strip():
        raise SystemExit('Usage: python factory/orchestrator.py "what you want built"')
    sys.stdout.reconfigure(errors="replace")

    try:
        with connect() as ask:
            files = build(ask, sys.argv[1].strip(), read_files())
    except RetriesExhausted:
        raise SystemExit(f"\nSTOPPED: Still not right after {MAX_RETRIES} retries") from None
    except Stopped as reason:
        raise SystemExit(f"\nSTOPPED: {reason}") from None
    except (AzureError, OpenAIError) as error:
        raise SystemExit(f"\nAZURE ERROR: {hide_azure_details(str(error))}") from None

    print("\nAPPROVED")
    save(files)
    if result_file := os.environ.get("RESULT_FILE"):
        listed = [{"path": path, "content": content} for path, content in files.items()]
        Path(result_file).write_text(json.dumps({"files": listed}), encoding="utf-8")


if __name__ == "__main__":
    main()
