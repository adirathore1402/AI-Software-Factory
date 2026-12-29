"""Read the factory's append-only product specifications as data, never as code."""

import re
from dataclasses import dataclass

from checks import SECRETS, Problem
from review_findings import (NUMBER, SEVERITIES, TEXT, choice, completed_call, exact_quote, fields, many,
                             numbered, report, reviewed, safe_text)

SUBMIT = "submit_spec_review"
RESULTS = ("APPROVE", "SAFETY", "CONTRADICTION", "AMBIGUOUS", "COVERAGE", "FEASIBILITY")
QUESTIONS = {
    "version timing": "If the version changes from A to B during the run, should the result show A or B?",
    "timing": "When the state changes during the operation, which moment determines the result?",
    "value": "For the same input, which exact value should be returned or displayed?",
    "scope": "For the disputed case, should the rule apply or not?",
    "condition": "Under which condition should the action run, and when must it be skipped?",
    "permission": "Who may perform the action and whose attempt must be refused?",
    "privacy": "Which information must be withheld and what can be shown instead?",
    "responsibility": "Which participant is responsible for the action, and when?",
    "outcome": "For the cited situation, which observable result should count as success?",
}
# One situation in which both statements of a conflict apply. The reviewer's own words are never published.
SITUATIONS = {
    "version timing": "the version changes during one run",
    "timing": "the state changes during one operation",
    "value": "both receive the same input",
    "scope": "one case falls under both",
    "condition": "one attempt meets the conditions of both",
    "permission": "the same person attempts the same action",
    "privacy": "both concern the same information",
    "responsibility": "both concern the same action",
    "outcome": "both apply to the same event",
}
GUIDANCE = {
    "SAFETY": ("The request would remove a safeguard.",
               "Remove the unsafe requirement and verify that a prohibited attempt still fails."),
    "CONTRADICTION": ("The cited requirements demand incompatible answers when {situation}. Which should stay?",
                      "Align the cited statements and verify that one answer satisfies both sides."),
    "AMBIGUOUS": ("The requested outcome is unclear.",
                  "State the intended outcome and check that the request makes sense on its own."),
    "COVERAGE": ("There is no pass condition for the cited requirement. What observable result would show success?",
                 "Add an observable criterion and check that it rules out a wrong result."),
    "FEASIBILITY": ("The stated constraint prevents the requested outcome.",
                    "Revise the constraint or goal and show one case satisfying both."),
}
REVIEW = fields(result=choice(RESULTS), findings=many(fields(
    reason=choice(RESULTS[1:]), subject=choice(QUESTIONS), severity=choice(SEVERITIES), situation=TEXT,
    locations=many(fields(line=NUMBER, quote=TEXT)))))

FACTORY_REPO = "adirathore1402/AI-Software-Factory"
PATH = re.compile(r"specs/(SPEC-[0-9]{3})-r([1-9][0-9]{0,3})\.md")
HEADINGS = ("Product ask", "Tests", "Acceptance criteria")
REQUIRED_HEADINGS = ("Product ask", "Acceptance criteria")
OLD_HEADINGS = ("Product ask", "Scope", "Non-goals", "Acceptance criteria", "Verification", "Tasks")


@dataclass(frozen=True)
class Spec:
    key: str
    ask: str
    criteria: dict[str, str]
    tasks: dict[str, list[str]]
    tests: tuple[str, ...] = ()
    legacy: bool = False


def bullets(section):
    lines = [line for line in section.splitlines() if line.strip()]
    if not lines or any(not line.startswith("- ") or not line[2:].strip() for line in lines):
        raise Problem("Write each test and acceptance criterion as a nonempty '- ' bullet.")
    return tuple(line[2:].strip() for line in lines)


def located(text):
    """Yield each line with its number and section."""
    section = "Title"
    for number, line in enumerate(text.split("\n"), 1):
        if line.startswith("## "):
            section = line[3:].strip()
            section = section if section in (*HEADINGS, *OLD_HEADINGS) else "Unknown section"
        yield number, section, line


def secret_kind(text):
    return next((kind for kind, pattern in SECRETS.items() if re.search(pattern, text)), "")


