import base64
import subprocess
import sys

import pytest

import activity
import spec_issues
import step_times as s

NOW = s.moment("2026-01-01T12:00:00Z")
A, B, MISSING = "SPEC-101-r1", "SPEC-102-r1", "SPEC-103-r1"
PRIVATE = "PrivateText"
NEW = f"\n\n## Product ask\n{PRIVATE}\n\n## Acceptance criteria\n- {PRIVATE}"
TWO_TASKS = (f"\n\n## Product ask\n{PRIVATE}\n\n## Scope\nx\n\n## Non-goals\nx\n\n## Acceptance criteria\n"
             "- AC-01: x\n- AC-02: y\n\n## Verification\nx\n\n## Tasks\n- T01: AC-01\n- T02: AC-02")


def at(clock):
    return f"2026-01-01T{clock}:00Z"


def sha(number):
    return f"{number:040x}"


class GitHub:
    """Answer only the reads the report needs, so any other request fails the test."""

    def __init__(self):
        self.data = {}

    def api(self, path, *options):
        assert not options, "The report must not send options that could write"
        if path not in self.data:
            raise subprocess.CalledProcessError(1, "gh")
        return self.data[path]

    def api_list(self, path, key=None):
        found = self.api(path)
        return found[key] if key else found

    def spec(self, key, number, opened, merged, text=NEW):
        pin = sha(number)
        self.data[f"commits?path=specs/{key}.md&sha=main&per_page=2"] = [dict(sha=pin)]
        self.data[f"contents/specs/{key}.md?ref={pin}"] = dict(
            encoding="base64", content=base64.b64encode(f"# {key}{text}".encode()).decode())
        self.data[f"commits/{pin}/pulls"] = [dict(
            number=number, title=PRIVATE, merge_commit_sha=pin, created_at=at(opened), merged_at=at(merged),
            base=dict(ref="main"))]

    def refs(self, key, part, number, *names):
        prefix = f"tags/factory-task/{key}/{part}/"
        self.data[f"git/matching-refs/{prefix}"] = [
            dict(ref=f"refs/{prefix}{name}", object=dict(type="commit", sha=sha(number))) for name in names]

    def issue(self, key, part, number, issue, created):
        self.refs(key, part, number, "claim", f"issue-{issue}-{issue}0")
        self.data[f"issues/{issue}"] = dict(
            number=issue, id=issue * 10, state="open", title=PRIVATE, body=PRIVATE, created_at=at(created),
            user=dict(login=spec_issues.BOT_LOGIN, type="Bot"))
        return self.pulls(key, part)

    def pulls(self, key, part, *pulls):
        return self.data.setdefault(
            f"pulls?state=all&head={s.OWNER}:task/{key}/{part}&per_page=100", list(pulls))

    def runs(self, commit, *runs):
        self.data[f"actions/runs?head_sha={sha(commit)}&per_page=100"] = {"workflow_runs": [
            dict(id=number, path=f".github/workflows/{name}", head_branch="main", status=status, run_attempt=2,
                 updated_at=at("11:55"), conclusion="failure", name=PRIVATE) for number, name, status, _ in runs]}
        for number, _, _, ends in runs:
            self.data[f"actions/runs/{number}/attempts/2/jobs?per_page=100"] = {
                "jobs": [dict(name=PRIVATE, completed_at=end and at(end)) for end in ends]}
        return self.data[f"actions/runs?head_sha={sha(commit)}&per_page=100"]["workflow_runs"]


def pull(key, number, opened, merged=None, part="T01", **changes):
    body = f"{PRIVATE}\n\nCloses #{dict([(A, 11), (B, 12)])[key]}"
    return dict(dict(number=number, title=PRIVATE, body=body, user=dict(login=PRIVATE), created_at=at(opened),
                     merged_at=merged and at(merged), merge_commit_sha=sha(number), base=dict(ref="main"),
                     head=dict(ref=f"task/{key}/{part}", repo=dict(full_name=s.FACTORY_REPO))), **changes)


