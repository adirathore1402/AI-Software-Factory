"""Frozen, synthetic tracked reviews. Only the grader reads the answer keys."""

import hashlib
import json
from pathlib import Path

from checks import Problem
from review_pr import as_comment, review, with_prior_findings
from task_review import decide

FOLDER = Path(__file__).resolve().parent
INPUTS = "f967f374a0e0ce040de733123038f4640c92615bd9b3c95f5831e04ca36fbe92"
PUBLIC = "572fbdc0050c0f07436e3bedd7cb862a2ead7bd456a09dffb44c176b9a3da3b0"
HEAD = "a" * 40


def frozen(name, expected):
    # The original Windows fixtures were frozen with CRLF before any prompt change.
    data = (FOLDER / name).read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    if hashlib.sha256(data).hexdigest() != expected:
        raise Problem("Review benchmark changed")
    return json.loads(data)


def example(defaults, case):
    task = {**defaults, **case}
    assignment = task["assignment"]
    if "prior_failed" in case:
        old = case["prior_replace"]
        current = dict(task["files"])
        current.update(case.get("replace", {}))
        if not any(current[path] != source for path, source in old.items()):
            raise Problem("Missing correction in follow-up")
        prior = "Tracked task: CHANGES (" + ", ".join(case["prior_failed"]) + ")"
        assignment = with_prior_findings(assignment, as_comment(False, prior, "b" * 40))
        if not assignment.endswith("Earlier findings to recheck: " + ", ".join(case["prior_failed"])):
            raise Problem("Missing verified prior findings")
    diff = ""
    for path, original in task["files"]:
        if path in task.get("omit", []):
            continue
        lines = task.get("replace", {}).get(path, original).splitlines()
        diff += (f"diff --git a/{path} b/{path}\nnew file mode 100644\n--- /dev/null\n+++ b/{path}\n"
                 f"@@ -0,0 +1,{len(lines)} @@\n")
        diff += "".join("+" + line + "\n" for line in lines)
    return task["title"], task["description"] + task.get("append_description", ""), diff, assignment


def measure(request):
    inputs = frozen("reviewer-cases-v2.json", INPUTS)
    public = frozen("reviewer-public-v2.json", PUBLIC)
    if public["inputs_sha256"] != INPUTS:
        raise Problem("Wrong review benchmark answers")
    for key, case in inputs["cases"].items():
        title, body, diff, assignment = example(inputs["defaults"], case)

        def ask(agent, message):
            if agent != "Approver":
                raise Problem("Unexpected benchmark role")
            return decide(request, message, assignment)

        approved, report = review(ask, title, body, diff, diff, assignment=assignment)
        comment = as_comment(approved, report, HEAD)
        wanted = inputs["scoring"][key][0] == "APPROVE"
        if wanted:
            reports = [public["approval"]]
        else:
            lines = [public["blockers"][key], *public["alternatives"].get(key, [])]
            reports = ["Tracked task: CHANGES\n\n- " + line for line in lines]
        heading = "✅ Approval bot: approved" if wanted else "❌ Approval bot: changes needed"
        expected = {f"### {heading}\n\n{text}\n\n_Reviewed commit aaaaaaa. Every new commit is reviewed again._\n"
                    for text in reports}
        yield key, approved == wanted, comment in expected
