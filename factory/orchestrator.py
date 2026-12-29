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
from review_findings import CODE_TOOL, Evidence, InvalidReview, code_review
from specs import SUBMIT as SPEC_TOOL

MAX_RETRIES = 3
APPROVER_OUTPUT_LIMIT = 16_384
RETRY = ContextVar("retry", default=0)


class Stopped(Exception):
    """The factory stopped and a person needs to look. `code` is safe to publish, the reason is not."""

    def __init__(self, reason, code=None):
        super().__init__(reason)
        self.code = code
        self.stage = None

    def at(self, stage):
        self.stage = stage
        return self


class RetriesExhausted(Stopped):
    """Private test and review feedback must not leave the retry loop."""


def recorder():
    """Return `note(event)`. After every step it leaves the fixed event names for progress.py."""
    path, events = os.environ.get("GITHUB_OUTPUT"), []

    def note(event):
        events.append(event)
        if path:
            try:
                # GitHub keeps the last value.
                with open(path, "a", encoding="utf-8") as output:
                    output.write(f"progress={' '.join(events)}\n")
            except OSError:
                print("The progress record could not be saved")

    return note


def ask_attempt(ask, agent, message, attempt):
    """Keep retry metadata out of the prompt and the two-argument agent interface."""
    token = RETRY.set(attempt)
    try:
        return ask(agent, message)
    finally:
        RETRY.reset(token)


def build(ask, request, existing, note=lambda event: None):
    """Return the approved files. `ask(agent, message)` returns an agent's reply."""
    guard(ask, f"{folders()}\n\nRequest: {request}")
    plan = ask_for_plan(ask, request)
    note("plan")

    current, problems, previous = dict(existing), "", ""
    for attempt in range(MAX_RETRIES + 1):
        reply = ask_attempt(ask, "Developer", developer_message(request, plan, current, problems), attempt)
        try:
            changed, _ = parse_files(reply)
            if not changed:
                raise Stopped("The Developer made no changes", "no-change")
            candidate = {**current, **changed}
            check_secrets(candidate)
            check_safe_to_run(candidate)
        except Problem as problem:
            problems = str(problem)
            note("format")
            continue
        current = candidate

        changes = {path: text for path, text in current.items() if existing.get(path) != text}
        if not changes:
            raise Stopped("The Developer's files are the same as the ones already there", "no-change")
        review = f"Request: {request}\n\n"
        if existing:
            review += f"Files before the change:\n{show(existing)}\n\n"
        review += f"Code change:\n{show(changes)}"

        guard(ask, f"{folders()}\n\n{review}")

        passed, output = run_tests(current)
        print("Tests passed" if passed else "Tests failed")
        if not passed:
            problems = f"The tests failed:\n{output}"
            note("failed")
            continue
        note("tested")

        evidence = Evidence.proposal(request, changes)
        prompt = "REVIEW MODE: PROPOSAL\n" + evidence.prompt
        if existing:
            prompt += f"\n\nFiles before the change (not citable):\n{show(existing)}"
        if previous:
            prompt += f"\n\nEarlier findings (old locations, recheck independently):\n{previous}"
        try:
            response = ask("Reviewer", prompt + "\n\nTest results: all passed")
            verdict, reply = code_review(response, evidence)
        except InvalidReview:
            raise Stopped("The Reviewer returned invalid evidence", "unclear") from None
        if verdict == "APPROVE":
            note("approved")
            return changes
        if verdict == "REJECT":
            raise Stopped("The Reviewer rejected this change", "refused")
        problems = reply
        previous = reply
        note("changes")

    raise RetriesExhausted(f"Still not right after {MAX_RETRIES} retries", "retries")


def guard(ask, message):
    verdict, _ = ask_for_decision(ask, "Security-Guard", message, ["ALLOW", "BLOCK"])
    if verdict == "BLOCK":
        raise Stopped("The Security Guard blocked this", "blocked")


def ask_for_decision(ask, agent, message, allowed):
    for attempt in range(2):
        reply = ask_attempt(ask, agent, message, attempt)
        first_line = reply.partition("\n")[0].strip()
        for word in allowed:
            if first_line == f"DECISION: {word}":
                return word, reply
    raise Stopped(f"{agent} did not give a clear decision", "unclear")


def ask_for_plan(ask, request):
    for attempt in range(2):
        plan = ask_attempt(ask, "Planner", request, attempt)
        if plan.startswith("1."):
            return plan
    raise Stopped("The Planner did not give a numbered plan", "no-plan")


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


