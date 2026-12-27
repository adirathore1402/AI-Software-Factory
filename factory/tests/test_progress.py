import subprocess
import sys

import pytest
import yaml

import progress
from project import FACTORY

PROJECT = "https://github.com/owner/project"


class Issue:
    """Keeps an Issue's comments instead of calling GitHub."""

    def __init__(self):
        self.refuse = False
        self.others = {
            1: ("owner", "<!-- factory-progress 99 -->\nCopied by a person"),
            2: (progress.BOT_LOGIN, "Another bot comment"),
        }
        self.comments = dict(self.others)

    def shown(self):
        """The text of the only added comment. Every other comment must be as it was."""
        assert self.others.items() <= self.comments.items()
        [(login, body)] = [comment for number, comment in self.comments.items() if number not in self.others]
        assert login == progress.BOT_LOGIN
        return body

    def api(self, path, *options):
        if self.refuse:
            raise subprocess.CalledProcessError(1, "gh")
        flag, method, field, body = options
        assert (flag, field) == ("--method", "--raw-field")
        if method == "POST":
            assert path == "issues/7/comments"
            number = max(self.comments) + 1
        else:
            assert method == "PATCH"
            number = int(path.removeprefix("issues/comments/"))
            assert number in self.comments
        self.comments[number] = (progress.BOT_LOGIN, body.removeprefix("body="))

    def api_list(self, path):
        assert path == "issues/7/comments?per_page=100"
        return [{"id": number, "user": {"login": login}, "body": body}
                for number, (login, body) in self.comments.items()]


@pytest.fixture
def issue(monkeypatch):
    issue = Issue()
    monkeypatch.setattr(progress, "api", issue.api)
    monkeypatch.setattr(progress, "api_list", issue.api_list)
    for name, value in {"ISSUE_NUMBER": "7", "GH_REPO": "owner/project",
                        "GITHUB_SERVER_URL": "https://github.com"}.items():
        monkeypatch.setenv(name, value)
    return issue


def show(monkeypatch, state, run, pr="12", record=""):
    # GitHub leaves an output empty when nothing was recorded.
    monkeypatch.setenv("PROGRESS", record)
    monkeypatch.setenv("GITHUB_RUN_NUMBER", str(run))
    # IDs are not in order, unlike run numbers.
    monkeypatch.setenv("GITHUB_RUN_ID", str(1000 - run))
    # As in the workflow, only an opened PR has a number.
    monkeypatch.delenv("PR_NUMBER", raising=False)
    if state in ("opened", "stopped"):
        monkeypatch.setenv("PR_NUMBER", pr if state == "opened" else "")
    monkeypatch.setattr(sys, "argv", ["progress.py", state])
    progress.main()


def text(run, now, step, review=None):
    marks = f"<!-- factory-progress {run} -->\n" + (f"<!-- factory-review {review} -->\n" if review else "")
    return f"{marks}### Factory progress\n\n{now}\n\n**Next:** {step}"


WORKING = text(55, f"⏳ **Working** in [this run]({PROJECT}/actions/runs/945)", "Nothing for you to do.")
STOPPED = f"⛔ **Stopped** in [this run]({PROJECT}/actions/runs/945)\n\n"
OPENED = f"✅ **PR opened**: [open PR #12]({PROJECT}/pull/12)\n\n"
FOLLOW = "Follow the PR from here."
CLARIFY = "Clarify the Issue, then add the `ready` label again."
AGAIN = "Add the `ready` label again."
CHECK = "Check the end of the run log."
PLAN, TESTED = "- ✅ Plan made", "- ✅ Tests passed"
APPROVED = "- ✅ Approved by the Reviewer agent"
MISSING = "The results are not available."


@pytest.mark.parametrize("end, expected", [
    ("stopped", text(55, f"{STOPPED}The reason is not known.\n\n{MISSING}", CHECK)),
    ("opened", text(55, f"{OPENED}{MISSING}", FOLLOW)),
])
def test_one_comment_follows_the_issue(issue, monkeypatch, end, expected):
    show(monkeypatch, "waiting", 54)
    assert issue.shown() == text(0, "⏸️ **Waiting to start**", "Add the `ready` label to start the work.")
    show(monkeypatch, "working", 55)
    assert issue.shown() == WORKING
    show(monkeypatch, end, 55)
    assert issue.shown() == expected


