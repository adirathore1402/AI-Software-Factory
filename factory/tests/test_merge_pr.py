import json
from types import SimpleNamespace

import pytest
import yaml

import merge_pr
import product_request
from project import FACTORY, read_project


def pull(**changes):
    same_repo = {"repo": {"id": 1, "default_branch": "main"}}
    return {"state": "open", "draft": False, "base": {"ref": "main", **same_repo},
            "head": {"ref": "feature/example", "sha": "new", **same_repo}, **changes}


def review(state, kind="User"):
    return {"state": state, "author": {"__typename": kind}}


def thread(resolved):
    return {"isResolved": resolved}


def status(state="success", login=merge_pr.BOT_LOGIN):
    return {"context": "Approval bot", "state": state, "creator": {"login": login}}


def check(status="completed", conclusion="success", number=1):
    return {"id": number, "name": "test", "app": {"slug": "github-actions"},
            "status": status, "conclusion": conclusion}


@pytest.mark.parametrize("expected, changes", [
    ("merge", {}),
    ("merge", {"reviews": [review("APPROVED")], "threads": [thread(True)]}),
    ("stop", {"statuses": [status("success"), status("failure")]}),
    ("stop", {"statuses": [status("pending"), status("failure")]}),
    ("merge", {"statuses": [status(), status("error")]}),
    ("merge", {"statuses": [status(), status("failure", login="someone")]}),
    ("merge", {"statuses": [status(), {**status("failure"), "context": "Other"}]}),
    ("stop", {"pr": pull(state="closed")}),
    ("stop", {"pr": pull(draft=True)}),
    ("stop", {"pr": pull(base={"ref": "other", "repo": {"id": 1}})}),
    ("stop", {"pr": pull(base={"ref": "main", "repo": {"id": 1, "default_branch": "trunk"}})}),
    ("stop", {"pr": pull(head={"sha": "new", "repo": {"id": 2}})}),
    ("stop", {"pr": pull(head={"sha": "new", "repo": None})}),
    ("stop", {"reviews": [review("APPROVED"), review("CHANGES_REQUESTED")]}),
    ("stop", {"reviews": [review("CHANGES_REQUESTED", "Bot")]}),
    ("stop", {"reviews": [{"state": "CHANGES_REQUESTED", "author": None}]}),
    ("stop", {"threads": [thread(True), thread(False)]}),
    ("stop", {"statuses": [status("failure"), status("success")]}),
    ("stop", {"statuses": [status("error")]}),
    ("stop", {"statuses": [status(login="someone")]}),
    ("merge", {"checks": [check(number=2), check(conclusion="failure")]}),
    ("stop", {"checks": [check(), check(conclusion="failure", number=2)]}),
    ("wait", {"statuses": []}),
    ("wait", {"statuses": [status("pending"), status("success")]}),
    ("wait", {"checks": []}),
    ("wait", {"checks": [check(), check("in_progress", None, number=2)]}),
])
def test_merges_only_when_nothing_is_unresolved(expected, changes):
    facts = {"pr": pull(), "reviews": [], "threads": [], "statuses": [status()], "checks": [check()], **changes}
    action, reason = merge_pr.decide(**facts)
    assert action == expected, reason