@pytest.fixture
def github(monkeypatch):
    fake = GitHub()
    for module in (s, activity, spec_issues):
        monkeypatch.setattr(module, "api", fake.api)
    monkeypatch.setattr(s, "api_list", fake.api_list)
    fake.spec(A, 1, "10:00", "10:05")
    fake.issue(A, "T01", 1, 11, "10:06").append(pull(A, 21, "10:30", "11:10"))
    fake.runs(21, (31, "release.yml", "completed", ["11:15", "11:20"]), (32, "build.yml", "completed", ["11:50"]))
    fake.spec(B, 2, "10:00", "10:03")
    fake.issue(B, "T01", 2, 12, "10:04").append(pull(B, 22, "11:04"))
    fake.data[f"commits?path=specs/{MISSING}.md&sha=main&per_page=2"] = []
    return fake


def rows(text, heading):
    """Return the table under a heading as {step: other cells}."""
    section = text.split(f"## {heading}\n")[1].split("\n## ")[0]
    table = [line.strip("| ").split(" | ") for line in section.splitlines() if line.startswith("| ")]
    return {cells[0]: cells[1:] for cells in table[2:]}


def test_finished_change_shows_every_step_and_the_longest(github):
    text = s.report([A], NOW)
    table = rows(text, f"{A} / T01")
    assert list(table) == list(s.STEPS)
    assert [cells[-1] for cells in table.values()] == ["5 min", "1 min", "24 min", "40 min", "10 min"]
    assert table["Code review"][:2] == ["2026-01-01 10:30:00", "2026-01-01 11:10:00"]
    assert "Longest finished step: Code review (40 min)" in text
    for link in ("issues/11", "pull/1", "pull/21", "actions/runs/31"):
        assert f"({s.URL}/{link})" in text
    assert "runs/32" not in text and "Totals" not in text and PRIVATE not in text


def test_open_pr_is_unfinished_and_release_not_started(github):
    text = s.report([B], NOW)
    table = rows(text, f"{B} / T01")
    assert table["Code review"] == ["2026-01-01 11:04:00", "Unfinished", "56 min so far"]
    assert table["Release"] == ["-", "-", "Not started"]
    assert "Longest finished step: Coding (60 min)" in text


def test_totals_count_only_finished_steps_longest_first(github):
    assert list(rows(s.report([A, B], NOW), "Totals of finished steps").items()) == [
        ("Coding", ["84 min", "2"]), ("Code review", ["40 min", "1"]), ("Release", ["10 min", "1"]),
        ("Spec review", ["8 min", "2"]), ("Issue creation", ["2 min", "2"])]


def test_tasks_of_one_spec_share_its_review_in_the_totals(github):
    github.spec(A, 1, "10:00", "10:05", TWO_TASKS)
    github.issue(A, "T02", 1, 13, "10:07")
    text = s.report([A], NOW)
    assert rows(text, f"{A} / T02")["Coding"][1:] == ["Unfinished", "113 min so far"]
    table = rows(text, "Totals of finished steps")
    assert table["Spec review"] == ["5 min", "1"] and table["Issue creation"] == ["3 min", "2"]


@pytest.mark.parametrize("problem", [
    "unmerged", "other revision", "changed revision", "other Issue", "no claim", "Closes #13",
    "Closes #12, fixes #13", "<!-- Closes #12 -->", None, "no spec PR"])
def test_unconfirmed_spec_has_no_times_and_does_not_stop_the_others(github, monkeypatch, problem):
    key = MISSING if problem == "unmerged" else B
    refs = github.data[f"git/matching-refs/tags/factory-task/{B}/T01/"]
    if problem == "other revision":
        refs[1]["object"]["sha"] = sha(9)
    elif problem == "changed revision":
        linked = s.linked_task
        monkeypatch.setattr(s, "linked_task", lambda *task: (sha(9), linked(*task)[1]) if task[0] == B else linked(*task))
    elif problem == "other Issue":
        github.data["issues/12"]["id"] = 7
    elif problem == "no claim":
        del refs[0]
    elif problem == "no spec PR":
        github.data[f"commits/{sha(2)}/pulls"] = []
    elif problem != "unmerged":
        github.pulls(B, "T01")[0]["body"] = problem
    text = s.report([key, A], NOW)
    assert text.startswith(f"## {key}\n\nNot confirmed\n\n## {A} / T01\n")
    assert "Totals" not in text and text.endswith("Code review (40 min)")


