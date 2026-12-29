import hashlib
import json
import os
import re
import subprocess
import sys

import pytest
import yaml

import open_pr
from checks import Problem
from open_pr import description
from product_request import ready_request
from project import FACTORY

LINK = "https://github.com/owner/my.project/pull/12"
OTHER = "https://github.com/owner/my-project/pull/99"

@pytest.fixture
def ready():
    return {
        "repository": {"full_name": "owner/project", "owner": {"id": 9}},
        "action": "labeled", "label": {"name": "ready"}, "sender": {"id": 9},
        "issue": {"id": 32, "number": 7, "user": {"id": 9}, "title": "Add double", "body": "Double \u00e9\r\n"},
    }


@pytest.mark.parametrize("field", ["sender", "author", "repository", "number", "label", "secret", "pr"])
def test_wrong_request_stops_before_publication(ready, field, tmp_path, monkeypatch):
    if field == "sender":
        ready["sender"]["id"] = 8
    elif field == "author":
        ready["issue"]["user"]["id"] = 8
    elif field == "repository":
        ready["repository"]["full_name"] = "owner/other"
    elif field == "number":
        ready["issue"]["number"] = 8
    elif field == "label":
        ready["label"]["name"] = "blocked"
    elif field == "secret":
        ready["issue"]["body"] = "someone@" + "company.com"
    else:
        ready["issue"]["pull_request"] = {}
    path = tmp_path / "event.json"
    path.write_text(json.dumps(ready), encoding="utf-8")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(path))
    monkeypatch.setenv("GH_REPO", "owner/project")
    with pytest.raises(Problem):
        ready_request(7)


# Stands in for `gh`, which would call GitHub. The pull requests are kept in a file.
FAKE_GH = """
import json, os, sys
from pathlib import Path
import open_pr

store = Path(os.environ["FAKE_PULLS"])
real_run, real_read = open_pr.run, open_pr.read

def read(*command):
    if command[0] != "gh":
        return real_read(*command)
    assert command[:3] == ("gh", "pr", "list")
    options = dict(zip(command[3::2], command[4::2]))
    return json.dumps([
        pull for pull in json.loads(store.read_text())
        if options.get("--state") in ("all", pull["state"].lower())
        and options.get("--head", pull["headRefName"]) == pull["headRefName"]
        and options.get("--base", pull["baseRefName"]) == pull["baseRefName"]])

def run(*command):
    if command[0] != "gh":
        real_run(*command)
        if command[1] == "push" and os.environ.get("LATE_PULLS"):
            store.write_text(os.environ["LATE_PULLS"])
        return
    print(*command[:-1], file=sys.stderr)
    if os.environ.get("FAIL"):
        raise SystemExit("GitHub is not available")
    pulls = json.loads(store.read_text())
    pulls.append(json.loads(os.environ["NEW_PULL"]))
    store.write_text(json.dumps(pulls))
    print(pulls[-1]["url"])

open_pr.run, open_pr.read = run, read
sys.argv = ["open_pr.py", sys.argv[1]]
open_pr.main()
"""
BRANCH, TAG = "refs/heads/agent/issue-7", "refs/tags/factory-request/issue-7"
CODE = "def double(x):\n    return x * 2\n"


def pull(number=21, state="OPEN", base="trunk", head="agent/issue-7", closes=7, fork=False, linked=False):
    """GitHub records closing links only for pull requests that a person opened."""
    return {"number": number, "url": f"https://github.com/owner/project/pull/{number}", "state": state,
            "baseRefName": base, "headRefName": head, "isCrossRepository": fork,
            "author": {"is_bot": not linked}, "body": "Text" if linked else f"Closes #{closes}. More",
            "closingIssuesReferences": [{"url": f"https://github.com/owner/project/issues/{closes}"}] if linked else []}