@pytest.fixture
def github(monkeypatch):
    """A pretend GitHub that remembers merges. Tests change its answers."""
    fake = SimpleNamespace(threads=[], reviews=[], statuses=[[status()], [status()]],
                           merges=[], paths=[], files=[{"filename": "README.md"}], started=[], failures=0,
                           body=None, issues=[], issue_result=0, merged=True, pushes=[], open_pulls=[],
                           default_branch="main", push_error=None,
                           branches=[{"name": "feature/example", "protected": False, "commit": {"sha": "new"}}])

    def run(command, **options):
        if command[0] == "git":
            fake.pushes.append(command)
            if fake.push_error:
                raise fake.push_error
            return SimpleNamespace(returncode=0)
        if command[1] == "issue":
            fake.issues.append(command[2:])
            if fake.issue_result and options.get("check"):
                raise merge_pr.subprocess.CalledProcessError(fake.issue_result, command)
            if command[2] == "reopen":
                fake.issue["state"] = "open"
            if command[-2:] == ["--remove-label", "done"]:
                fake.issue["labels"] = []
            return SimpleNamespace(returncode=fake.issue_result)
        if command[1] == "workflow":
            assert command[-2:] == ["--ref", fake.default_branch]
            if fake.failures:
                fake.failures -= 1
                return SimpleNamespace(returncode=1)
            fake.started.append(command[3])
            return SimpleNamespace(returncode=0)
        path = command[2]
        fake.paths.append(path)
        if path.endswith("/dispatches"):
            assert command[3:] == ["--method", "POST", "--raw-field", f"ref={fake.default_branch}",
                                   "--field", "return_run_details=true"]
            fake.at_dispatch.append((fake.issue["state"], list(fake.issue["labels"])))
            if fake.failures and path.endswith("release.yml/dispatches"):
                fake.failures -= 1
                fake.started += [path.split("/")[-2]] * fake.answer_lost
                reason = "response lost" if fake.answer_lost else "gh: rejected (HTTP 422)"
                raise merge_pr.subprocess.CalledProcessError(1, command, stderr=reason)
            fake.started.append(path.split("/")[-2])
            answer = {"workflow_run_id": 100 + len(fake.started)}
        elif "/runs?" in path:
            assert "head_sha=merged" in path and "event=workflow_dispatch" in path
            if fake.listings:
                count = fake.listings.pop(0)
                if count is None:
                    raise merge_pr.subprocess.CalledProcessError(1, command)
            else:
                count = 1
            name = path.split("/")[-2]
            answer = {"total_count": count, "workflow_runs": [
                {"id": 101 + i, "head_sha": "merged", "path": f".github/workflows/{name}",
                 "actor": {"login": merge_pr.BOT_LOGIN}, "head_branch": fake.default_branch,
                 "event": "workflow_dispatch"} for i in range(count)]}
        elif path.endswith("/issues/32"):
            answer = fake.issue
        elif path == "graphql":
            assert "--paginate" in command and "--slurp" in command
            items = fake.threads if any("reviewThreads" in part for part in command) else fake.reviews
            answer = [{"data": {"repository": {"pullRequest": {"found": {"nodes": page}}}}}
                      for page in ([], items)]
        elif path.endswith("/merge"):
            fake.merges.append(command)
            answer = {"merged": fake.merged, "sha": "merged"}
        elif "/branches?" in path:
            answer = [fake.branches]
        elif "/pulls?" in path:
            answer = [fake.open_pulls]
        elif "/statuses" in path:
            assert path.endswith(f"/commits/{fake.head['sha']}/statuses?per_page=100")
            assert "--paginate" in command and "--slurp" in command
            answer = [fake.statuses.pop(0), *fake.older_pages]
        elif "/check-runs" in path:
            answer = [{"check_runs": [check()]}]
        elif "/files" in path:
            answer = [fake.files]
        else:
            answer = pull(title="Title", body=fake.body, head=fake.head)
            answer["base"]["ref"] = fake.default_branch
            answer["base"]["repo"]["default_branch"] = fake.default_branch
        return SimpleNamespace(stdout=json.dumps(answer))

    fake.head = pull()["head"]
    fake.older_pages = []
    fake.answer_lost = False
    fake.listings, fake.at_dispatch = [], []
    fake.issue = {"number": 32, "state": "open", "labels": []}
    monkeypatch.setattr(merge_pr.subprocess, "run", run)
    monkeypatch.setattr(merge_pr.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(merge_pr.sys, "argv", ["merge_pr.py"])
    monkeypatch.setenv("GH_REPO", "owner/repo")
    monkeypatch.setenv("PR_NUMBER", "7")
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
    return fake


def test_waits_then_squash_merges_the_checked_commit(github):
    github.statuses = [[], [status()]]
    merge_pr.main()
    [command] = github.merges
    assert "merge_method=squash" in command
    assert "sha=new" in command


@pytest.mark.parametrize("change, reason", [("edit", "requirements changed"), ("hidden", "Closes #7")])
def test_changed_request_after_approval_stops_merge(github, monkeypatch, capsys, change, reason):
    head = "a" * 40
    github.head.update(ref="agent/issue-7", sha=head)
    github.body = "Closes #7"
    issue = {"id": 19, "number": 7, "user": {"id": 42}, "state": "open",
             "title": "Status endpoint", "body": "Return 204 with no body"}
    records = {
        "git/ref/tags/factory-request/issue-7": {"object": {"type": "commit", "sha": head}},
        f"git/commits/{head}": {"message": "Factory-request: " + product_request.fingerprint(issue)},
        "issues/7": issue,
    }
    monkeypatch.setattr(product_request, "api", records.__getitem__)
    monkeypatch.setattr(merge_pr.sys, "argv", ["merge_pr.py", "--check"])
    merge_pr.main()
    assert capsys.readouterr().out.startswith("merge:")
    if change == "edit":
        issue["body"] = "Return 200"
    else:
        github.body = "<!-- Closes #7 -->"
    monkeypatch.setattr(merge_pr.sys, "argv", ["merge_pr.py"])
    with pytest.raises(SystemExit, match=reason):
        merge_pr.main()
    assert not github.merges


def test_reads_comments_right_before_merging(github):
    merge_pr.main()
    index = github.paths.index("repos/owner/repo/pulls/7/merge")
    assert github.paths[index - 1] == "graphql"


@pytest.mark.parametrize("on_github", [True, False])
def test_deletes_only_the_merged_tip_in_the_right_repo(github, monkeypatch, on_github):
    if on_github:
        monkeypatch.setenv("GITHUB_ACTIONS", "true")
    merge_pr.main()
    [command] = github.pushes
    assert "--force-with-lease=refs/heads/feature/example:new" in command
    assert command[-2:] == ["https://github.com/owner/repo.git", ":refs/heads/feature/example"]


@pytest.mark.parametrize("case", ["gone", "changed", "protected", "default", "base", "head"])
def test_leaves_other_branches_alone(github, case):
    if case == "gone":
        github.branches.clear()
    elif case == "changed":
        github.branches[0]["commit"]["sha"] = "newer"
    elif case == "protected":
        github.branches[0]["protected"] = True
    elif case == "default":
        github.default_branch = "feature/example"
    else:
        other = {"head": {"ref": "other"}, "base": {"ref": "main"}}
        other[case]["ref"] = "feature/example"
        github.open_pulls = [other]
    merge_pr.main()
    assert not github.pushes


def test_no_cleanup_or_release_if_merge_not_confirmed(github, monkeypatch):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    github.merged = False
    github.files = [{"filename": "product/app.py"}]
    with pytest.raises(SystemExit, match="Not merged"):
        merge_pr.main()
    assert not github.pushes and not github.started


def test_cleanup_failure_warns_without_stopping_release(github, monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    github.push_error = merge_pr.subprocess.CalledProcessError(1, ["git", "push"])
    github.files = [{"filename": "product/app.py"}]
    merge_pr.main()
    assert github.started == ["release.yml"]
    assert "::warning::Merged #7" in capsys.readouterr().out


@pytest.mark.parametrize("statuses, merges", [([status()], 1), ([], 0)])
def test_after_the_time_limit_merges_only_if_ready(github, monkeypatch, statuses, merges):
    github.statuses = [statuses]
    monkeypatch.setattr(merge_pr, "WAIT_MINUTES", -1)
    if merges:
        merge_pr.main()
    else:
        with pytest.raises(SystemExit, match="Waiting for the Approval bot"):
            merge_pr.main()
    assert len(github.merges) == merges


@pytest.mark.parametrize("name, facts", [
    ("person", {"reviews": [review("CHANGES_REQUESTED")], "threads": [thread(False)]}),
    ("comment", {"reviews": [review("CHANGES_REQUESTED", "Bot")], "threads": [thread(False)]}),
    ("other", {"reviews": [review("CHANGES_REQUESTED", "Bot")]}),
    ("comment", {"threads": [thread(False)], "checks": [check(conclusion="failure")]}),
    ("comment", {"threads": [thread(False)], "pr": pull(draft=True)}),
    ("tests", {"checks": [check(conclusion="failure")], "pr": pull(draft=True)}),
    ("other", {"pr": pull(draft=True)}),
    ("tests", {"checks": [check(conclusion="failure")]}),
    ("tests", {"checks": [check(conclusion="timed_out")]}),
    ("other", {"checks": [check(conclusion="skipped")]}),
    ("waiting", {"checks": []}),
    ("waiting", {"checks": [check("in_progress", None)], "statuses": [status("pending"), status()]}),
    # The order also holds for reasons that do not come from the owner.
    ("waiting", {"checks": [], "reviews": [review("CHANGES_REQUESTED", "Bot")]}),
    ("tests", {"checks": [check(conclusion="failure")], "statuses": [status(login="someone")]}),
    ("tests", {"checks": [check(conclusion="failure")], "statuses": [status("failure"), status()]}),
    ("other", {"statuses": []}),
    ("other", {"statuses": [status("error")]}),
])
def test_a_stopped_merge_leaves_a_fixed_name_for_the_reason(github, monkeypatch, tmp_path, name, facts):
    decide, newest_test, output = merge_pr.decide, merge_pr.newest_test, tmp_path / "output"
    given = {"pr": pull(), "reviews": [], "threads": [], "statuses": [status()], "checks": [check()], **facts}
    monkeypatch.setattr(merge_pr, "decide", lambda *_: decide(**given))
    monkeypatch.setattr(merge_pr, "newest_test", lambda _: newest_test(given["checks"]))
    monkeypatch.setattr(merge_pr, "WAIT_MINUTES", -1)
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    with pytest.raises(SystemExit, match="Not merged"):
        merge_pr.main()
    assert output.read_text() == f"blocked={name}\n"
    assert not github.merges


@pytest.mark.parametrize("name, facts, minutes", [
    ("comment", {"threads": [thread(False)]}, 15),
    ("tests", {"checks": [check(conclusion="failure")]}, 15),
    ("other", {"checks": []}, 15),  # The attempt stopped at once, so it did not wait for the tests.
    ("waiting", {"checks": []}, -1),
])
@pytest.mark.parametrize("sha, message", [("new", "requirements changed"), ("old", "another commit")])
def test_a_change_during_the_attempt_does_not_hide_what_the_owner_can_fix(
        github, monkeypatch, tmp_path, name, facts, minutes, sha, message):
    decide, newest_test, output = merge_pr.decide, merge_pr.newest_test, tmp_path / "output"
    given = {"pr": pull(), "reviews": [], "threads": [], "statuses": [status()], "checks": [check()], **facts}

    def changed(*_):
        raise merge_pr.Problem("The Issue's requirements changed")

    monkeypatch.setattr(merge_pr, "decide", lambda *_: decide(**given))
    monkeypatch.setattr(merge_pr, "newest_test", lambda _: newest_test(given["checks"]))
    monkeypatch.setattr(merge_pr, "verified_issue", changed)
    monkeypatch.setattr(merge_pr, "WAIT_MINUTES", minutes)
    monkeypatch.setenv("SHA", sha)
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    with pytest.raises(SystemExit, match=message):
        merge_pr.main()
    assert output.read_text() == f"blocked={name}\n"
    assert not github.merges


def test_an_attempt_merges_only_the_commit_that_was_approved(github, monkeypatch):
    monkeypatch.setenv("SHA", "old")
    with pytest.raises(SystemExit, match="another commit"):
        merge_pr.main()
    assert not github.merges
    github.statuses = [[status()]]
    monkeypatch.setenv("SHA", "new")
    merge_pr.main()
    assert len(github.merges) == 1


def test_check_only_reports(github, monkeypatch, capsys):
    monkeypatch.setattr(merge_pr.sys, "argv", ["merge_pr.py", "--check"])
    merge_pr.main()
    assert capsys.readouterr().out.startswith("merge:")
    assert not github.merges and not github.pushes


def test_rejection_on_second_page_stops_readiness_and_merge(github, monkeypatch, capsys):
    github.older_pages = [[status("failure")]]
    monkeypatch.setattr(merge_pr.sys, "argv", ["merge_pr.py", "--check"])
    merge_pr.main()
    assert capsys.readouterr().out.startswith("stop:")
    monkeypatch.setattr(merge_pr.sys, "argv", ["merge_pr.py"])
    with pytest.raises(SystemExit, match="new commit"):
        merge_pr.main()
    assert not github.merges


def test_failed_status_read_prevents_merge(github, monkeypatch):
    def unavailable(path, *args):
        assert "/statuses" in path
        raise merge_pr.subprocess.CalledProcessError(1, "gh")

    monkeypatch.setattr(merge_pr, "api_list", unavailable)
    with pytest.raises(merge_pr.subprocess.CalledProcessError):
        merge_pr.main()
    assert not github.merges


@pytest.mark.parametrize("files, started", [
    ([{"filename": "README.md"}], []),
    ([{"filename": ".github/skills/pr-review/SKILL.md"}], ["release-agents.yml"]),
    ([{"filename": "product/app.py"}], ["release.yml"]),
    ([{"filename": "docs/app.py", "previous_filename": "product/app.py"}], ["release.yml"]),
    ([{"filename": "product/app.py"}, {"filename": "factory/agents/planner.md"}], ["release.yml", "release-agents.yml"]),
])
def test_on_github_starts_only_the_needed_releases(github, monkeypatch, files, started):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    github.files = files
    merge_pr.main()
    assert github.merges
    assert github.started == started


def test_merges_and_releases_on_the_project_default_branch(github, monkeypatch):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    github.default_branch = "trunk"
    github.files = [{"filename": "product/app.py"}]
    merge_pr.main()
    assert github.merges and github.started == ["release.yml"]


@pytest.mark.parametrize("body, closed", [
    ("Closes #32. Also closes #4, and closes #32 again", ["32", "4"]),
    ("See #32", []),
    ("<!-- add Closes #5 -->", []),
    (None, []),
])
def test_on_github_closes_the_named_issues(github, monkeypatch, body, closed):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    github.body = body
    merge_pr.main()
    labels = ["--remove-label", "in-review", "--add-label", "done"]
    assert github.issues == [command for number in closed for command in (["close", number], ["edit", number, *labels])]


def test_an_issue_that_cannot_be_closed_does_not_stop_the_release(github, monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    github.body = "Closes #32"
    github.issue_result = 1
    github.files = [{"filename": "product/app.py"}]
    merge_pr.main()
    assert "Could not close issue #32" in capsys.readouterr().out
    assert github.issues == [["close", "32"]]
    assert github.started == ["release.yml"]


@pytest.mark.parametrize("sha", [None, "merged"])
def test_tries_again_when_a_release_does_not_start(github, sha):
    github.failures = 1
    merge_pr.start_releases(["release.yml"], "main", sha)
    assert github.started == ["release.yml"]


def test_a_release_whose_answer_was_lost_is_not_started_again(github, monkeypatch, tmp_path):
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "output"))
    github.failures, github.answer_lost = 1, True
    github.listings = [None, 0, 1]
    merge_pr.start_releases(["release.yml"], "main", "merged")
    assert github.started == ["release.yml"]
    assert (tmp_path / "output").read_text() == 'releases={"release.yml": 101}\n'


@pytest.mark.parametrize("matches", [0, 2])
def test_an_uncertain_start_is_not_repeated_or_guessed(github, monkeypatch, tmp_path, matches):
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "output"))
    github.failures, github.answer_lost = 1, True
    github.listings = [matches] * 10
    with pytest.raises(SystemExit, match="confirm"):
        merge_pr.start_releases(["release.yml", "release-agents.yml"], "main", "merged")
    assert github.started == ["release.yml", "release-agents.yml"]
    assert len(github.at_dispatch) == 2
    assert (tmp_path / "output").read_text() == 'releases={"release.yml": 0, "release-agents.yml": 102}\n'