@pytest.mark.parametrize("names, lines", [
    ("plan failed tested approved", [PLAN, "- 🔁 Try 1 failed: its tests failed", TESTED, APPROVED]),
    ("plan format tested changes tested approved",
     [PLAN, "- 🔁 Try 1 failed: it broke the file rules",
      "- 🔁 Try 2 failed: the Reviewer agent asked for changes", TESTED, APPROVED]),
])
def test_an_opened_pr_lists_what_the_agents_finished(issue, monkeypatch, names, lines):
    show(monkeypatch, "opened", 55, record=names)
    assert issue.shown() == text(55, OPENED + "\n".join(lines), FOLLOW)


@pytest.mark.parametrize("names, reason, lines, step", [
    ("stop-blocked", "The safety check refused the request or its code.", [], CLARIFY),
    ("stop-no-plan", "The Planner agent gave no usable plan.", [], CLARIFY),
    ("plan stop-no-change", "The Developer agent changed no code.", [PLAN], CLARIFY),
    ("plan failed failed format tested changes stop-retries",
     "All 4 tries were used. On the last one, the Reviewer agent asked for changes.",
     [PLAN, "- 🔁 Try 1 failed: its tests failed", "- 🔁 Try 2 failed: its tests failed",
      "- 🔁 Try 3 failed: it broke the file rules", "- 🔁 Try 4 failed: the Reviewer agent asked for changes"],
     CLARIFY),
    ("plan tested stop-refused", "The Reviewer agent refused the change.", [PLAN, TESTED], CLARIFY),
    ("plan stop-unclear", "An agent gave no clear decision.", [PLAN], AGAIN),
    ("stop-azure", "The Azure service had a problem.", [], AGAIN),
    ("plan tested approved", "The code was approved, but its PR could not be opened.",
     [PLAN, TESTED, APPROVED], CHECK),
    ("plan", "The reason is not known.", [PLAN], CHECK),
])
def test_a_stop_shows_its_reason_and_next_step(issue, monkeypatch, names, reason, lines, step):
    show(monkeypatch, "stopped", 55, record=names)
    assert issue.shown() == text(55, "\n\n".join([STOPPED.strip(), reason, *filter(None, ["\n".join(lines)])]), step)


@pytest.mark.parametrize("record", [
    "plan <b>private</b>", "plan  tested", "plan\n", "tested", "plan approved", "plan changes",
    "stop-azure plan", "plan stop-retries", "plan stop-refused", "plan stop-not-opened",
    "plan tested stop-no-change", "plan failed failed failed failed tested",
])
def test_nothing_from_an_impossible_record_is_shown(issue, monkeypatch, record):
    show(monkeypatch, "stopped", 55, record=record)
    assert issue.shown() == text(55, f"{STOPPED}The reason is not known.\n\n{MISSING}", CHECK)


@pytest.mark.parametrize("record", ["plan", "plan tested stop-refused", "unexpected"])
def test_a_pr_is_shown_without_a_record_that_does_not_fit(issue, monkeypatch, record):
    show(monkeypatch, "opened", 55, record=record)
    assert issue.shown() == text(55, f"{OPENED}{MISSING}", FOLLOW)


@pytest.mark.parametrize("late", ["waiting", "opened", "stopped"])
def test_an_older_run_never_replaces_a_newer_one(issue, monkeypatch, late):
    show(monkeypatch, "working", 55)
    show(monkeypatch, late, 9)
    assert issue.shown() == WORKING


@pytest.mark.parametrize("states", [["waiting", "working"], ["working", "waiting"]])
def test_waiting_never_blocks_or_hides_started_work(issue, monkeypatch, states):
    # The waiting run can get the higher number when both events arrive together.
    for state in states:
        show(monkeypatch, state, {"waiting": 56, "working": 55}[state])
    assert issue.shown() == WORKING
    show(monkeypatch, "opened", 55)
    assert "PR opened" in issue.shown()


def test_a_new_run_replaces_a_stopped_one(issue, monkeypatch):
    show(monkeypatch, "stopped", 54)
    show(monkeypatch, "working", 55)
    assert issue.shown() == WORKING


def test_the_next_update_repairs_a_refused_one(issue, monkeypatch):
    show(monkeypatch, "waiting", 53)
    issue.refuse = True
    with pytest.raises(subprocess.CalledProcessError):
        show(monkeypatch, "stopped", 54)
    assert "Waiting to start" in issue.shown()
    issue.refuse = False
    show(monkeypatch, "working", 55)
    assert issue.shown() == WORKING


@pytest.mark.parametrize("states", [[], ["ready"], ["working", "extra"]])
def test_only_one_known_state_is_accepted(issue, monkeypatch, states):
    monkeypatch.setattr(sys, "argv", ["progress.py", *states])
    with pytest.raises(SystemExit):
        progress.main()
    assert issue.comments == issue.others


