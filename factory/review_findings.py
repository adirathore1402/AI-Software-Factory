"""Review tools and host-verified citations. No repository or network access."""

import json
import re
from dataclasses import dataclass
from urllib.parse import quote as urlquote

from checks import Problem, check_secrets


STAGES = ("model-request", "get_task_context", "submit_task_review")
CHECKS = ("invalid-review", "review-incomplete", "provider-error", "provider-blocked", "output-limit",
          "incomplete-response", "missing-call", "extra-output", "call-shape", "submission-shape",
          "criterion", "location", "finding-rules", "decision-rules", "correction", "report-size")


def diagnostic(stage, check):
    stage = stage if stage in STAGES else "model-request"
    check = check if check in CHECKS else "invalid-review"
    return f"stage={stage} check={check}"


class InvalidReview(Problem):
    """A bad submission is not a decision about the submitted work."""

    def __init__(self, message="Review evidence is invalid. No decision was recorded.", *, check="invalid-review"):
        super().__init__(message)
        self.check = check
        self.stage = None
        # The tool name of a review form that was not handed in exactly once.
        self.form = None

    def at(self, stage):
        self.stage = stage
        return self


def require(condition, check="invalid-review"):
    if not condition:
        raise InvalidReview(check=check)


def fields(**properties):
    return {"type": "object", "properties": properties, "required": list(properties),
            "additionalProperties": False}


def choice(values):
    return {"type": "string", "enum": list(values)}


def many(item):
    return {"type": "array", "items": item}


def validate(value, schema):
    """Enforce the same closed shapes locally, even for a stale agent definition."""
    kind = schema["type"]
    if kind == "object":
        require(isinstance(value, dict) and value.keys() == schema["properties"].keys(), "submission-shape")
        for key, field in schema["properties"].items():
            validate(value[key], field)
    elif kind == "array":
        require(isinstance(value, list), "submission-shape")
        for item in value:
            validate(item, schema["items"])
    elif kind == "integer":
        require(type(value) is int, "submission-shape")
    else:
        require(kind == "string" and isinstance(value, str) and value.isprintable() and len(value) <= 400,
                "submission-shape")
        if "enum" in schema:
            require(value in schema["enum"], "submission-shape")


def unique_fields(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "submission-shape")
    return result


def completed_call(response, name, schema=None):
    """Return the call ID and arguments. Without a schema the caller must check the shape itself."""
    try:
        require(response.status != "failed" and getattr(response, "error", None) is None, "provider-error")
        details = getattr(response, "incomplete_details", None)
        reason = details.get("reason") if isinstance(details, dict) else getattr(details, "reason", None)
        require(response.status == "completed" and details is None,
                "output-limit" if response.status == "incomplete" and reason == "max_output_tokens"
                else "incomplete-response")
        calls = [item for item in response.output if item.type != "reasoning"]
        require(any(item.type == "function_call" for item in calls), "missing-call")
        require(len(calls) == 1, "extra-output")
        call = calls[0]
        require(call.name == name and isinstance(call.call_id, str) and call.call_id.strip()
                and isinstance(call.arguments, str), "call-shape")
        require(call.status == "completed" and all(getattr(item, "status", None) in (None, "completed")
                                                   for item in response.output), "incomplete-response")
        data = json.loads(call.arguments, object_pairs_hook=unique_fields)
        if schema is not None:
            validate(data, schema)
        return call.call_id, data
    except InvalidReview as error:
        check = error.check
    except (ValueError, RecursionError):
        check = "submission-shape"
    except (TypeError, AttributeError, LookupError):
        check = "call-shape"
    error = InvalidReview("Reviewer returned an invalid decision. No decision was recorded.", check=check)
    if check in ("missing-call", "extra-output", "call-shape"):
        error.form = name
    raise error from None