def test_two_lost_answers_fit_in_the_time_left_after_waiting_for_tests(monkeypatch, tmp_path):
    clock, starts = [0], []
    monkeypatch.setattr(merge_pr, "time", SimpleNamespace(monotonic=lambda: sum(clock), sleep=clock.append))
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "output"))

    def github(path, *options, **kwargs):
        if path.endswith("/dispatches"):
            name = path.split("/")[2]
            starts.append(name)
            if starts.count(name) < 4:
                raise merge_pr.subprocess.CalledProcessError(1, "gh", stderr="gh: rejected (HTTP 422)")
            raise merge_pr.subprocess.CalledProcessError(1, "gh", stderr="answer lost")
        return {"total_count": 0, "workflow_runs": []}

    monkeypatch.setattr(merge_pr, "api", github)
    with pytest.raises(SystemExit, match="confirm"):
        merge_pr.start_releases(["api.yml", "web.yml"], "main", "merged")
    assert starts.count("api.yml") == starts.count("web.yml") == 4
    assert sum(clock) <= 120
    assert (tmp_path / "output").read_text() == 'releases={"api.yml": 0, "web.yml": 0}\n'


def test_a_slow_first_round_does_not_skip_a_required_release(monkeypatch):
    names = [f"release-{index}.yml" for index in range(13)]
    starts = []

    def dispatch(name, branch):
        starts.append(name)
        return len(starts)

    monkeypatch.setattr(merge_pr, "dispatch", dispatch)
    monkeypatch.setattr(merge_pr, "time", SimpleNamespace(monotonic=lambda: len(starts) * 9.9, sleep=lambda _: None))
    runs = merge_pr.receipts(names, "main", "merged")
    assert starts == names
    assert runs[names[-1]] == 13