@contextmanager
def connect(*, on_usage=None, verbatim=False, question=False, assignment="", validation=False):
    """Sign in to Foundry and give back `ask(agent, message)`."""
    from azure.ai.projects import AIProjectClient
    from azure.core.exceptions import AzureError
    from azure.identity import AzureCliCredential
    from dotenv import load_dotenv
    from httpx import HTTPError, InvalidURL
    from openai import BadRequestError, NotFoundError, OpenAIError
    from telemetry import record_usage, trace_run

    # The factory's own settings, never those of the project.
    load_dotenv(FACTORY.parent / ".env")
    if assignment and not os.environ.get("FOUNDRY_PROJECT_ENDPOINT", "").strip():
        raise Stopped("Missing model configuration", "provider-error")

    with trace_run() as call, AzureCliCredential() as credential, AIProjectClient(
        endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"], credential=credential, allow_preview=True
    ) as project:

        def opening(message):
            """The review text, also when a form correction continues the conversation."""
            if isinstance(message, list) and message and isinstance(message[0], dict) and (
                    message[0].get("role") == "user"):
                message = message[0].get("content")
            return message if isinstance(message, str) else ""

        def review_form(agent, message):
            """The form an ordinary or spec review must hand in, or None."""
            text = opening(message)
            if question or verbatim or assignment or not text:
                return None
            if validation and agent == "Spec-Validator":
                return SPEC_TOOL
            if agent == "Approver":
                for mode, form in (("REVIEW MODE: ORDINARY\n", CODE_TOOL), ("REVIEW MODE: SPEC\n", SPEC_TOOL)):
                    if text.startswith(mode):
                        return form
            return None

        def request(agent, message):
            with call(agent) as span:
                span.set_attribute("factory.retry", RETRY.get())
                try:
                    # Each agent's own endpoint needs only permission to talk to it, not to edit it.
                    with project.get_openai_client(agent_name=agent) as client:
                        form = review_form(agent, message)
                        # A correction sends the reasoning back, and nothing is stored between requests.
                        options = {"include": ["reasoning.encrypted_content"]} if assignment or form else {}
                        if form:
                            options["tool_choice"] = {"type": "function", "name": form}
                        if validation and agent == "Spec-Validator":
                            client = client.with_options(timeout=60, max_retries=0)
                        elif agent == "Approver":
                            client = client.with_options(max_retries=0)
                            options["max_output_tokens"] = APPROVER_OUTPUT_LIMIT
                        response = client.responses.create(input=message, store=False, **options)
                except BadRequestError as error:
                    if error.code != "content_filter":
                        raise
                    raise Stopped("Azure's safety filter blocked this", "blocked") from None
                except NotFoundError as error:
                    if error.code != "DeploymentNotFound":
                        raise
                    # Never retry on another model: that would change quality and cost unnoticed.
                    raise Stopped(f"Model {agent_model(agent)} is not deployed in Foundry", "azure") from None
                record_usage(span, response)
                if on_usage is not None:
                    on_usage(span.attributes)
                if agent == "Approver":
                    tokens = getattr(getattr(response, "usage", None), "output_tokens", None)
                    if type(tokens) is int and tokens >= APPROVER_OUTPUT_LIMIT:
                        raise Stopped("Approver reached its output limit", "output-limit")
                # Tracked reviews check the envelope, tool call and submission together.
                if agent == "Approver" and not assignment and (
                    response.status != "completed" or getattr(response, "error", None) is not None
                    or getattr(response, "incomplete_details", None) is not None
                    or any(getattr(item, "status", None) not in (None, "completed")
                           if item.type == "reasoning" else getattr(item, "status", None) != "completed"
                           for item in response.output)
                ):
                    raise Stopped("Incomplete Approver response")
                return response

        def tracked_request(agent, message):
            try:
                return request(agent, message)
            except (AzureError, OpenAIError, HTTPError, InvalidURL):
                raise Stopped("Tracked model request failed", "provider-error") from None

        def ask(agent, message):
            if isinstance(message, list) and not review_form(agent, message):
                raise Stopped("Only a review form correction can continue a conversation")
            if validation:
                if question or verbatim or assignment or agent not in ("Spec-Validator", "Approver"):
                    raise Stopped("Invalid specification review mode")
                if agent == "Spec-Validator":
                    return request(agent, message)
            if assignment:
                if agent != "Approver" or question or verbatim:
                    raise Stopped("Invalid tracked task mode")
                from task_review import decide

                return decide(tracked_request, message, assignment)
            response = request(agent, message)
            if question:
                return response
            # Azure can also report these in a normal reply.
            if response.status == "failed":
                raise Stopped("Azure could not answer", "azure")
            if getattr(getattr(response, "incomplete_details", None), "reason", None) == "content_filter":
                raise Stopped("Azure's safety filter blocked this", "blocked")
            if agent == "Reviewer" and opening(message).startswith("REVIEW MODE: PROPOSAL\n"):
                return response
            if agent == "Approver" and not verbatim and opening(message).startswith(
                    ("REVIEW MODE: ORDINARY\n", "REVIEW MODE: SPEC\n")):
                return response
            if any(item.type == "function_call" for item in response.output):
                raise Stopped("Unexpected tool request outside question mode")
            return final_answer(response, verbatim=verbatim)

        yield ask


def main():
    from azure.core.exceptions import AzureError
    from openai import OpenAIError

    if len(sys.argv) != 2 or not sys.argv[1].strip():
        raise SystemExit('Usage: python factory/orchestrator.py "what you want built"')
    sys.stdout.reconfigure(errors="replace")

    note, connected = recorder(), False
    try:
        with connect() as ask:
            connected = True
            # Recorded here, because signing out can fail too and would hide the first reason.
            try:
                files = build(ask, sys.argv[1].strip(), read_files(), note)
            except Stopped as reason:
                if reason.code:
                    note(f"stop-{reason.code}")
                raise
            except (AzureError, OpenAIError):
                note("stop-azure")
                raise
    except Stopped as reason:
        raise SystemExit(f"\nSTOPPED: {reason}") from None
    except (AzureError, OpenAIError):
        if not connected:
            note("stop-azure")
        raise SystemExit("\nAZURE ERROR: Agent session did not finish") from None

    print("\nAPPROVED")
    save(files)
    if result_file := os.environ.get("RESULT_FILE"):
        listed = [{"path": path, "content": content} for path, content in files.items()]
        Path(result_file).write_text(json.dumps({"files": listed}), encoding="utf-8")


if __name__ == "__main__":
    main()
