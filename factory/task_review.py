"""Two stateless Approver turns. Neither operation has a GitHub client."""

import re

from review_findings import (REFERENCE, SEVERITIES, TEXT, choice, completed_call,
                             fields, many, report, require)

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
GENERAL = ("privacy", "independent review", "test coverage", "scope", "description accuracy",
           "permissions", "reliability", "maintainability")


def hint(rule, area, reason):
    return f"- {rule} ({area}): {REASONS[reason]}"


SITUATIONS = ("missing input", "empty input", "zero input", "boundary input", "invalid input",
              "valid input", "repeated input", "failed check", "missing evidence", "changed revision",
              "timeout", "retry", "untrusted input", "unauthorized request", "release", "rollback",
              "partial failure", "disclosure", "missing check", "conflicting records")
VALUES = ("zero", "blank", "a value", "an error", "success", "failure", "approval", "rejection",
          "a stop", "a retry", "no change", "a change", "a record", "no record", "a match",
          "a mismatch", "the original value", "the latest value", "a check", "no check",
          "a reported result", "no result", "a redacted value", "a credential", "personal data",
          "private diagnostics", "a single action", "duplicate actions", "ordered output", "lost ordering")
CAUSES = {
    "early return": "The early return skips the required result.",
    "wrong branch": "The condition selects the wrong outcome.",
    "wrong value": "The calculation produces the wrong value.",
    "stale read": "A stale read uses the wrong revision.",
    "missing guard": "A missing guard allows a prohibited action.",
    "missing behavior": "The required case is not handled.",
    "weak test": "The check would pass with the wrong result.",
    "missing test": "No check catches this wrong result.",
    "missing result": "The check has no reported outcome. What did it return?",
    "missing check": "The reported outcome has no supporting check.",
    "disclosure": "The output exposes protected information.",
    "lost update": "The update overwrites an earlier result.",
    "unhandled failure": "The failure leaves the operation incomplete.",
}
FIXES = {
    "wrong branch": "Change the condition to select the required branch",
    "wrong value": "Correct the calculation at the cited location",
    "stale read": "Read the required revision before using the value",
    "missing guard": "Check the precondition before acting",
    "missing behavior": "Implement the missing case",
    "lost update": "Preserve the earlier result when updating",
    "unhandled failure": "Handle the failure before continuing",
}
EFFECTS = ("incorrect output", "lost data", "blocked operation", "unintended action",
           "disclosure", "undetected regression", "unverified result", "misleading guidance")
SCHEMA = fields(decision=choice(("APPROVE", "CHANGES")), failed=many(fields(
    id=TEXT, severity=choice(SEVERITIES), locations=many(REFERENCE), situation=choice(SITUATIONS),
    expected=choice(VALUES), predicted=choice(VALUES), cause=choice(CAUSES), impact=choice(EFFECTS))))


def findings(items, assigned, evidence, decision):
    grouped = {}
    seen = set()
    for item in items:
        rule, cause, situation = item["id"], item["cause"], item["situation"]
        require(rule in assigned or rule in GENERAL)
        absent = cause in ("missing behavior", "missing test")
        require(absent == (not item["locations"]))
        if absent:
            require(rule in assigned)
        require(item["expected"] != item["predicted"])
        require((situation == "missing evidence") == (cause in ("missing result", "missing check")))
        require((cause in ("missing result", "missing check")) == (item["impact"] == "unverified result"))
        require((cause in ("weak test", "missing test")) == (item["impact"] == "undetected regression"))
        require((cause == "disclosure") == (item["impact"] == "disclosure"))
        key = rule, cause, situation, item["expected"], item["predicted"]
        for location in item["locations"] or [None]:
            ref = (location["file"], location["line"]) if location else None
            where = rule, cause, situation, ref
            require(where not in seen)
            seen.add(where)
        if key not in grouped:
            grouped[key] = dict(item, locations=list(item["locations"]))
        else:
            first = grouped[key]
            require(first["impact"] == item["impact"] and first["locations"] and item["locations"])
            first["locations"].extend(item["locations"])
            first["severity"] = min(first["severity"], item["severity"], key=SEVERITIES.index)

    def render(item):
        rule, cause = item["id"], item["cause"]
        expected, predicted = item["expected"], item["predicted"]
        situation = item["situation"]
        refs = []
        locations = item["locations"]
        if not locations:
            refs.append("assigned requirement")
        for (file, line), text in evidence.references(locations) if locations else ():
            if cause in ("missing result", "missing check"):
                require(file == 0 and rule in assigned and re.match(rf"^- {rule}: \S", text))
                require(situation == "missing evidence" and (expected, predicted) == (
                    ("a reported result", "no result") if cause == "missing result" else ("a check", "no check")))
            elif rule == "description accuracy":
                require(file <= 0)
            elif cause != "disclosure" and rule not in ("independent review", "scope"):
                require(file > 0)
            refs.append(f"{evidence.paths[file] if file <= 0 else f'file {file}'} line {line}")
        if cause in ("missing result", "missing check"):
            detail = CAUSES[cause] + " Report the check and the observed result for this criterion."
        elif cause == "disclosure":
            require(predicted in ("a credential", "personal data", "private diagnostics"))
            require(expected == "a redacted value")
            detail = (f"{situation}: expected {expected}; predicted {predicted}. {CAUSES[cause]} "
                      f"Impact: disclosure. Fix: Remove {predicted}. Verify only redacted values remain.")
        else:
            if cause in ("weak test", "missing test"):
                mismatch = f"{situation}: the checks would allow {predicted} instead of {expected}."
                fix = f"Add an assertion that rejects {predicted} and requires {expected}"
            else:
                mismatch = f"{situation}: expected {expected}; predicted {predicted}."
                fix = f"Return {expected} in that branch" if cause == "early return" else FIXES[cause]
            detail = (f"{mismatch} {CAUSES[cause]} Impact: {item['impact']}. "
                      f"Fix: {fix}. Verify {expected} for {situation}.")
        label = rule if rule in assigned else f"general: {rule}"
        return f"{label} | {', '.join(refs)} | {detail}"

    text = report(decision, list(grouped.values()), render)
    if items:
        text += "\n\nFile numbers start at 1 in reviewed diff order. Lines refer to the resulting files."
    return text


def operation(request, history, name):
    response = request("Approver", history.copy())
    result = completed_call(response, name, fields() if name == READ else SCHEMA)
    history.extend(response.output)
    return result


def decide(request, evidence, assignment):
    history = [{"role": "user", "content": "REVIEW MODE: TRACKED TASK\n" + evidence.prompt}]
    step = READ
    try:
        call_id, _ = operation(request, history, READ)
        history.append({"type": "function_call_output", "call_id": call_id, "output": assignment})
        print(f"{READ}: success")
        step = SUBMIT
        result_id, result = operation(request, history, SUBMIT)
        require(result_id != call_id)
        decision, failed = result["decision"], result["failed"]
        assigned = set(re.findall(r"^(AC-[0-9]{2}): ", assignment, re.MULTILINE))
        require(assigned)
        text = findings(failed, assigned, evidence, decision)
        step = None
    finally:
        if step:
            print(f"{step}: failed")
    print(f"{SUBMIT}: {decision}")
    return decision == "APPROVE", text