class Remote:
    """A real git remote. Every attempt starts from a new clone, as a new runner does."""

    def __init__(self, folder, event):
        self.folder, self.path, self.attempts = folder, folder / "remote.git", 0
        event["repository"]["default_branch"] = "trunk"
        self.event, self.pulls, self.result = (folder / name for name in ("event.json", "pulls.json", "result.json"))
        self.event.write_text(json.dumps(event), encoding="utf-8")
        self.pulls.write_text("[]")
        self.approve(CODE)
        self.env = {
            **os.environ, "ISSUE_NUMBER": "7", "GH_REPO": "owner/project", "GITHUB_EVENT_PATH": str(self.event),
            "FAKE_PULLS": str(self.pulls), "NEW_PULL": json.dumps(pull()),
            "GIT_AUTHOR_NAME": "x", "GIT_AUTHOR_EMAIL": "x", "GIT_COMMITTER_NAME": "x", "GIT_COMMITTER_EMAIL": "x",
        }
        self.git("init", "--quiet", "--bare", "--initial-branch=trunk", str(self.path))
        self.git("init", "--quiet", "--initial-branch=trunk", str(folder / "seed"))
        (folder / "seed" / "factory.toml").write_text('source = "lib"\ntests = "checks"\n', encoding="utf-8")
        self.commit("Start", "trunk", folder / "seed")
        self.start = self.refs()["refs/heads/trunk"]

    def git(self, *command):
        done = subprocess.run(["git", *command], check=True, capture_output=True, encoding="utf-8", env=self.env)
        return done.stdout.strip()

    def approve(self, code):
        self.result.write_text(json.dumps({"files": [{"path": "lib/double.py", "content": code}]}), encoding="utf-8")

    def commit(self, message, ref, project):
        self.git("-C", str(project), "add", "-A")
        self.git("-C", str(project), "commit", "--quiet", "--allow-empty", "-m", message)
        self.git("-C", str(project), "push", "--quiet", str(self.path), f"HEAD:{ref}")

    def refs(self):
        lines = self.git("--git-dir", str(self.path), "show-ref").splitlines()
        return {ref: commit for commit, ref in (line.split() for line in lines)}

    def listed(self):
        return json.loads(self.pulls.read_text())

    def attempt(self, **env):
        self.attempts += 1
        self.project = self.folder / f"attempt-{self.attempts}"
        self.git("clone", "--quiet", "--depth=1", self.path.as_uri(), str(self.project))
        self.git("-C", str(self.project), "checkout", "--quiet", self.start)
        # A later commit has another date, so an attempt never repeats a commit exactly.
        dates = {f"GIT_{who}_DATE": f"2026-01-01T00:00:{self.attempts:02} +0000" for who in ("AUTHOR", "COMMITTER")}
        return subprocess.run(
            [sys.executable, "-c", FAKE_GH, str(self.result)], cwd=FACTORY, capture_output=True, encoding="utf-8",
            env={**self.env, "PROJECT_DIR": str(self.project), **dates, **env})


@pytest.fixture
def remote(tmp_path, ready):
    return Remote(tmp_path, ready)


def test_a_first_run_saves_the_branch_and_tag_and_opens_the_pr(remote):
    done = remote.attempt()
    assert done.returncode == 0, done.stderr
    refs = remote.refs()
    assert refs[BRANCH] == refs[TAG]
    message = remote.git("--git-dir", str(remote.path), "log", "-1", "--format=%B", BRANCH)
    expected = hashlib.sha256('[32,7,9,"Add double","Double \u00e9\\r\\n"]'.encode()).hexdigest()
    assert message.endswith(f"Factory-request: {expected}") and "Double " not in message
    # No --base, so the pull request goes to the project's default branch, whatever its name is.
    assert "gh pr create --head agent/issue-7 --title Add double --body\n" in done.stderr
    assert done.stdout.splitlines()[-1] == pull()["url"]
    assert remote.git("--git-dir", str(remote.path), "show", f"{BRANCH}:lib/double.py") == CODE.strip()
    assert remote.git("--git-dir", str(remote.path), "show", "--format=%s", "--name-only", BRANCH).split("\n\n") == [
        "Add double", "lib/double.py",
    ]


def test_a_second_attempt_opens_the_missing_pr_and_a_third_keeps_it(remote):
    assert remote.attempt(FAIL="1").returncode != 0
    saved = remote.refs()
    assert saved[BRANCH] == saved[TAG] and remote.listed() == []
    for _ in range(2):
        done = remote.attempt()
        assert done.returncode == 0, done.stderr
        # The workflow reads the number of the pull request from this link.
        assert done.stdout.splitlines()[-1] == pull()["url"]
        assert remote.refs() == saved and remote.listed() == [pull()]