def test_issue_creation_is_unfinished_until_the_factory_records_it(github):
    github.refs(B, "T01", 2)
    table = rows(s.report([B], NOW), f"{B} / T01")
    assert table["Issue creation"] == ["2026-01-01 10:03:00", "Unfinished", "117 min so far"]
    assert [table[name][-1] for name in s.STEPS[2:]] == ["Not started"] * 3


@pytest.mark.parametrize("record", ["claim only", "unreadable tags", "unreadable Issue"])
def test_an_issue_that_cannot_be_read_leaves_only_the_spec_review(github, record):
    if record == "claim only":
        github.refs(B, "T01", 2, "claim")
    else:
        del github.data["issues/12" if record == "unreadable Issue" else f"git/matching-refs/tags/factory-task/{B}/T01/"]
    table = rows(s.report([B], NOW), f"{B} / T01")
    assert table["Spec review"][-1] == "3 min"
    assert [table[name][-1] for name in s.STEPS[1:]] == ["Unavailable"] * 4


def test_code_review_runs_from_the_first_pr_to_the_merged_one(github):
    pulls = github.pulls(B, "T01")
    renamed = dict(ref=f"task/{B}/T01", repo=dict(full_name=s.FACTORY_REPO.upper()))
    pulls[:] = [pull(B, 24, "11:20", "11:30"), pull(B, 23, "11:00", base=dict(ref="other"), head=renamed),
                pull(B, 25, "11:05", "11:10", base=dict(ref="other")),
                pull(B, 19, "10:10", head=dict(ref=f"task/{B}/T01", repo=dict(full_name="someone/fork"))),
                pull(B, 18, "10:09", head=dict(ref=f"task/{B}/T01", repo=None))]
    github.runs(24)
    text = s.report([B], NOW)
    table = rows(text, f"{B} / T01")
    assert table["Coding"][-1] == "56 min" and table["Code review"][-1] == "30 min"
    assert table["Release"] == ["2026-01-01 11:30:00", "-", "No release run found"]
    assert "pull/23)" in text and "pull/24)" in text and "pull/19)" not in text and "pull/18)" not in text


@pytest.mark.parametrize("status, ends, shown", [
    ("in_progress", [None], ["Unfinished", "50 min so far"]),
    ("completed", ["11:40"], ["2026-01-01 11:40:00", "30 min"]),
    ("completed", ["11:40", None], ["Unavailable", "Unavailable"]),
    ("completed", [], ["Unavailable", "Unavailable"]),
    (None, ["11:40"], ["Unavailable", "Unavailable"]),
])
def test_release_lasts_until_its_last_run_ends(github, status, ends, shown):
    github.runs(21, (31, "release.yml", "completed", ["11:20"]), (33, "release-agents.yml", status, ends))
    assert rows(s.report([A], NOW), f"{A} / T01")["Release"] == ["2026-01-01 11:10:00", *shown]


def test_release_counts_runs_from_any_branch(github):
    github.runs(21, (31, "release.yml", "completed", ["11:20"]))[0]["head_branch"] = "other"
    assert rows(s.report([A], NOW), f"{A} / T01")["Release"][-1] == "10 min"


