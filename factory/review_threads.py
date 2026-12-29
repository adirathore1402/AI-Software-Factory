"""One review thread per blocker of a tracked task, next to the summary comment.

python factory/review_threads.py    post the review in COMMENT_FILE

The summary comes first, with every blocker in full, so an interrupted run loses nothing.
Hidden marks say what was already posted, so a retry adds only what is missing.
"""

import json
import os
import re
import subprocess
import time
from dataclasses import replace
from pathlib import Path

from checks import Problem
from github_api import BOT_LOGIN, api, post, pull_items
from review_report import END, JOINER, MAX_COMMENT, Blocker, closing, core, footnotes, parse, stamp, write

MARK = "blocker-thread"
COMMENTS = "nodes { author { __typename login } body url fullDatabaseId }"
THREADS = ("reviewThreads(first: 100, after: $endCursor) { nodes { id isResolved resolvedBy { login } "
           f"root: comments(first: 1) {{ {COMMENTS} }} latest: comments(last: 100) {{ {COMMENTS} }} }}")
NEXT_STEP = ("_Fix every place, run the check, reply with the commit and the actual result, then resolve this thread. "
             "If the check fails or you disagree, say why and leave it open. Every commit is checked again._")


def mark(comment):
    """Return the facts in a comment of this bot about a blocker, or None."""
    author = comment["author"] or {}
    if author.get("__typename") != "Bot" or f"{author['login']}[bot]" != BOT_LOGIN:
        return None
    match = re.match(rf"<!-- {MARK} (\{{.*\}}) -->\r?$", comment["body"], re.M)
    return json.loads(match[1]) if match else None


def last_mark(thread):
    """Return the last mark in one of the bot's own threads and whether anyone wrote there since."""
    root = thread.get("root", {}).get("nodes")
    if not root or not (first := mark(root[0])):
        return None, False
    latest = thread["latest"]["nodes"]
    for index, comment in enumerate(reversed(latest)):
        if found := mark(comment):
            return found, index > 0
    return first, True


def first_id(thread):
    return int(thread["root"]["nodes"][0]["fullDatabaseId"])


def address(thread):
    return thread["root"]["nodes"][0]["url"]


def by_number(threads):
    """Return the newest thread of each blocker."""
    own = sorted((thread for thread in threads if last_mark(thread)[0]), key=first_id)
    return {last_mark(thread)[0]["number"]: thread for thread in own}


def known_blockers(report, threads):
    """Return every earlier blocker by number, open or closed, with its latest details."""
    known = {blocker.number: blocker for blocker in report.blockers} if report else {}
    threads = by_number(threads)
    for number, thread in threads.items():
        before = known.get(number)
        # An entry without a link has the full details, and those may be newer.
        if before and not before.link:
            continue
        full = [comment["body"] for comment in (*thread["root"]["nodes"], *thread["latest"]["nodes"])
                if (facts := mark(comment)) and facts["state"] == "open"]
        text = full[-1].replace("\r\n", "\n").partition("-->\n")[2].partition(f"\n{END}")[0]
        facts = last_mark(thread)[0]
        known[number] = Blocker(number, text, state=before.state if before else facts["state"], sha=facts["sha"],
                                reason=facts["reason"], link=address(thread))
    return {number: blocker if number in threads else replace(blocker, link="")
            for number, blocker in sorted(known.items())}


def told(known):
    """Return the earlier blockers as the next review reads them."""
    return "\n\n".join(
        blocker.text + ("" if blocker.state == "open" else
                        f"\n- **Marked {blocker.state} at {blocker.sha[:7]}:** {blocker.reason}")
        for blocker in known.values()).replace(JOINER, "")


def combine(text, known, sha):
    """Add what only the earlier reviews know to the text of a new one."""
    report, blockers = parse(text), []
    for blocker in report.blockers:
        if blocker.state != "open":
            before = known[blocker.number]
            if before.state == "open":
                blocker = replace(blocker, text=before.text, sha=sha)
            elif before.link:
                continue  # Its thread already says so.
            else:
                blocker = before
        blockers.append(blocker)
    result = write(replace(report, blockers=tuple(blockers), sha=sha))
    if len(result) > MAX_COMMENT:
        blockers = [blocker if blocker.state == "open" else replace(blocker, text=blocker.text.partition("\n")[0])
                    for blocker in blockers]
        result = write(replace(report, blockers=tuple(blockers), sha=sha))
    return result


def thread_mark(blocker, sha, **more):
    return stamp(MARK, **{**dict(number=blocker.number, state=blocker.state, sha=sha, reason=blocker.reason,
                                 resolved=False, held=False), **more})


def details(blocker, sha, resolved=None):
    """The full blocker for its thread. `resolved` is the earlier thread, if a new one replaces it."""
    return "\n\n".join(filter(None, [
        f"{thread_mark(blocker, sha)}\n{blocker.text}\n{END}",
        resolved and f"[The earlier thread]({address(resolved)}) was resolved, but this is still a problem.",
        footnotes(blocker.text), NEXT_STEP]))


def reply(number, thread, body):
    post(f"pulls/{number}/comments/{first_id(thread)}/replies", {"body": body})


def check_head(number, sha):
    if api(f"pulls/{number}")["head"]["sha"] != sha:
        raise SystemExit("::error::A newer commit arrived. It needs its own review")


def confirm(done):
    """GitHub can need a moment to show what it accepted."""
    for wait in (2, 5, 10, None):
        if done():
            return
        if wait is None:
            raise SystemExit("::error::The review report could not be confirmed")
        time.sleep(wait)