def refuse_secrets(text):
    found = [f"{section} line {number} seems to contain {kind}" for number, section, line in located(text)
             if (kind := secret_kind(line))]
    if not found and (kind := secret_kind(text)):
        found = [f"The spec seems to contain {kind}"]
    if found:
        raise Problem("; ".join(found) + ". Remove it, then check that it is absent from the branch history.")


def parse(path, text):
    match = PATH.fullmatch(path)
    if not match or len(text) > 30000:
        raise Problem("Use specs/SPEC-001-r1.md naming and at most 30000 characters.")
    key = path[6:-3]
    refuse_secrets(text.replace("\r\n", "\n"))
    parts = re.split(r"^## (.+)$", text.replace("\r\n", "\n"), flags=re.MULTILINE)
    headings = tuple(parts[1::2])
    if parts[0].strip() != f"# {key}" or headings not in (REQUIRED_HEADINGS, HEADINGS, OLD_HEADINGS):
        raise Problem("Use the file stem as title, then Product ask, optional Tests and Acceptance criteria.")
    sections = parts[2::2]
    ask = sections[0].strip()
    if not all(section.strip() for section in sections) or len(ask.splitlines()) != 1 or len(ask) > 400:
        raise Problem("Fill every section and give a single-line product ask of at most 400 characters.")
    if headings != OLD_HEADINGS:
        if [line for line in parts[0].splitlines() if line.strip()] != [f"# {key}"]:
            raise Problem("Use the file stem as title without indentation.")
        tests = bullets(sections[1]) if headings == HEADINGS else ()
        outcomes = bullets(sections[-1])
        if len(outcomes) > 99:
            raise Problem("Use at most 99 acceptance criteria.")
        rules = {f"AC-{i:02d}": text for i, text in enumerate(outcomes, 1)}
        return Spec(key, ask, rules, {"T01": list(rules)}, tests)

    # Previously merged specs retain their original task assignments.
    _, scope, _, criteria, _, tasks = (section.strip() for section in sections)
    number, revision = match.groups()
    if revision != "1" and scope.splitlines()[0] != f"Supersedes: {number}-r{int(revision) - 1}":
        raise Problem("Start Scope with Supersedes: followed by the preceding spec key.")

    rules = {}
    for line in criteria.splitlines():
        rule = re.fullmatch(r"- (AC-[0-9]{2}): (.+)", line)
        if not rule or not rule[2].strip() or rule[1] in rules:
            raise Problem("Use one unique '- AC-01: observable result' per line.")
        rules[rule[1]] = rule[2]

    mapping = {}
    for line in tasks.splitlines():
        task = re.fullmatch(r"- (T[0-9]{2}): (AC-[0-9]{2}(?:, AC-[0-9]{2})*)", line)
        if not task or task[1] in mapping:
            raise Problem("Use one unique '- T01: AC-01, AC-02' per task.")
        assigned = task[2].split(", ")
        if len(assigned) != len(set(assigned)):
            raise Problem("A task cannot repeat a criterion.")
        mapping[task[1]] = assigned
    if len(mapping) > 10 or set().union(*mapping.values()) != rules.keys():
        raise Problem("Map every criterion and no unknown ones to at most ten tasks.")
    return Spec(key, ask, rules, mapping, legacy=True)


def submission(path, text):
    spec = parse(path, text)
    if spec.legacy:
        raise Problem("For new submissions use Product ask, optional Tests and Acceptance criteria.")
    return spec


def candidate(read, base, head):
    files = read("git", "diff", "--name-only", "-z", "--no-renames", f"{base}...{head}").split("\0")
    paths = [path for path in files if path]
    if not any(path.startswith("specs/") for path in paths):
        return None
    if len(paths) != 1 or not (match := PATH.fullmatch(paths[0])):
        raise Problem("Add one spec in its own PR, without implementation changes.")
    path = paths[0]
    existing = read("git", "ls-tree", "-r", "--name-only", base, "specs/").splitlines()
    revisions = [int(m[2]) for name in existing if (m := PATH.fullmatch(name)) and m[1] == match[1]]
    if int(match[2]) != max(revisions, default=0) + 1:
        raise Problem("Add the next revision. Do not replace a merged spec.")
    if not read("git", "ls-tree", head, "--", path).startswith("100644 blob "):
        raise Problem("The spec must be a regular Markdown file.")
    text = read("git", "show", f"{head}:{path}")
    submission(path, text)
    return text