@pytest.mark.parametrize("updated, shown", [("11:19", "10 min"), ("11:21", "Unavailable")])
@pytest.mark.parametrize("problem", ["no jobs", "unreadable jobs", "no attempt"])
def test_a_run_with_an_unknown_end_matters_only_if_it_could_be_last(github, problem, updated, shown):
    runs = github.runs(21, (31, "release.yml", "completed", ["11:20"]), (33, "release-agents.yml", "completed", []))
    runs[1]["updated_at"] = at(updated)
    if problem == "unreadable jobs":
        del github.data["actions/runs/33/attempts/2/jobs?per_page=100"]
    elif problem == "no attempt":
        del runs[1]["run_attempt"]
    text = s.report([A], NOW)
    assert rows(text, f"{A} / T01")["Release"][-1] == shown and "actions/runs/33)" in text


def test_unreadable_times_are_unavailable_and_left_out(github):
    github.data[f"commits/{sha(1)}/pulls"][0]["created_at"] = None
    del github.data[f"actions/runs?head_sha={sha(21)}&per_page=100"]
    del github.data[f"pulls?state=all&head={s.OWNER}:task/{B}/T01&per_page=100"]
    text = s.report([A, B], NOW)
    first, second = rows(text, f"{A} / T01"), rows(text, f"{B} / T01")
    assert first["Spec review"] == ["Unavailable", "2026-01-01 10:05:00", "Unavailable"]
    assert first["Release"] == ["2026-01-01 11:10:00", "Unavailable", "Unavailable"]
    assert [second[name][-1] for name in s.STEPS[2:]] == ["Unavailable"] * 3
    table = rows(text, "Totals of finished steps")
    assert table["Spec review"] == ["3 min", "1"] and table["Release"] == ["-", "0"]


@pytest.mark.parametrize("record", ["commits?path=specs/{}.md&sha=main&per_page=2", "contents/specs/{}.md?ref=" + sha(2)])
def test_a_spec_that_github_does_not_return_is_unavailable(github, record):
    del github.data[record.format(B)]
    text = s.report([B, A], NOW)
    assert [cells[-1] for cells in rows(text, B).values()] == ["Unavailable"] * 5 and "Not confirmed" not in text
    assert rows(text, f"{A} / T01")["Release"][-1] == "10 min"
    assert rows(text, "Totals of finished steps")["Spec review"] == ["5 min", "1"]


def test_a_missing_time_hides_only_the_steps_that_need_it(github):
    del github.data[f"commits/{sha(1)}/pulls"][0]["created_at"]
    del github.pulls(A, "T01")[0]["created_at"]
    table = rows(s.report([A], NOW), f"{A} / T01")
    assert [cells[-1] for cells in table.values()] == ["Unavailable", "1 min", "Unavailable", "Unavailable", "10 min"]


def test_an_end_before_its_start_is_unavailable(github):
    github.data["issues/11"]["created_at"] = at("10:01")
    assert rows(s.report([A], NOW), f"{A} / T01")["Issue creation"][-1] == "Unavailable"
    # A slow clock on this machine can put the start of an open step in the future.
    early = s.moment("2026-01-01T11:00:00Z")
    assert rows(s.report([B], early), f"{B} / T01")["Code review"][1:] == ["Unfinished", "Unavailable"]


def test_equal_longest_steps_are_all_named(github):
    github.pulls(A, "T01")[0]["created_at"] = at("10:38")
    assert "Longest finished step: Coding, Code review (32 min)" in s.report([A], NOW)


def test_command_accepts_only_spec_names_and_names_a_failed_sign_in(github, monkeypatch, capsys):
    monkeypatch.setenv("GH_REPO", s.FACTORY_REPO)
    monkeypatch.delenv("GH_HOST", raising=False)
    for args in ([], ["SPEC-1"], [A, "--apply"]):
        monkeypatch.setattr(sys, "argv", ["step_times.py", *args])
        with pytest.raises(SystemExit, match="Usage"):
            s.main()
    monkeypatch.setattr(sys, "argv", ["step_times.py", A, A])
    with pytest.raises(SystemExit, match="signed in"):
        s.main()
    github.data["git/ref/heads/main"] = {}
    s.main()
    assert capsys.readouterr().out.count(f"## {A}") == 1
    monkeypatch.setenv("GH_REPO", "someone/else")
    with pytest.raises(SystemExit, match="GH_REPO"):
        s.main()