SEVERITIES = ("High", "Medium", "Low")
TEXT = {"type": "string"}
NUMBER = {"type": "integer"}
REFERENCE = fields(file=NUMBER, line=NUMBER)
CODE_TOOL = "submit_code_review"
CODE_FINDING = fields(
    kind=choice(("code", "missing")),
    severity=choice(SEVERITIES), rule=TEXT, situation=TEXT, expected=TEXT, predicted=TEXT,
    cause=TEXT, impact=TEXT, correction=TEXT, verification=TEXT,
    locations=many(fields(file=NUMBER, line=NUMBER, quote=TEXT)),
)


def code_schema(reviewer=True):
    decisions = ("APPROVE", "CHANGES", "REJECT") if reviewer else ("APPROVE", "CHANGES")
    return fields(decision=choice(decisions), findings=many(CODE_FINDING))


def report(decision, findings, render):
    require(bool(findings) == (decision != "APPROVE"))
    if not findings:
        return "APPROVE: 0 blockers"
    ordered = sorted(findings, key=lambda item: SEVERITIES.index(item["severity"]))
    entries = [render(item) for item in ordered]
    require(len(set(entries)) == len(entries))
    lines = [f"{decision}: {len(entries)} blocker{'s' if len(entries) != 1 else ''}"]
    for number, (item, entry) in enumerate(zip(ordered, entries), 1):
        lines.append(f"{number}. [{item['severity']}] {entry}")
    result = "\n\n".join(lines)
    require(len(result) < 64000)
    return result


def numbered(text):
    return "\n".join(f"{i}: {line}" for i, line in enumerate(text.split("\n"), 1))


def git_name(name):
    """Undo the quotes that git puts around a file name with special characters."""
    if len(name) < 2 or name[0] != '"' or name[-1] != '"':
        return name
    special = {"t": "\t", "n": "\n", "r": "\r", "a": "\a", "b": "\b", "f": "\f", "v": "\v"}
    return re.sub(r"\\([0-7]{3}|.)", lambda match: chr(int(match[1], 8)) if match[1].isdigit()
                  else special.get(match[1], match[1]), name[1:-1])


@dataclass
class Evidence:
    prompt: str
    paths: dict
    lines: dict
    added: frozenset = frozenset()

    @classmethod
    def change(cls, title, description, diff):
        paths = {-1: "PR title", 0: "PR description"}
        lines = {(-1, 1): title}
        # The mark keeps a quote from running across a hidden comment. No valid quote can contain it.
        visible = re.sub(r"<!--.*?(?:-->|\Z)", lambda m: "\n" * m[0].count("\n") or "\0", description, flags=re.S)
        lines.update({(0, i): line if line.strip("\0 ") else "" for i, line in enumerate(visible.split("\n"), 1)})
        prompt = [f"Title: {title}", "Description:", numbered(description), "Changed files:"]
        file = 0
        line = None
        added = set()
        for row in diff.split("\n"):
            if row.startswith("diff --git "):
                file += 1
                # A deleted, renamed or empty file has no "+++ b/" row.
                same = re.fullmatch(r'diff --git ("?)a/(.+)\1 \1b/\2\1', row)
                paths[file] = git_name(same[1] + same[2] + same[1]) if same else ""
                line = None
                prompt.append(f"File {file}:")
            elif line is None and file and (name := re.match(r'(?:\+\+\+ (?="?b/)|rename to )(.+?)\t?$', row)):
                path = git_name(name[1])
                paths[file] = path.removeprefix("b/") if row.startswith("+") else path
            elif match := re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", row):
                line = int(match[1])
            elif line is not None and file and row.startswith((" ", "+")):
                lines[file, line] = row[1:]
                if row.startswith("+"):
                    added.add((file, line))
                prompt.append(f"{line}: {row}")
                line += 1
                continue
            prompt.append(row)
        return cls("\n".join(prompt), paths, lines, frozenset(added))

    @classmethod
    def proposal(cls, request, files):
        paths = {0: "Request"}
        request = request.replace("\r\n", "\n").replace("\r", "\n")
        lines = {(0, i): text for i, text in enumerate(request.split("\n"), 1)}
        prompt = [f"Request:\n{numbered(request)}"]
        for file, (path, content) in enumerate(sorted(files.items()), 1):
            content = content.replace("\r\n", "\n").replace("\r", "\n")
            paths[file] = path
            prompt.append(f"File {file}: {path}\n{numbered(content)}")
            lines.update({(file, i): text for i, text in enumerate(content.split("\n"), 1)})
        return cls("\n\n".join(prompt), paths, lines)

    def references(self, locations):
        require(locations)
        seen = set()
        for ref in locations:
            key = ref["file"], ref["line"]
            require(key not in seen and key in self.lines and self.lines[key].strip())
            seen.add(key)
            yield key, self.lines[key]