@pytest.mark.parametrize("change, wrong", [
    ("new commit", ["branch"]), ("no branch", ["branch"]), ("no tag", ["request tag"]),
    ("tag moved", ["request tag"]), ("other files", ["branch", "request tag"]),
    ("other start", ["branch", "request tag"]), ("other Issue text", ["branch", "request tag"]),
    ("same work twice", ["request tag"]),
])
def test_a_branch_or_tag_that_does_not_match_stops_the_run(remote, ready, change, wrong):
    remote.attempt(FAIL="1")
    if change == "new commit":
        remote.commit("Later", BRANCH, remote.project)
    elif change in ("no branch", "no tag"):
        remote.git("--git-dir", str(remote.path), "update-ref", "-d", BRANCH if change == "no branch" else TAG)
    elif change == "tag moved":
        remote.git("--git-dir", str(remote.path), "update-ref", TAG, remote.start)
    elif change == "other files":
        remote.approve("def double(x):\n    return x + x\n")
    elif change == "other start":
        remote.commit("Next", "trunk", remote.folder / "seed")
        remote.start = remote.refs()["refs/heads/trunk"]
    elif change == "other Issue text":
        ready["issue"]["body"] = "PrivateText"
        remote.event.write_text(json.dumps(ready), encoding="utf-8")
    else:
        first = remote.refs()[BRANCH]
        for ref in (BRANCH, TAG):
            remote.git("--git-dir", str(remote.path), "update-ref", "-d", ref)
        remote.attempt(FAIL="1")
        remote.git("-C", str(remote.folder / "attempt-1"), "push", "--quiet", str(remote.path), f"+{first}:{TAG}")
    before = remote.refs()
    done = remote.attempt()
    stopped = [f"The {name} does not match this run." for name in wrong] + ["Nothing was changed."]
    assert done.returncode != 0 and done.stderr.splitlines()[-len(stopped):] == stopped
    assert "gh pr create" not in done.stderr and remote.refs() == before and remote.listed() == []


@pytest.mark.parametrize("saved, found", [
    (False, [pull(head="other")]), (False, [pull(head="other", linked=True)]), (False, [pull(fork=True)]), (False, [pull(state="CLOSED")]),
    (True, [pull(state="MERGED")]), (True, [pull(base="other")]), (True, [pull(closes=8)]),
    (True, [pull(), pull(22, state="CLOSED")]), (True, [pull(), pull(22, head="other")]),
], ids=["other branch", "linked", "fork", "closed", "merged", "other base", "other Issue", "extra closed", "extra other branch"])
def test_a_pr_that_does_not_match_stops_the_run_before_it_saves_anything(remote, found, saved):
    if saved:
        remote.attempt(FAIL="1")
    remote.pulls.write_text(json.dumps(found))
    before = remote.refs()
    done = remote.attempt()
    assert done.returncode != 0
    assert done.stderr.splitlines()[-2:] == ["The pull request does not match this run.", "Nothing was changed."]
    assert "gh pr create" not in done.stderr and remote.refs() == before and remote.listed() == found


def test_a_pr_that_appears_while_saving_is_never_doubled(remote):
    late = [pull(head="other", linked=True)]
    done = remote.attempt(LATE_PULLS=json.dumps(late))
    assert done.returncode != 0 and "gh pr create" not in done.stderr and remote.listed() == late
    assert done.stderr.splitlines()[-2:] == [
        "The pull request does not match this run.", "The branch and tag were saved. No pull request was opened."]


def test_a_failed_command_keeps_issue_text_out_of_the_log(tmp_path, monkeypatch):
    monkeypatch.setattr(open_pr, "ROOT", tmp_path)
    with pytest.raises(SystemExit, match=r"^git no-such-command failed\.$"):
        open_pr.run("git", "no-such-command", "PrivateTitle")


def test_other_prs_do_not_stop_the_run(remote):
    quoted = {**pull(34, head="other"), "author": {"is_bot": False}, "body": "A person wrote `Closes #7` as an example"}
    other = [quoted, pull(30, head="other", closes=70), pull(33, head="other", closes=70, linked=True),
             pull(31, state="CLOSED", head="other"), pull(32, fork=True, closes=8)]
    remote.pulls.write_text(json.dumps(other))
    assert remote.attempt().returncode == 0
    assert remote.listed() == [*other, pull()]