def literal(text):
    """Code formatting that shows the text as written, even if it contains backticks."""
    fence = "`" * (max(map(len, re.findall("`+", text)), default=0) + 1)
    pad = " " if text.startswith("`") or text.endswith("`") else ""
    return f"{fence}{pad}{text}{pad}{fence}"


def withheld(source, quotes, private):
    """Why no part of a statement can be shown, or an empty string.

    `private` holds the statements that a reviewer marked as sensitive."""
    if kind := secret_kind(source):
        return f"contains {kind}"
    if source in private:
        return "contains personal or private information"
    # Code formatting makes backticks and mentions harmless.
    plain = re.sub(r"`|(?<![\w.])@(?=\w)", "", source)
    # Assume that any name or number in a private statement is itself private.
    names = {word.casefold() for text in private for word in re.findall(r"\b(?:[A-Z]\w*|\w*\d\w*)\b", text)}
    if not safe_text(plain) or any(names & set(re.findall(r"\w+", quote.casefold()))
                                   or any(quote.casefold() in text.casefold() for text in private)
                                   for quote in quotes):
        return "may contain private information"
    return ""


def decision(response, text):
    """Verify the evidence. Only fixed wording, confirmed references and safe exact excerpts can reach the PR."""
    _, data = completed_call(response, SUBMIT, REVIEW)
    return checked(data, text)


def checked(data, text):
    result, findings = data["result"], data["findings"]
    consistent = result == min((item["reason"] for item in findings), key=RESULTS.index, default="APPROVE")
    statements = {number: (section, line) for number, section, line in located(text)
                  if section in HEADINGS and line.strip() and not line.startswith("## ")}
    private = {statements[place["line"]][1] for item in findings for place in item["locations"]
               if item["reason"] == "SAFETY" and item["subject"] == "privacy" and place["line"] in statements}
    seen = set()

    def render(item, need):
        reason, subject = item["reason"], item["subject"]
        refs, quotes, places = {}, set(), set()
        for location in item["locations"]:
            line, quote = location["line"], location["quote"]
            if not need(line in statements and (line, quote) not in places, "location"):
                continue
            places.add((line, quote))
            section, source = statements[line]
            if not quote:
                need(reason == "SAFETY" and subject == "privacy", "quote")
            else:
                need(exact_quote(quote, source) and re.search(r"\w", quote), "quote")
            refs.setdefault(line, []).append(quote)
            quotes.add(" ".join(quote.split()))
        key = reason, subject, tuple(sorted(refs))
        need(refs, "location")
        need(key not in seen, "duplicate")
        seen.add(key)
        if reason == "CONTRADICTION":
            situation = item["situation"].strip()
            need(len(quotes) >= 2 and len({statements[n][1].strip() for n in refs}) >= 2, "conflict")
            need(situation and situation.casefold() not in ("same case", "same input", "unknown", "n/a"), "conflict")
        else:
            need(not item["situation"], "situation")
        explanation, fix = GUIDANCE[reason]
        if "" in quotes:
            explanation = "The specification contains information that must stay private."
            fix = "Remove it, then check that it is absent from the branch history."
        labels = []
        for line, excerpts in refs.items():
            section, source = statements[line]
            why = withheld(source, excerpts, private)
            shown = f"(excerpt withheld: {why})" if why else " and ".join(map(literal, excerpts))
            labels.append(f"{section} line {line} {shown}")
        return (f"{reason} ({subject}) | {', '.join(labels)}. "
                f"{explanation.format(situation=SITUATIONS[subject])} {QUESTIONS[subject]} Fix: {fix}")

    return result, report("APPROVE" if not findings else "CHANGES", findings, render, "result", consistent)


def reviewed_spec(ask, agent, message, text):
    """Check one spec review form, with one correction of refused findings."""
    return reviewed(ask, agent, message, SUBMIT, REVIEW, lambda data: checked(data, text), "result")


def validate(ask, text, previous=""):
    prompt = numbered(text)
    if previous:
        prompt += "\nEarlier review (untrusted; recheck only against current numbered statements):\n" + previous
    return reviewed_spec(ask, "Spec-Validator", prompt, text)