def safe_text(text):
    try:
        check_secrets({"Review": text})
    except Problem:
        return False
    return not re.search(r"@|`|://|\.azure[\w.-]*\b|\.windows\.net|\b(?:Traceback|Bearer|"
                         r"stdout|stderr|stack trace|private key)\b|\b(?:[a-z]*Error|authorization):|"
                         r"(?:password|secret|token|api_?key)\s*['\"]?\s*[:=]", text, re.I)


def exact_quote(quote, source):
    if not quote or quote != quote.strip() or len(quote) > 120:
        return False
    exact = (r"(?<!\w)" if re.match(r"\w", quote) else "") + re.escape(quote)
    if re.search(r"\w$", quote):
        exact += r"(?!\w)"
    return re.search(exact, source) is not None


def code_review(response, evidence, *, reviewer=True, repo="", sha=""):
    _, data = completed_call(response, CODE_TOOL, code_schema(reviewer))
    causes = set()

    def render(item):
        details = [v for k, v in item.items() if k not in ("locations", "severity", "kind")]
        require(all(v.strip() and safe_text(v) for v in details))
        for key in ("rule", "situation", "cause", "impact", "correction", "verification"):
            require(not re.fullmatch(r"(?i)(?:n/?a|unknown|none|tbd|fix it|wrong|bad|test it|check it|[?.-]+)",
                                     item[key].strip()))
        require(not any(re.search(r"\b(?:(?:tests?|checks?|pytest|suite) (?:ran|passed|failed|returned)|"
                                  r"(?:I|we) ran|observed result|\d+ (?:passed|failed))\b", v, re.I)
                        for v in details))
        cause = " ".join(item["cause"].casefold().split())
        require(item["expected"].strip() != item["predicted"].strip() and cause not in causes)
        require(len({item[k].strip().casefold() for k in ("cause", "correction", "verification")}) == 3)
        causes.add(cause)
        locations = item["locations"]
        checked = list(evidence.references(locations))
        labels = []
        for ref, ((file, line), source) in zip(locations, checked):
            path, quote = evidence.paths[file], ref["quote"]
            if item["kind"] == "missing":
                require(file <= 0 and not quote)
                labels.append(f"{path} line {line}")
                continue
            require((file > 0 or not reviewer) and exact_quote(quote, source))
            if file <= 0:
                labels.append(f"{path} line {line}")
                continue
            printable = safe_text(quote) and (reviewer or safe_text(source.replace("`", "")))
            visible = (safe_text(path) and re.fullmatch(r"[\w. /-]+", path) and ".." not in path.split("/")
                       and (reviewer or printable))
            label = f"`{path}:{line}`" if visible else f"file {file} line {line}"
            if visible and not reviewer and re.fullmatch(r"[\w.-]+/[\w.-]+", repo) and re.fullmatch("[0-9a-f]{40}", sha):
                label = f"[{label}](https://github.com/{repo}/blob/{sha}/{urlquote(path)}#L{line})"
            if printable and (visible or reviewer):
                label += f" `{quote}`"
            else:
                label += " (expression withheld)"
            labels.append(label)
        # User-facing prose is plain text, not agent-supplied Markdown.
        clean = {k: re.sub(r"([\\<>\[\]*_])", r"\\\1", v) for k, v in item.items() if k != "locations"}
        return (", ".join(labels) + " - {rule}. {situation}: expected {expected}; predicted {predicted}. "
                "Cause: {cause}. Impact: {impact}. Fix: {correction}. Verify: {verification}.".format(**clean))

    return data["decision"], report(data["decision"], data["findings"], render)