@pytest.mark.parametrize("refused", [False, True])
def test_restoring_the_issue_precedes_dispatch_but_cannot_prevent_it(github, monkeypatch, refused):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setattr(merge_pr, "verified_issue", lambda *_: {"number": 32})
    github.files = [{"filename": "product/app.py"}]
    github.issue.update(state="closed", labels=[{"name": "done"}])
    github.issue_result = int(refused)
    github.failures = 1
    merge_pr.main()
    assert github.issues[0] == ["reopen", "32"]
    if not refused:
        assert github.at_dispatch == [("open", []), ("open", [])]
    assert github.started == ["release.yml"]


@pytest.mark.parametrize("sha", [None, "merged"])
def test_a_release_that_never_starts_is_named_and_does_not_stop_the_others(github, sha):
    github.failures = 4
    with pytest.raises(SystemExit, match="by hand: gh workflow run release.yml --ref main$"):
        merge_pr.start_releases(["release.yml", "release-agents.yml"], "main", sha)
    assert github.started == ["release-agents.yml"]


@pytest.mark.parametrize("built, path, failures, closed, releases", [
    (True, "product/app.py", 0, False, {"release.yml": 101}),
    (True, "product/app.py", 4, False, {"release.yml": None}),
    (True, "README.md", 0, True, {}),
    (False, "product/app.py", 0, True, None),
])
def test_only_a_factory_pr_with_a_release_leaves_its_issue_open(
        github, monkeypatch, tmp_path, built, path, failures, closed, releases):
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setattr(merge_pr, "verified_issue", lambda *_: {"number": 32} if built else None)
    github.body, github.files, github.failures = "Closes #32", [{"filename": path}], failures
    if failures:
        with pytest.raises(SystemExit, match="not every release started"):
            merge_pr.main()
    else:
        merge_pr.main()
    assert (["close", "32"] in github.issues) == closed
    assert bool(github.issues) == closed
    assert github.started == (["release.yml"] if path == "product/app.py" and not failures else [])
    written = output.read_text() if output.exists() else ""
    assert written == (f"releases={json.dumps(releases)}\n" if releases is not None else "")


