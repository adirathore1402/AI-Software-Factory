"""The summary comment of a tracked review, which is also the record that the next review reads.

Hidden marks hold what the host needs to know. Nothing here has a GitHub client.
"""

import json
import re
from dataclasses import asdict, dataclass

MAX_COMMENT = 60_000
# GitHub shows this as nothing, but no longer links what is on either side of it.
JOINER = "&#8203;"


@dataclass(frozen=True)
class Blocker:
    number: int
    text: str
    state: str = "open"  # Or "fixed" or "withdrawn".
    new: bool = False
    place: tuple = ()  # The line for a new thread, as (path, line).
    sha: str = ""  # The commit at which it was closed.
    reason: str = ""
    link: str = ""  # The thread that holds the details, if the summary does not.


@dataclass(frozen=True)
class Report:
    decision: str
    blockers: tuple
    questions: str = ""
    sha: str = ""
    published: bool = False


def stamp(kind, **facts):
    """A hidden line. Submitted text never starts a line and is escaped here, so it cannot forge one."""
    facts = json.dumps(facts).replace("<", "\\u003c").replace(">", "\\u003e")
    return f"<!-- {kind} {facts} -->"


END = stamp("end")


def closing(blocker):
    said = f"fixed in {blocker.sha[:7]}" if blocker.state == "fixed" else "withdrawn, because it was wrong"
    return f"**Blocker {blocker.number} is {said}.** {blocker.reason}".strip()


def footnotes(text):
    notes = []
    if re.search(r"^- \*\*(?:Now|Would still pass):\*\*", text, re.M):
        notes.append("_Results under Now and Would still pass come from reading the code, not from a test run._")
    if re.search(r"\bfile \d+ (?:line \d+ |\(name)|\*\* .*\bfile \d+(?:,|$)", text, re.M):
        notes.append("_File numbers follow the order of the changed files, starting at 1._")
    return "\n\n".join(notes)


def write(report):
    def entry(blocker, text):
        facts = asdict(blocker)
        del facts["text"]
        return f"{stamp('blocker', **facts)}\n{text}"

    active = [blocker for blocker in report.blockers if blocker.state == "open"]
    closed = [blocker for blocker in report.blockers if blocker.state != "open"]
    parts = [stamp("tracked-review", decision=report.decision, sha=report.sha, published=report.published)
             + f"\n{report.decision}: {len(active)} blocker{'' if len(active) == 1 else 's'}"]
    parts += [entry(blocker, blocker.text) for blocker in active]
    if report.questions:
        parts.append(f"{stamp('questions')}\n{report.questions}")
    if notes := footnotes("\n".join([*(blocker.text for blocker in active), report.questions])):
        parts.append(f"{stamp('footnotes')}\n{notes}")
    if closed:
        parts.append(f"{stamp('history')}\n**History**")
    parts += [entry(blocker, f"{closing(blocker)}\n\n<details><summary>Blocker {blocker.number}</summary>\n\n"
                             f"{blocker.text}\n\n</details>") for blocker in closed]
    return "\n\n".join([*parts, END])


def core(body):
    """Return the part of a comment that write() made, or an empty string."""
    match = re.search(rf"^<!-- tracked-review \{{.*?^{re.escape(END)}$", body.replace("\r\n", "\n"), re.M | re.S)
    return match[0] if match else ""


def parse(body):
    if not (text := core(body)):
        return None
    head, blockers, questions = {}, [], ""
    for kind, facts, part in re.findall(
            r"^<!-- ([a-z-]+) (\{[^\n]*\}) -->$\n?(.*?)(?=^<!-- [a-z-]+ \{|\Z)", text, re.M | re.S):
        facts, part = json.loads(facts), part.strip()
        if kind == "tracked-review":
            head = facts
        elif kind == "questions":
            questions = part
        elif kind == "blocker":
            if facts["state"] != "open":
                part = part.partition("</summary>\n\n")[2].removesuffix("</details>").strip()
            blockers.append(Blocker(text=part, **{**facts, "place": tuple(facts["place"])}))
    return Report(blockers=tuple(blockers), questions=questions, **head)
