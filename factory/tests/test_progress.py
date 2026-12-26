import subprocess
import sys

import pytest

import progress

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


def text(run, now, step):
    return f"<!-- factory-progress {run} -->\n### Factory progress\n\n{now}\n\n**Next:** {step}"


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