@pytest.mark.parametrize("number", ["", "0", "12/files", "x"])
def test_only_a_pr_number_becomes_a_link(issue, monkeypatch, number):
    with pytest.raises(SystemExit):
        show(monkeypatch, "opened", 55, number)
    assert issue.comments == issue.others


LINK = f"[open PR #12]({PROJECT}/pull/12)"
PUSH = "Push a correction to the PR."
AGAIN_FROM = ("Then add `ready` again on this Issue or restart the "
              f"[approval workflow]({PROJECT}/actions/workflows/approve.yml) with PR number 12.")
BY_APPROVER, MERGED = "- ✅ Approved by the Approver agent", "- ✅ Merged"
RESULTS = [PLAN, TESTED, APPROVED]
OTHER = "The merge had another problem."


def bot(state, login=progress.BOT_LOGIN):
    return {"context": "Approval bot", "state": state, "creator": {"login": login}}


def follow(monkeypatch, issue, state, statuses, *, verdict="success", merged=False, reviews=(), resolved=True,
           newer=None, tests="success", started=1000, **env):
    """Show how the review of a commit or its merge attempt ended.

    newer has the statuses of the PR's current commit, if it is another one by now.
    """
    reviewed, head = "a" * 40, "a" * 40 if newer is None else "b" * 40
    repo = {"id": 1, "default_branch": "main"}
    answers = {
        "pulls/12": {"number": 12, "state": "closed" if merged else "open", "draft": False, "merged": merged,
                     "base": {"ref": "main", "repo": repo}, "head": {"sha": head, "repo": repo}},
        f"commits/{reviewed}/check-runs?per_page=100": [
            {"id": 1, "name": "test", "app": {"slug": "github-actions"}, "conclusion": tests,
             "status": "completed" if tests else "in_progress"}],
        f"commits/{head}/statuses?per_page=100": newer,
        f"commits/{reviewed}/statuses?per_page=100": statuses,
    }
    monkeypatch.setattr(progress, "api", lambda path, *options: answers.get(path) or issue.api(path, *options))
    monkeypatch.setattr(progress, "api_list", lambda path, key=None: (
        answers[path] if path in answers else issue.api_list(path)))
    monkeypatch.setattr(progress, "comments", lambda number: (
        [{"state": "CHANGES_REQUESTED", "author": {"__typename": kind}} for kind in reviews],
        [{"isResolved": resolved}]))
    values = {"PR_NUMBER": "12", "SHA": reviewed, "STARTED": str(started), "REVIEW": verdict,
              "REPAIR": "", "BLOCKED": "", **env}
    # A variable that the workflow does not pass to this job is missing.
    passed = yaml.safe_load((FACTORY.parent / ".github/workflows/approve.yml").read_text(encoding="utf-8"))
    passed = {**passed["env"], **passed["jobs"][state]["steps"][-1]["env"]}
    for name, value in values.items():
        monkeypatch.setenv(name, value) if name in passed else monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(sys, "argv", ["progress.py", state])
    progress.main()


def after_opening(now, reason, lines, step, review=1000):
    return text(55, "\n\n".join(filter(None, [f"{now}: {LINK}", reason, "\n".join(lines)])), step, review)


def approved(lines):
    return text(55, f"✅ **Approved**: {LINK}. The merge attempt has started.\n\n" + "\n".join([*lines, BY_APPROVER]),
                "Nothing for you to do while it runs.", 1000)


def test_the_comment_follows_an_approved_pr_until_it_is_merged(issue, monkeypatch):
    show(monkeypatch, "opened", 55, record="plan tested approved")
    follow(monkeypatch, issue, "reviewed", [bot("success"), bot("pending")])
    assert issue.shown() == approved(RESULTS)
    # An update about a review that started earlier can come after the merge.
    for state, verdict, started in [("merged", "success", 1000), ("reviewed", "success", 900), ("reviewed", "", 1000)]:
        follow(monkeypatch, issue, state, [bot("success")], verdict=verdict, merged=True, started=started)
        assert issue.shown() == after_opening(
            "🎉 **Merged**", "", [*RESULTS, BY_APPROVER, MERGED], "Nothing is left to do.")
    # Even if that review rejected an earlier commit.
    follow(monkeypatch, issue, "reviewed", [bot("failure")], verdict="failure", merged=True,
           newer=[bot("success")])
    assert issue.shown() == after_opening(
        "🎉 **Merged**", "", [*RESULTS, BY_APPROVER, MERGED], "Nothing is left to do.")
    # Someone merged a newer commit that the Approver agent did not approve.
    follow(monkeypatch, issue, "merged", [bot("success")], merged=True, newer=[bot("pending")])
    assert issue.shown() == after_opening("🎉 **Merged**", "", [*RESULTS, MERGED], "Nothing is left to do.")