def test_on_a_pc_starts_no_releases(github):
    github.files = [{"filename": "product/app.py"}]
    merge_pr.main()
    assert github.merges
    assert not github.started


def test_only_a_merged_factory_spec_dispatches_its_pr_number(github, monkeypatch):
    monkeypatch.setenv("GH_REPO", merge_pr.FACTORY_REPO)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    github.files = [{"filename": "specs/SPEC-001-r1.md"}]
    original = merge_pr.subprocess.run
    calls = []

    def run(command, **options):
        if command[1] == "workflow":
            assert github.merges and options["check"]
            calls.append(command)
            return
        return original(command, **options)

    monkeypatch.setattr(merge_pr.subprocess, "run", run)
    merge_pr.main()
    assert calls == [["gh", "workflow", "run", "spec-issues.yml", "--ref", "main", "-f", "pr=7"]]


def test_rechecks_task_revision_before_merge_even_with_green_checks(github, monkeypatch):
    monkeypatch.setenv("GH_REPO", merge_pr.FACTORY_REPO)

    def outdated(*args):
        raise SystemExit("superseded")

    monkeypatch.setattr(merge_pr, "task_context", outdated)
    with pytest.raises(SystemExit, match="superseded"):
        merge_pr.main()
    assert not github.merges


def test_workflow_changes_are_merged_on_a_pc(github):
    github.files = [{"filename": ".github/workflows/build.yml"}]
    merge_pr.main()
    assert github.merges