def test_every_attempt_checks_the_approved_files_first(remote):
    remote.attempt(FAIL="1")
    before = remote.refs()
    remote.approve('KEY = "AKIA' + 'ABCDEFGHIJKLMNOP"\n')
    done = remote.attempt()
    assert done.returncode != 0 and "seems to contain" in done.stderr and remote.refs() == before


def test_an_opened_pr_moves_the_issue_from_blocked_to_in_review():
    workflow = yaml.safe_load((FACTORY.parent / ".github" / "workflows" / "factory.yml").read_text(encoding="utf-8"))
    step = workflow["jobs"]["open-pr"]["steps"][-1]["run"]
    assert "--remove-label in-progress --remove-label blocked --add-label in-review" in step
    assert step.index("build.yml") < step.index("approve.yml") < step.index("gh issue edit")


@pytest.mark.skipif(os.name == "nt", reason="the workflow runs its steps on Linux")
@pytest.mark.parametrize("printed, number", [
    (["saved lib/double.py", LINK], "12"),
    ([LINK, "saved lib/double.py", "saved checks/pull/99"], "12"),
    (["saved lib/double.py", "saved checks/pull/99"], ""),
    (["99", OTHER, LINK, "saved lib/double.py"], "12"),
    ([OTHER, LINK + "/files", f"See {LINK}", LINK[:-2] + "0"], ""),
    ([LINK, LINK[:-1] + "3"], ""),
])
def test_the_printed_link_decides_what_the_run_starts_and_shows(tmp_path, printed, number):
    """Runs the real steps of the workflow. Only the programs that they start are replaced."""
    jobs = yaml.safe_load((FACTORY.parent / ".github/workflows/factory.yml").read_text(encoding="utf-8"))["jobs"]
    output = tmp_path / "output"
    output.touch()
    (tmp_path / "progress.py").touch()
    env = {**os.environ, "FACTORY": tmp_path.as_posix(), "RUNNER_TEMP": tmp_path.as_posix(),
           "GITHUB_OUTPUT": output.as_posix(), "ISSUE_NUMBER": "7", "DEFAULT_BRANCH": "main",
           "GITHUB_SERVER_URL": "https://github.com", "GITHUB_REPOSITORY": "owner/my.project"}

    def step(job, name, python='echo "python ${1##*/} $2"', **more):
        [found] = [step for step in jobs[job]["steps"] if step.get("name") == name]
        fakes = f'git() {{ :; }}\ngh() {{ echo "gh $*"; }}\npython() {{ {python}; }}\n'
        return subprocess.run(["bash", "-eo", "pipefail", "-c", fakes + found["run"]],
                              env={**env, **more}, capture_output=True, encoding="utf-8")

    opened = step("open-pr", "Open the pull request", 'printf "%s\\n" "$PRINTED"', PRINTED="\n".join(printed))
    assert opened.stderr.splitlines()[:len(printed)] == printed
    # A failed step also ends its job, so the tests and the review do not start.
    assert (opened.returncode == 0) == bool(number)
    assert output.read_text(encoding="utf-8") == (f"number={number}\n" if number else "")
    assert "if" not in jobs["open-pr"]["steps"][-1]
    if number:
        started = step("open-pr", "Start its tests and review", PR_NUMBER=number)
        assert started.stdout.splitlines() == [
            "gh workflow run build.yml --ref agent/issue-7",
            "gh workflow run approve.yml --ref main -f pr=12",
            "gh issue edit 7 --remove-label in-progress --remove-label blocked --add-label in-review",
        ]
    else:
        assert "needs.open-pr.result != 'success'" in jobs["stopped"]["if"]
        assert "--add-label blocked" in step("stopped", "Mark the Issue as blocked").stdout
    shown = step("finished", "Show how the run ended", PR_NUMBER=number)
    assert shown.stdout == f"python progress.py {'opened' if number else 'stopped'}\n"


def test_description_uses_the_template_headings_and_closes_the_issue():
    template = (FACTORY.parent / ".github" / "pull_request_template.md").read_text(encoding="utf-8")
    text = description(7, {"product/clock.py": "", "product/test_clock.py": ""})
    expected = re.findall("^## .+$", template, re.MULTILINE)
    expected.remove("## Type of change")  # The factory does not know it.
    assert re.findall("^## .+$", text, re.MULTILINE) == expected
    assert re.search(r"\bCloses #7\b", text)
    assert "approved" not in text.lower()
    assert "- `product/clock.py`\n- `product/test_clock.py`" in text