@pytest.mark.parametrize("repair, reason", [
    ("tests", "The Approver agent found the tests too weak."),
    ("behavior", "The Approver agent found that the code does not do what the Issue asks."),
    ("", "The Approver agent asked for changes that a person needs to check."),
])
@pytest.mark.parametrize("statuses", [
    [bot("failure")],
    [bot("failure"), bot("success")],
    [bot("error"), bot("pending")],  # The verdict was given, but the comment on the PR could not be written.
])
def test_requested_changes_show_their_kind(issue, monkeypatch, repair, reason, statuses):
    show(monkeypatch, "opened", 55, record="plan tested approved")
    follow(monkeypatch, issue, "reviewed", [bot("success")])
    # The next commit is reviewed anew, so the earlier approval no longer counts.
    follow(monkeypatch, issue, "reviewed", statuses, verdict="failure", REPAIR=repair, resolved=False)
    assert issue.shown() == after_opening("⛔ **Stopped**", reason, RESULTS, PUSH)


@pytest.mark.parametrize("blocked, reason, fix", [
    ("person", "A person asked for changes.", "Settle them on the PR."),
    ("comment", "A comment on the PR is unresolved.", "Resolve it."),
    ("tests", "The tests failed.", "Fix what failed on the PR."),
    ("waiting", "The tests gave no result within 15 minutes.", "Wait until they finish on the PR."),
    ("other", OTHER, "Check the PR."),
    ("", OTHER, "Check the PR."),
    ("Text from elsewhere", OTHER, "Check the PR."),
])
def test_an_approved_pr_that_is_not_merged_shows_what_blocks_it(issue, monkeypatch, blocked, reason, fix):
    show(monkeypatch, "opened", 55, record="plan tested approved")
    # Everything is fine by now, but the comment says what stopped the attempt.
    follow(monkeypatch, issue, "merged", [bot("success")], BLOCKED=blocked)
    assert issue.shown() == after_opening(
        "⛔ **Stopped**", reason, [*RESULTS, BY_APPROVER], f"{fix} {AGAIN_FROM}")


@pytest.mark.parametrize("state", ["reviewed", "merged"])
def test_paused_request_explains_recovery_on_the_same_issue(issue, monkeypatch, state):
    show(monkeypatch, "opened", 55, record="plan tested approved")
    verdict = "error" if state == "reviewed" else "success"
    options = {"verdict": verdict, "BLOCKED": "request" if state == "merged" else ""}
    lines = RESULTS
    if state == "merged":
        follow(monkeypatch, issue, "reviewed", [bot("success")])
        lines = [*RESULTS, BY_APPROVER]
    follow(monkeypatch, issue, state, [bot(verdict)], **options)
    assert issue.shown() == after_opening(
        "⏸️ **Paused**", "The Issue is closed or no longer matches the original request.", lines,
        f"Reopen the Issue if closed and restore the original title and body. {AGAIN_FROM}")

    follow(monkeypatch, issue, "reviewed", [bot("success")], started=2000)
    restored = issue.shown()
    assert "**Approved**" in restored and "Paused" not in restored
    follow(monkeypatch, issue, state, [bot(verdict)], **options)
    assert issue.shown() == restored
    show(monkeypatch, "opened", 56, pr="120")
    newer = issue.shown()
    follow(monkeypatch, issue, state, [bot(verdict)], **options)
    assert issue.shown() == newer


def test_a_pause_for_an_old_head_does_not_replace_current_progress(issue, monkeypatch):
    show(monkeypatch, "opened", 55)
    before = issue.shown()
    follow(monkeypatch, issue, "reviewed", [bot("error")], verdict="error", newer=[bot("pending")])
    follow(monkeypatch, issue, "merged", [bot("success")], BLOCKED="request", newer=[])
    assert issue.shown() == before


@pytest.mark.parametrize("facts, reason, fix", [
    ({"reviews": ["User"], "resolved": False}, "A person asked for changes.", "Settle them on the PR."),
    ({"resolved": False}, "A comment on the PR is unresolved.", "Resolve it."),
    ({"tests": "failure"}, "The tests failed.", "Fix what failed on the PR."),
    ({"tests": None}, OTHER, "Check the PR."),
])
def test_a_merge_attempt_that_left_no_reason_shows_what_stops_the_pr(issue, monkeypatch, facts, reason, fix):
    show(monkeypatch, "opened", 55)
    follow(monkeypatch, issue, "merged", [bot("success")], **facts)
    assert issue.shown() == after_opening("⛔ **Stopped**", reason, [MISSING, BY_APPROVER], f"{fix} {AGAIN_FROM}")


