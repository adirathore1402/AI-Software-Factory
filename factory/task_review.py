"""Two stateless Approver turns. Neither operation has a GitHub client."""

import json
import re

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


def findings(items, assigned):
    hints = {}
    for item in items:
        if not isinstance(item, dict) or item.keys() != {"id", "area", "reason"}:
            raise ValueError("Malformed finding")
        rule, area, reason = item["id"], item["area"], item["reason"]
        if rule not in assigned or rule in hints or area not in AREAS or reason not in REASONS:
            raise ValueError("Invalid finding")
        hints[rule] = hint(rule, area, reason)
    return hints


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate field")
    return fields


def completed_call(response, name):
    outputs = [item for item in response.output if item.type != "reasoning"]
    if (response.status != "completed" or getattr(response, "error", None) is not None
            or getattr(response, "incomplete_details", None) is not None or len(outputs) != 1):
        raise ValueError("Expected one completed operation")
    call = outputs[0]
    if (call.type != "function_call" or call.name != name or call.status != "completed"
            or not isinstance(call.call_id, str) or not call.call_id.strip() or not isinstance(call.arguments, str)):
        raise ValueError("Invalid operation")
    args = json.loads(call.arguments, object_pairs_hook=unique_fields)
    if not isinstance(args, dict):
        raise ValueError("Expected an object")
    return call.call_id, args


def operation(request, history, name):
    response = request("Approver", history.copy())
    result = completed_call(response, name)
    history.extend(response.output)
    return result


def decide(request, message, assignment):
    history = [{"role": "user", "content": "REVIEW MODE: TRACKED TASK\n" + message}]
    step = READ
    try:
        call_id, args = operation(request, history, READ)
        if args:
            raise ValueError("Unexpected arguments")
        history.append({"type": "function_call_output", "call_id": call_id, "output": assignment})
        print(f"{READ}: success")
        step = SUBMIT
        result_id, result = operation(request, history, SUBMIT)
        if result_id == call_id or result.keys() != {"decision", "failed"}:
            raise ValueError("Invalid submission")
        decision, failed = result["decision"], result["failed"]
        assigned = set(re.findall(r"^(AC-[0-9]{2}): ", assignment, re.MULTILINE))
        if (not assigned or decision not in ("APPROVE", "CHANGES") or not isinstance(failed, list)
                or (decision == "APPROVE" and failed)):
            raise ValueError("Invalid decision")
        hints = findings(failed, assigned)
        step = None
    except (ValueError, RecursionError, AttributeError, TypeError):
        raise Problem(f"Invalid tracked task operation: {step}") from None
    finally:
        if step:
            print(f"{step}: failed")
    print(f"{SUBMIT}: {decision}")
    report = f"Tracked task: {decision}"
    if hints:
        report += f" ({', '.join(hints)})\n\n" + "\n".join(hints.values())
    return decision == "APPROVE", report