def save(number, sha, body):
    check_head(number, sha)
    subprocess.run(["gh", "pr", "comment", str(number), "--edit-last", "--create-if-none", "--body-file", "-"],
                   check=True, encoding="utf-8", input=body)

    def saved():
        shown = subprocess.run(["gh", "pr", "view", str(number), "--json", "comments"],
                               check=True, capture_output=True, encoding="utf-8")
        own = [comment["body"] for comment in json.loads(shown.stdout)["comments"] if comment["viewerDidAuthor"]]
        return bool(own) and own[-1].replace("\r\n", "\n").strip() == body.strip()

    confirm(saved)


def publish(number, sha, body):
    report = parse(body)
    save(number, sha, body)
    # A review that stopped shows an older report, which has nothing new to post.
    if report.published or report.sha != sha:
        return

    def posted(blocker):
        facts = last_mark(threads[blocker.number])[0] if blocker.number in threads else {}
        return facts.get("state") == blocker.state and (blocker.state != "open" or facts["sha"] == sha)

    threads = by_number(pull_items(number, THREADS))
    replies, fresh = [], []
    for blocker in report.blockers:
        thread = threads.get(blocker.number)
        if posted(blocker):
            continue
        if thread and blocker.state != "open":
            facts = thread_mark(blocker, blocker.sha, resolved=thread["isResolved"])
            replies.append((blocker, thread, f"{facts}\n{closing(blocker)}"))
        elif thread and not thread["isResolved"]:
            replies.append((blocker, thread, details(blocker, sha)))
        elif blocker.state == "open" and blocker.place and (thread or blocker.new):
            path, line = blocker.place
            fresh.append((blocker, dict(path=path, line=line, side="RIGHT", body=details(blocker, sha, thread))))
    for _, thread, text in replies:
        check_head(number, sha)
        reply(number, thread, text)
    expected = [blocker for blocker, *_ in replies]
    if fresh:
        check_head(number, sha)
        try:
            post(f"pulls/{number}/reviews", dict(
                commit_id=sha, event="COMMENT", comments=[comment for _, comment in fresh],
                body=f"{len(fresh)} new thread{'' if len(fresh) == 1 else 's'} for blockers in {sha[:7]}. "
                     "The summary comment lists every blocker."))
            expected += [blocker for blocker, _ in fresh]
        except subprocess.CalledProcessError as error:
            # After any other failure GitHub may still have posted them, so only a retry can tell.
            if "HTTP 422" not in (error.stderr or ""):
                raise
            print("::notice::GitHub refused the new threads. The summary shows these blockers in full")

    def all_posted():
        nonlocal threads
        threads = by_number(pull_items(number, THREADS))
        return all(map(posted, expected))

    confirm(all_posted)
    blockers = []
    for blocker in report.blockers:
        thread = threads.get(blocker.number)
        if thread and blocker.state != "open":
            continue
        if thread and posted(blocker):
            blocker = replace(blocker, link=address(thread),
                              text=f"{blocker.text.partition('\n')[0]}\n- **Details:** {address(thread)}")
        elif thread:
            blocker = replace(blocker, text=f"{blocker.text}\n- **Earlier thread:** {address(thread)}")
        blockers.append(blocker)
    final = write(replace(report, blockers=tuple(blockers), published=True))
    save(number, sha, body.replace(core(body), final))


def answered_late(thread):
    """True if someone wrote after a blocker was closed and no person has resolved the thread since."""
    facts, replied = last_mark(thread)
    if not facts or not thread["isResolved"] or not replied:
        return False
    # The bot resolves only closed blockers. If that mark is not among the latest comments, many replies followed it.
    # GitHub writes the login of a bot with or without the suffix, depending on the field.
    resolver = (thread["resolvedBy"] or {}).get("login", BOT_LOGIN)
    return facts["resolved"] or resolver.removesuffix("[bot]") == BOT_LOGIN.removesuffix("[bot]")


def can_resolve(thread):
    facts, replied = last_mark(thread)
    return bool(facts) and facts["state"] != "open" and not (thread["isResolved"] or replied or facts["held"])


def blocking(thread):
    return not thread["isResolved"] or answered_late(thread)


def set_resolved(thread, resolved):
    name = "resolveReviewThread" if resolved else "unresolveReviewThread"
    query = "mutation($id: ID!) { %s(input: {threadId: $id}) { thread { isResolved } } }" % name
    done = subprocess.run(["gh", "api", "graphql", "-f", f"query={query}", "-f", f"id={thread['id']}"],
                          check=True, capture_output=True, encoding="utf-8")
    if json.loads(done.stdout)["data"][name]["thread"]["isResolved"] is not resolved:
        raise Problem("GitHub did not update a review thread")


def settle(number, threads):
    """Resolve the bot's threads of closed blockers and reopen those with a late reply. Return whether any changed."""
    changed = False
    for thread in threads:
        if answered_late(thread):
            set_resolved(thread, False)
            # Without this mark, a person's next resolution would look like the one before the reply.
            facts = {**last_mark(thread)[0], "resolved": False, "held": True}
            reply(number, thread, f"{stamp(MARK, **facts)}\nReopened, because someone replied after this blocker "
                                  "was closed. A person must resolve it.")
            changed = True
        elif can_resolve(thread):
            set_resolved(thread, True)
            changed = True
    return changed


if __name__ == "__main__":
    publish(int(os.environ["PR_NUMBER"]), os.environ["SHA"],
            Path(os.environ["COMMENT_FILE"]).read_text(encoding="utf-8"))