@pytest.mark.parametrize("facts, reason, fix", [
    ({"reviews": ["User"], "resolved": False}, "A person asked for changes.", "Settle them on the PR."),
    ({"reviews": ["Bot"], "resolved": False}, "A comment on the PR is unresolved.", "Resolve it."),
    ({"reviews": ["Bot"]}, "The review broke off without a verdict.", "Check the PR."),
    ({"tests": "failure"}, "The review broke off without a verdict.", "Check the PR."),
])
@pytest.mark.parametrize("statuses, lines", [
    ([], []), ([bot("error")], []), ([bot("pending")], []), ([bot("success", login="someone")], []),
    # An earlier review approved the same commit.
    ([bot("error"), bot("success")], [BY_APPROVER]),
])
def test_a_review_without_a_verdict_shows_why(issue, monkeypatch, facts, reason, fix, statuses, lines):
    show(monkeypatch, "opened", 55)
    follow(monkeypatch, issue, "reviewed", statuses, verdict="", **facts)
    assert issue.shown() == after_opening(
        "⛔ **Stopped**", reason, [MISSING, *lines], f"{fix} {AGAIN_FROM}")


def test_a_late_update_leaves_a_newer_review_alone(issue, monkeypatch):
    show(monkeypatch, "opened", 55, record="plan tested approved")
    # The verdict on the newer commit could not be published, so its status is still pending.
    follow(monkeypatch, issue, "reviewed", [bot("pending")], verdict="failure", REPAIR="tests", started=2000)
    rejected = after_opening("⛔ **Stopped**", "The Approver agent found the tests too weak.", RESULTS, PUSH, 2000)
    assert issue.shown() == rejected
    for state in ("reviewed", "merged"):
        follow(monkeypatch, issue, state, [bot("success")], newer=[bot("pending")], started=1000, BLOCKED="other")
        assert issue.shown() == rejected


def test_a_newer_verdict_on_the_pr_is_not_hidden(issue, monkeypatch):
    show(monkeypatch, "opened", 55)
    before = issue.shown()
    for state in ("reviewed", "merged"):
        follow(monkeypatch, issue, state, [bot("success")], newer=[bot("failure"), bot("pending")])
        assert issue.shown() == before


@pytest.mark.parametrize("newer", [None, [], [bot("pending")]])
def test_an_update_is_shown_until_a_newer_review_ends(issue, monkeypatch, newer):
    show(monkeypatch, "opened", 55, record="plan tested approved")
    follow(monkeypatch, issue, "reviewed", [bot("pending")], verdict="", newer=newer, started=900)
    assert issue.shown() == after_opening(
        "⛔ **Stopped**", "The review broke off without a verdict.", RESULTS, f"Check the PR. {AGAIN_FROM}", 900)
    follow(monkeypatch, issue, "reviewed", [bot("success")], newer=newer)
    assert issue.shown() == approved(RESULTS)
    follow(monkeypatch, issue, "merged", [bot("success")], newer=newer, BLOCKED="comment")
    assert issue.shown() == after_opening(
        "⛔ **Stopped**", "A comment on the PR is unresolved.", [*RESULTS, BY_APPROVER], f"Resolve it. {AGAIN_FROM}")


def test_only_known_results_are_kept(issue, monkeypatch):
    show(monkeypatch, "opened", 55, record="plan format failed tested changes tested approved")
    before = [line for line in issue.shown().splitlines() if line.startswith("- ")]
    assert len(before) == 6
    login, body = issue.comments[3]
    issue.comments[3] = login, body.replace(PLAN, f"{PLAN}\n- Text that someone added")
    follow(monkeypatch, issue, "reviewed", [bot("success")])
    assert issue.shown() == approved(before)


@pytest.mark.parametrize("state, pr", [("working", "12"), ("opened", "120")])
def test_an_older_pr_leaves_the_comment_of_a_newer_run_alone(issue, monkeypatch, state, pr):
    show(monkeypatch, state, 55, pr)
    before = issue.shown()
    follow(monkeypatch, issue, "reviewed", [bot("success")])
    assert issue.shown() == before


def test_a_pr_without_a_progress_comment_gets_none(issue, monkeypatch):
    follow(monkeypatch, issue, "merged", [bot("success")], merged=True)
    assert issue.comments == issue.others