@pytest.mark.parametrize("file", [
    {"filename": ".github/workflows/release.yml"},
    {"filename": "archive/build.yml", "previous_filename": ".github/workflows/build.yml"},
])
def test_workflow_changes_report_a_local_handoff(github, monkeypatch, tmp_path, capsys, file):
    summary = tmp_path / "summary"
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    github.files = [file]
    github.body = "Closes #32"
    merge_pr.main()
    output = capsys.readouterr().out
    assert "::notice::" in output and "not merged" in output
    assert "PR #7" in summary.read_text(encoding="utf-8")
    assert "merge_pr.py" in summary.read_text(encoding="utf-8")
    assert not (github.merges or github.started or github.issues or github.pushes)


def test_unresolved_comments_still_fail_before_handoff(github, monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    github.files = [{"filename": ".github/workflows/build.yml"}]
    github.threads = [thread(False)]
    with pytest.raises(SystemExit, match="Unresolved comments"):
        merge_pr.main()
    assert "::notice::" not in capsys.readouterr().out
    assert not github.merges


@pytest.mark.parametrize("rules, expected", [
    ("", []),
    ('[releases]\n"bundle.yml" = ["api/"]', ["bundle.yml"]),
    ('[releases]\n"bundle.yml" = ["api/server.py"]', []),
])
def test_release_rules_belong_to_the_target_repo(github, monkeypatch, tmp_path, rules, expected):
    (tmp_path / "factory.toml").write_text(f'source = "api"\ntests = "tests"\n{rules}', encoding="utf-8")
    monkeypatch.setattr(merge_pr, "PROJECT", read_project(tmp_path))
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    github.files = [{"filename": "api/server.py.old"}, {"filename": "product/app.py"}]
    merge_pr.main()
    assert github.started == expected


@pytest.mark.parametrize("name", merge_pr.PROJECT.releases)
def test_releases_start_for_the_same_files_as_their_workflows(name):
    workflow = FACTORY.parent / ".github" / "workflows" / name
    # YAML reads the word "on" as True.
    listed = yaml.safe_load(workflow.read_text(encoding="utf-8"))[True]["push"]["paths"]
    assert listed == [path + "**" if path.endswith("/") else path for path in merge_pr.PROJECT.releases[name]]


@pytest.mark.parametrize("name, reviews, threads", [
    ("comment", [], [thread(False)]),
    ("person", [review("CHANGES_REQUESTED")], [thread(False)]),
])
def test_does_not_merge_with_an_open_request_on_any_page(github, monkeypatch, tmp_path, name, reviews, threads):
    github.reviews, github.threads = reviews, threads
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "output"))
    with pytest.raises(SystemExit, match="Not merged"):
        merge_pr.main()
    assert (tmp_path / "output").read_text() == f"blocked={name}\n"
    assert not github.merges
