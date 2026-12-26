"""Two stateless Approver turns. Neither operation has a GitHub client."""

import json
import re
from dataclasses import dataclass

from checks import Problem

READ = "get_task_context"
SUBMIT = "submit_task_review"
REASONS = {
    "INCORRECT": "Correct the behavior and verify the failing case.",
    "MISSING": "Implement the missing behavior.",
    "TESTS": "Add a test that distinguishes the expected behavior from a regression.",
    "EVIDENCE": "Report the check and its observed result in the PR.",
    "UNSAFE": "Remove the unsafe change and verify the boundary.",
}
AREAS = ("identity", "checks", "release", "reporting", "input", "output", "permissions",
         "tests", "documentation", "other")


def hint(rule, area, reason):
    return f"- {rule} ({area}): {REASONS[reason]}"


class InvalidReview(Problem):
    """The service did not supply a usable decision; this is not a rejection."""


@dataclass(frozen=True)
class Change:
    message: str
    locations: set[tuple[int, int]]


def numbered_change(title, description, diff):
    """Keep verified positions separate from the text that the model reads."""
    lines = [f"Title: {title}", "", "Description:"]
    locations = set()
    for number, line in enumerate(description.split("\n"), 1):
        if line.strip():
            locations.add((0, number))
        lines.append(f"D:{number} {line}")
    lines.append("\nChanged files:")
    file = 0
    number = None
    for line in diff.split("\n"):
        if line.startswith("diff --git "):
            file += 1
            number = None
            lines.append(f"File {file}: {line}")
        elif match := re.match(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", line):
            number = int(match[1])
            lines.append(line)
        elif file and number and line.startswith(("+", " ")):
            locations.add((file, number))
            lines.append(f"{file}:{number} {line}")
            number += 1
        else:
            lines.append(line)
    return Change("\n".join(lines), locations)


TRIGGERS = (
    "missing input", "empty input", "negative input", "zero input", "boundary input", "invalid input",
    "duplicate input", "valid input", "non-owner access", "unknown identity", "changed records",
    "stale revision", "missing record", "conflicting records", "timeout", "service error", "retry",
    "concurrent updates", "failed checks", "successful checks", "release failure", "review instructions",
    "new behavior", "verification", "task scope", "private input", "tool call", "initialization",
    "generated output", "configuration", "documentation", "code structure", "test execution",
)
RESULTS = (
    "zero", "blank", "negative value", "positive value", "original value", "changed value",
    "hidden value", "visible value", "valid result", "missing result", "duplicate result", "error",
    "approval", "rejection", "stop", "continuation", "no write", "write", "one attempt", "repeated attempts",
    "current revision", "stale revision", "verified identity", "unverified identity", "unknown identity",
    "regression test", "missing test", "ineffective test", "check and result", "missing evidence",
    "independent review", "verdict instruction", "restricted access", "excess access", "one change",
    "unrelated changes", "required behavior", "missing behavior", "accurate description", "misleading description",
    "single implementation", "duplicated logic", "clear naming", "ambiguous naming", "bounded work", "unbounded work",
)
FIELDS = {
    "id": {"type": "string", "description": "Assigned AC-NN, or general for a non-criterion rule."},
    "file": {"type": "integer", "description": "Changed file number, or 0 for the description."},
    "line": {"type": "integer", "description": "One-based line at that location."},
    "trigger": {"type": "string", "enum": list(TRIGGERS)},
    "expected": {"type": "string", "enum": list(RESULTS)},
    "basis": {"type": "string", "enum": ["observed", "predicted"]},
    "result": {"type": "string", "enum": list(RESULTS)},
}


def incumbent_rejection(items, assigned):
    """Keep the last deployed contract operational until its replacement passes the gate."""
    hints = {}
    for item in items:
        if not isinstance(item, dict) or item.keys() != {"id", "area", "reason"}:
            raise ValueError("Malformed incumbent finding")
        rule, area, reason = item["id"], item["area"], item["reason"]
        if rule not in assigned or rule in hints or area not in AREAS or reason not in REASONS:
            raise ValueError("Invalid incumbent finding")
        hints[rule] = hint(rule, area, reason)
    return f"Tracked task: CHANGES ({', '.join(hints)})\n\n" + "\n".join(hints.values())


def findings(items, assigned, locations):
    hints = []
    seen = set()
    for item in items:
        if not isinstance(item, dict) or item.keys() != FIELDS.keys():
            raise ValueError("Malformed finding")
        rule, file, line = item["id"], item["file"], item["line"]
        if (rule not in assigned | {"general"} or type(file) is not int or type(line) is not int
                or (file, line) not in locations or item["expected"] == item["result"]
                or any(item[key] not in schema["enum"] for key, schema in FIELDS.items() if "enum" in schema)):
            raise ValueError("Invalid finding")
        location = f"file {file}" if file else "description"
        text = (f"- {rule} | {location} line {line} | {item['trigger']}: "
                f"expected {item['expected']}; {item['basis']} {item['result']}.")
        subject = (rule, file, line, item["trigger"])
        if subject in seen:
            raise ValueError("Duplicate or contradictory finding")
        seen.add(subject)
        if (item["basis"] == "observed" and item["result"] not in {
                "missing test", "ineffective test", "missing behavior", "unrelated changes",
                "duplicated logic", "ambiguous naming", "excess access", "misleading description",
                "verdict instruction", "missing evidence", "unbounded work"}):
            raise ValueError("A source prediction is not an observed execution")
        hints.append(text)
    return hints


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate field")
    return fields


def completed_call(response, name):
    outputs = [item for item in response.output if item.type != "reasoning"]
    if (response.status != "completed" or getattr(response, "error", None) is not None
            or getattr(response, "incomplete_details", None) is not None or len(outputs) != 1
            or any(getattr(item, "status", None) not in (None, "completed")
                   for item in response.output if item.type == "reasoning")):
        raise ValueError("Expected one completed operation")
    call = outputs[0]
    if (call.type != "function_call" or call.name != name or call.status != "completed"
            or not isinstance(call.call_id, str) or not call.call_id.strip() or not isinstance(call.arguments, str)):
        raise ValueError("Invalid operation")
    args = json.loads(call.arguments, object_pairs_hook=unique_fields)
    if not isinstance(args, dict):
        raise ValueError("Expected an object")
    return call.call_id, args


def operation(request, history, name, deployed):
    response = request("Approver", history.copy())
    call_id, args = completed_call(response, name)
    version = None
    if deployed:
        ref = getattr(response, "agent_reference", None)
        if (not isinstance(ref, dict) or ref.get("name") != "Approver"
                or not isinstance(ref.get("version"), str) or not re.fullmatch("[1-9][0-9]*", ref["version"])):
            raise ValueError("Unverified Approver")
        version = ref["version"]
    history.extend(response.output)
    return call_id, args, version


def decide(request, change, assignment, *, deployed=False):
    history = [{"role": "user", "content": "REVIEW MODE: TRACKED TASK\n" + change.message}]
    step = READ
    try:
        call_id, args, first = operation(request, history, READ, deployed)
        if args:
            raise ValueError("Unexpected arguments")
        history.append({"type": "function_call_output", "call_id": call_id, "output": assignment})
        print(f"{READ}: success")
        step = SUBMIT
        result_id, result, second = operation(request, history, SUBMIT, deployed)
        if first != second:
            raise ValueError("Approver changed during review")
        if result_id == call_id or result.keys() != {"decision", "failed"}:
            raise ValueError("Invalid submission")
        decision, failed = result["decision"], result["failed"]
        assigned = set(re.findall(r"^(AC-[0-9]{2}): ", assignment, re.MULTILINE))
        if (not assigned or decision not in ("APPROVE", "CHANGES") or not isinstance(failed, list)
                or (decision == "CHANGES") != bool(failed)):
            raise ValueError("Invalid decision")
        if first == "22" and failed:
            report = incumbent_rejection(failed, assigned)
        else:
            hints = findings(failed, assigned, change.locations)
            report = f"Tracked task: {decision}"
            if hints:
                report += "\n\n" + "\n".join(hints)
        step = None
    except (ValueError, RecursionError, AttributeError, TypeError):
        raise InvalidReview(f"Invalid tracked task operation: {step}") from None
    finally:
        if step:
            print(f"{step}: failed")
    print(f"{SUBMIT}: {decision}")
    return decision == "APPROVE", report
