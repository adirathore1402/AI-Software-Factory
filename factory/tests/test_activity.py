import base64
import json
import subprocess

import pytest

import activity as a
import product_request as product
import spec_issues
from checks import Problem


@pytest.fixture
def work(monkeypatch):
    monkeypatch.setenv("GH_REPO", a.FACTORY_REPO)
    branch = "task/SPEC-036-r1/T01"
    owner = dict(login=a.FACTORY_REPO.split("/")[0], type="User")
    pr = dict(number=21, head=dict(ref=branch, repo=dict(full_name=a.FACTORY_REPO), sha="A"),
              base=dict(ref="main"), user=owner, body="Closes #20\nImplementation: Chat-assisted\nHiddenGoal",
              state="open", merged=False)
    records = {"pulls/21": pr, "pulls": [], "issues/20": {"state": "open"},
               "issues/21/comments": [dict(body="Approval bot: approved PrivateTrace")],
               "commits/A/check-runs": [], "commits/A/statuses": [],
               "actions/runs": [], "git/matching-refs/tags/factory-policy/M": []}
    prefix = f"tags/factory-task/{branch.removeprefix('task/')}/"
    records["git/ref/" + prefix + "claim"] = dict(object=dict(sha="abc"))
    records["git/matching-refs/" + prefix] = [
        dict(ref="refs/" + prefix + name, object=dict(sha="abc")) for name in ("claim", "issue-20-42")]
    records["issues/20"].update(id=42, number=20, user=dict(login=a.BOT_LOGIN), body="HiddenGoal")
    records["contents/specs/SPEC-036-r1.md?ref=abc"] = dict(encoding="base64", content=base64.b64encode(
        b"# SPEC-036-r1\n\n## Product ask\n\nHiddenGoal\n\n## Acceptance criteria\n\n- Show the report.").decode())
    monkeypatch.setattr(spec_issues, "api", records.__getitem__)
    monkeypatch.setattr(a, "api", records.__getitem__)
    records["closing"] = [dict(url=f"{a.URL}/issues/20")]

    def gh(args, **kwargs):
        assert args == ["gh", "pr", "view", "21", "--repo", a.FACTORY_REPO, "--json",
                        "headRefOid,closingIssuesReferences"]
        return subprocess.CompletedProcess(args, 0, json.dumps({
            "headRefOid": pr["head"]["sha"], "closingIssuesReferences": records["closing"]}))

    monkeypatch.setattr(a.subprocess, "run", gh)
    def read_list(path, key=None):
        assert key in (None, "check_runs", "workflow_runs")
        return records[path.partition("?")[0]]

    monkeypatch.setattr(a, "api_list", read_list)
    return branch, pr, records


def test_preview_tracks_only_verified_head_and_does_not_copy_prose(work):
    branch, pr, data = work
    issue, report = a.preview(branch)
    assert issue == 20 and "/blob/abc/specs/SPEC-036-r1.md" in report and "Waiting for a PR" in report
    assert "/issues/20" in report and "HiddenGoal" not in report
    data["pulls"].append(pr)
    with pytest.raises(SystemExit, match="existing PR"):
        a.preview(branch)
    job = dict(id=1, name="test", head_sha="A", status="completed", conclusion="failure",
               app=dict(slug="github-actions"), details_url=a.URL + "/actions/runs/12/job/1", output="PrivateTrace")
    data["commits/A/check-runs"].append(job)
    data["actions/runs/12"] = dict(head_sha="A", path=".github/workflows/build.yml")
    data["actions/runs/14"] = dict(head_sha="A", path=".github/workflows/approve.yml")
    assert "Make corrections" in a.preview(branch, 21)[1]
    job.update(conclusion="cancelled")
    assert "Investigate" in a.preview(branch, 21)[1]
    job.update(conclusion="success")
    status = dict(context="Approval bot", state="success", creator=dict(login=a.BOT_LOGIN),
                  target_url=a.URL + "/actions/runs/14")
    data["commits/A/statuses"].append(status)
    body = a.preview(branch, 21)[1]
    assert all(s in body for s in ("#20", "#21", "owner", "Chat-assisted (reported)", "/runs/12", "/runs/14",
                                    "approved", "passed", "Await remaining"))
    assert "HiddenGoal" not in body and "PrivateTrace" not in body
    data["actions/runs/14"]["head_sha"] = "old"
    mismatch = a.preview(branch, 21)[1]
    assert "/runs/14" not in mismatch and "Investigate" in mismatch and "approved" in mismatch
    data["actions/runs/14"]["head_sha"] = "A"
    pr["body"] = "Closes #20"
    assert "Implementation: unknown" in a.preview(branch, 21)[1]
    jobs = data["commits/A/check-runs"]
    jobs.append(dict(job, id=2, conclusion="failure", details_url=a.URL + "/actions/runs/12/job/2"))
    assert "Make corrections" in a.preview(branch, 21)[1]
    jobs.pop()
    data["commits/A/statuses"].insert(0, dict(status, creator={"login": "other"}))
    assert "Investigate" in a.preview(branch, 21)[1]
    data["commits/A/statuses"].pop(0)
    data["commits/A/statuses"].append(dict(status, state="failure"))
    assert "Make corrections" in a.preview(branch, 21)[1]
    pr["head"]["sha"] = "B"
    pr.update(body="Closes #20\nApproved", user=dict(type="User", login="SampleAuthor"))
    data["commits/B/check-runs"], data["commits/B/statuses"] = [], []
    body = a.preview(branch, 21)[1]
    assert "contributor" in body and "SampleAuthor" not in body and "Implementation: unknown" in body
    assert body.count("pending") == 2 and "Wait for checks" in body and "/runs/" not in body
    assert "approved" not in body.lower() and "PrivateTrace" not in body
    pr["body"] = "Closes #22"
    with pytest.raises(SystemExit):
        a.preview(branch, 21)
    pr["body"] = "```\nCloses #20\n```"
    with pytest.raises(SystemExit, match="visible"):
        a.preview(branch, 21)
    with pytest.raises(SystemExit):
        a.preview("unrelated", 21)


def test_only_visible_directives_count_regardless_of_position(work):
    branch, pr, data = work
    data["commits/A/statuses"] = [dict(context="Approval bot", creator=dict(login=a.BOT_LOGIN), state="success")]
    pr["body"] = "Summary\n\nCloses #20\n\n```\nImplementation: Chat-assisted\n```\n> Implementation: Chat-assisted"
    report = a.preview(branch, 21)[1]
    assert "approved" in report and "Implementation: unknown" in report
    pr["body"] = "Closes #20\n\n# Implementation: Chat-assisted"
    assert "Implementation: unknown" in a.preview(branch, 21)[1]
    for extra in ("Fixes #22", "Resolves: other/repo#22", f"Fixes {a.URL}/issues/22"):
        pr["body"] = f"Closes #20\n{extra}"
        with pytest.raises(SystemExit, match="Conflicting"):
            a.preview(branch, 21)
    pr["body"] = "> Closes #20"
    with pytest.raises(SystemExit, match="visible"):
        a.preview(branch, 21)
    pr["body"] = "[Closes #20](https://example.org/issues/22)"
    with pytest.raises(SystemExit, match="visible"):
        a.preview(branch, 21)
    pr["body"] = "This is not a directive: Closes #20"
    with pytest.raises(SystemExit, match="visible"):
        a.preview(branch, 21)


def test_visible_link_must_agree_with_github_closing_records(work):
    branch, _, data = work
    for links in ([], [dict(url="https://github.com/other/repo/issues/20")],
                  [dict(url=f"{a.URL}/issues/20"), dict(url=f"{a.URL}/issues/22")]):
        data["closing"] = links
        with pytest.raises(SystemExit, match="GitHub closing"):
            a.preview(branch, 21)


def test_missing_workflow_records_keep_independent_status(work, monkeypatch):
    branch, _, data = work
    data["commits/A/check-runs"] = [
        dict(id=1, name="test", app=None, head_sha="A"),
        dict(id=2, name="test", app=dict(slug="github-actions"), head_sha="A",
             details_url=a.URL + "/actions/runs/11/job/2", status="completed", conclusion="success")]
    data["commits/A/statuses"] = [dict(context="Approval bot", creator=dict(login=a.BOT_LOGIN),
                                      state="success", target_url=a.URL + "/actions/runs/12")]

    def lookup(path):
        if path.startswith("actions/runs/"):
            raise subprocess.CalledProcessError(1, "gh")
        return data[path]

    monkeypatch.setattr(a, "api", lookup)
    report = a.preview(branch, 21)[1]
    assert report.count("/commit/A/checks") == 2 and "approved" in report
    assert "Wait for checks" in report and "Build evidence unavailable" in report and "passed" not in report


def test_unavailable_newer_job_does_not_hide_confirmed_failure(work, monkeypatch):
    branch, _, data = work
    job = dict(id=1, name="test", head_sha="A", status="completed", conclusion="failure",
               app=dict(slug="github-actions"), details_url=a.URL + "/actions/runs/12/job/1")
    data["commits/A/check-runs"] = [job, dict(job, id=2, conclusion="success",
                                            details_url=a.URL + "/actions/runs/13/job/2")]
    data["actions/runs/12"] = dict(head_sha="A", path=".github/workflows/build.yml")

    def lookup(path):
        if path == "actions/runs/13":
            raise subprocess.CalledProcessError(1, "gh")
        return data[path]

    monkeypatch.setattr(a, "api", lookup)
    report = a.preview(branch, 21)[1]
    assert "/runs/12/job/1): failed" in report and "Make corrections" in report
    assert "/runs/13/" not in report and "unavailable" in report


def test_manual_approval_uses_the_reviewed_status_not_the_dispatch_checkout(work):
    branch, _, data = work
    data["commits/A/check-runs"] = [dict(id=1, name="test", app=dict(slug="github-actions"), head_sha="A",
        status="completed", conclusion="success", details_url=a.URL + "/actions/runs/11/job/1")]
    data["actions/runs/11"] = dict(head_sha="A", path=".github/workflows/build.yml")
    data["commits/A/statuses"] = [dict(context="Approval bot", creator=dict(login=a.BOT_LOGIN),
                                      sha="A", state="success", target_url=a.URL + "/actions/runs/12")]
    data["actions/runs/12"] = dict(head_sha="main-tip", head_branch="main", event="workflow_dispatch",
                                  path=".github/workflows/approve.yml")
    report = a.preview(branch, 21)[1]
    assert "/runs/12): approved" in report and "Await remaining" in report
    data["actions/runs/12"]["path"] = ".github/workflows/unrelated.yml"
    report = a.preview(branch, 21)[1]
    assert "/runs/12" not in report and "Investigate" in report


def test_pending_review_left_by_a_finished_run_is_not_live(work):
    branch, _, data = work
    status = dict(context="Approval bot", creator=dict(login=a.BOT_LOGIN), state="pending",
                  target_url=a.URL + "/actions/runs/12")
    data["commits/A/statuses"] = [status]
    run = dict(head_sha="A", path=".github/workflows/approve.yml", status="in_progress")
    data["actions/runs/12"] = run
    assert "Wait for checks" in a.preview(branch, 21)[1]
    run.update(status="completed", conclusion="cancelled")
    report = a.preview(branch, 21)[1]
    assert "/runs/12): interrupted" in report and "Investigate" in report
    data["commits/A/statuses"].append(dict(status, state="failure"))
    assert "Make corrections" in a.preview(branch, 21)[1]


def test_unavailable_check_lists_do_not_hide_merge_or_release(work, monkeypatch):
    branch, pr, data = work
    pr.update(merged=True, merged_by=pr["user"], merge_commit_sha="M")
    data["actions/runs"] = [dict(head_sha="M", head_branch="main", status="completed", conclusion="failure",
                                id=44, event="workflow_dispatch", path=".github/workflows/release.yml")]
    read = a.api_list

    def lookup(path, *args):
        if path.startswith("commits/"):
            raise subprocess.CalledProcessError(1, "gh")
        return read(path, *args)

    monkeypatch.setattr(a, "api_list", lookup)
    report = a.preview(branch, 21)[1]
    assert "Build evidence unavailable" in report and "Approval evidence unavailable" in report
    assert "by: owner" in report and "/runs/44): failed" in report and "Investigate" in report


def test_refuse_fork_missing_task_record_and_closed_waiting_state(work):
    branch, pr, data = work
    pr["head"]["repo"] = {"full_name": "other/repo"}
    with pytest.raises(SystemExit, match="Wrong PR"):
        a.preview(branch, 21)
    data["issues/20"]["state"] = "closed"
    with pytest.raises(SystemExit, match="closed"):
        a.preview(branch)
    pr["head"]["repo"] = {"full_name": a.FACTORY_REPO}
    data["issues/20"]["id"] = 43
    with pytest.raises(SystemExit, match="identity"):
        a.preview(branch, 21)
    data["git/matching-refs/tags/factory-task/SPEC-036-r1/T01/"].pop()
    with pytest.raises(SystemExit, match="Inconsistent task records"):
        a.preview(branch)


def test_tagged_task_must_exist_in_the_pinned_spec(work):
    branch, pr, data = work
    other = branch.replace("T01", "T02")
    pr["head"]["ref"] = other
    prefix = "tags/factory-task/SPEC-036-r1/T02/"
    data["git/ref/" + prefix + "claim"] = dict(object=dict(sha="abc"))
    data["git/matching-refs/" + prefix] = [
        dict(ref="refs/" + prefix + name, object=dict(sha="abc")) for name in ("claim", "issue-20-42")]
    with pytest.raises(SystemExit, match="not assigned"):
        a.preview(other, 21)


def test_missing_or_deleted_identities_do_not_invent_roles(work):
    branch, pr, data = work
    pr.update(user=dict(type="User", login="ghost"), merged=True, merged_by=dict(type="Bot"), merge_commit_sha="M")
    body = a.preview(branch, 21)[1]
    assert "Opened by: unknown" in body and "/commit/M) by: unknown" in body
    pr.update(user=dict(type="User", login=a.FACTORY_REPO.split("/")[0].upper()))
    assert "Opened by: owner" in a.preview(branch, 21)[1]


def test_rerun_keeps_the_failed_exact_merge_attempt(work):
    branch, pr, data = work
    pr.update(merged=True, merged_by=pr["user"], merge_commit_sha="M")
    run = dict(head_sha="M", head_branch="main", status="completed", conclusion="success",
               run_attempt=2, id=44, event="workflow_dispatch", path=".github/workflows/release.yml")
    data["actions/runs"] = [run]
    previous = dict(run, run_attempt=1, conclusion="failure")
    data["actions/runs/44/attempts/1"] = previous
    body = a.preview(branch, 21)[1]
    assert "/runs/44/attempts/1): failed" in body and "/runs/44/attempts/2): passed" in body
    assert "Investigate" in body
    previous["head_sha"] = "N"
    body = a.preview(branch, 21)[1]
    assert "/attempts/1" not in body and "attempt evidence unavailable" in body


def test_old_build_and_status_not_reused_for_another_head(work):
    branch, pr, data = work
    job = dict(id=1, name="test", head_sha="A", status="completed", conclusion="success",
               app=dict(slug="github-actions"), details_url=a.URL + "/actions/runs/12/job/1")
    data["commits/A/check-runs"] = [job]
    data["actions/runs/12"] = dict(head_sha="A", path=".github/workflows/build.yml")
    data["commits/A/statuses"] = [dict(context="Approval bot", creator=dict(login=a.BOT_LOGIN),
                                       sha="A", state="success")]
    assert "Await remaining" in a.preview(branch, 21)[1]
    pr["head"]["sha"] = "B"
    data["commits/B/check-runs"] = [job]
    data["commits/B/statuses"] = data["commits/A/statuses"]
    body = a.preview(branch, 21)[1]
    assert body.count("/commit/B/checks): pending") == 2 and "Wait for checks" in body
    job.update(head_sha="B")
    body = a.preview(branch, 21)[1]
    assert "Investigate" in body and "/runs/12" not in body and "unavailable" not in body


def test_conflicting_build_runs_are_distinct_from_a_rerun(work):
    branch, _, data = work
    job = dict(id=1, name="test", head_sha="A", status="completed", conclusion="failure",
               app=dict(slug="github-actions"), details_url=a.URL + "/actions/runs/12/job/1")
    newer = dict(job, id=2, conclusion="success", details_url=a.URL + "/actions/runs/13/job/2")
    data["commits/A/check-runs"] = [job, newer]
    data["actions/runs/12"] = data["actions/runs/13"] = dict(head_sha="A", path=".github/workflows/build.yml")
    data["commits/A/statuses"] = [dict(context="Approval bot", creator=dict(login=a.BOT_LOGIN), state="success")]
    report = a.preview(branch, 21)[1]
    assert "/runs/13/job/2): passed" in report and "Investigate" in report
    newer["details_url"] = a.URL + "/actions/runs/12/job/2"
    assert "Await remaining" in a.preview(branch, 21)[1]


def test_release_evidence_never_crosses_merges_or_implies_known_policy(work, monkeypatch):
    branch, pr, data = work
    bot = dict(type="Bot", login=a.BOT_LOGIN)
    owner = pr["user"]
    pr.update(merged=True, merged_by=bot, merge_commit_sha="M")
    data["contents/factory.toml?ref=M"] = dict(encoding="base64", content=base64.b64encode(
        b'source="product/src"\ntests="product/tests"\n[releases]\n"release.yml" = ["product/"]\n"publish.yml" = ["docs/"]').decode())
    run = dict(head_sha="M", head_branch="main", status="completed", conclusion="failure",
               id=44, event="workflow_dispatch", path=".github/workflows/release.yml")
    data["actions/runs"] = [run, dict(run, id=45, head_sha="N", conclusion="success")]
    body = a.preview(branch, 21)[1]
    assert "by: automation" in body and "requirements unknown" in body and "/runs/44): failed" in body
    assert "/runs/45" not in body and "No release required" not in body
    data["actions/runs"].append(dict(run, id=46, conclusion="success"))
    data["actions/runs"].append(dict(run, id=47, path=".github/workflows/publish.yml"))
    data["actions/runs"].append(dict(run, id=50, path=".github/workflows/old.yml"))
    body = a.preview(branch, 21)[1]
    assert "/runs/44): failed" in body and "/runs/46): passed" in body and "Investigate" in body
    assert "/runs/47): failed" in body
    assert "Unclassified" in body and "/runs/50): failed" in body and "old.yml" not in body
    pr.update(user=bot, merged_by=owner)
    data["actions/runs"] = []
    pr["changed_files"] = 1
    data["pulls/21/files"] = [dict(filename="README.md", status="renamed", previous_filename="product/foo.py")]
    assert "requirements unknown" in a.preview(branch, 21)[1]
    policy = "b" * 40
    data["git/matching-refs/tags/factory-policy/M"] = [
        dict(ref="refs/tags/factory-policy/M", object=dict(type="commit", sha=policy))]
    data[f"contents/factory.toml?ref={policy}"] = data["contents/factory.toml?ref=M"].copy()
    body = a.preview(branch, 21)[1]
    assert "Opened by: automation" in body and "by: owner" in body and "missing evidence" in body
    assert "Investigate missing release evidence" in body
    with monkeypatch.context() as patch:
        read = a.api_list

        def missing_runs(path, *args):
            if path.startswith("actions/runs?"):
                raise subprocess.CalledProcessError(1, "gh")
            return read(path, *args)

        patch.setattr(a, "api_list", missing_runs)
        body = a.preview(branch, 21)[1]
        assert "by: owner" in body and "Release evidence unavailable" in body
        assert "release.yml: required" in body and "missing evidence" not in body
    data["pulls/21/files"] = [dict(filename="README.md", status="modified")]
    assert "No release required" in a.preview(branch, 21)[1]
    for pr["changed_files"] in (2, 3001, None):
        report = a.preview(branch, 21)[1]
        assert "requirements unknown" in report and "No release required" not in report
    pr["changed_files"] = 1
    pr.update(user=None, merged_by=dict(type="User", login="SampleAuthor"))
    body = a.preview(branch, 21)[1]
    assert "Opened by: unknown" in body and "by: contributor" in body and "SampleAuthor" not in body
    pr.update(user=dict(type="User", login="SampleAuthor"), merged_by=None)
    body = a.preview(branch, 21)[1]
    assert "Opened by: contributor" in body and "by: unknown" in body and "SampleAuthor" not in body
    assert "No release required" in body
    pr["merged_by"] = owner
    config = data[f"contents/factory.toml?ref={policy}"]
    config["content"] = base64.b64encode(b'broken =').decode()
    data["actions/runs"].extend([run, dict(run, id=48, path=".github/workflows/publish.yml")])
    body = a.preview(branch, 21)[1]
    assert "requirements unknown" in body and "/runs/44): failed" in body and "/runs/48): failed" in body
    config["content"] = base64.b64encode(b'source="product/src"\ntests="product/tests"').decode()
    data["actions/runs"] = []
    assert "No release required" in a.preview(branch, 21)[1]
    config.update(data["contents/factory.toml?ref=M"])
    data["actions/runs"].append(dict(run, id=49, path=".github/workflows/publish.yml"))

    def unavailable(path, *args):
        if path.startswith("pulls/21/files"):
            raise subprocess.CalledProcessError(1, "gh")
        return read(path, *args)

    monkeypatch.setattr(a, "api_list", unavailable)
    body = a.preview(branch, 21)[1]
    assert "requirements unknown" in body and "/runs/49): failed" in body
    assert "Wait for checks" not in body


def test_verified_closed_product_is_reportable_but_never_authorized(work, monkeypatch):
    _, pr, data = work
    original = "a" * 40
    branch = "agent/issue-20"
    pr["head"].update(ref=branch, sha=original)
    pr.update(user=dict(type="Bot", login=a.BOT_LOGIN),
              body="## What and why\n\nCloses #20. Built by the factory from that issue.")
    issue = dict(id=25, number=20, state="closed", title="Private", body="HiddenGoal", user=dict(id=7))
    data["issues/20"] = issue
    data["git/ref/tags/factory-request/issue-20"] = dict(object=dict(type="commit", sha=original))
    data[f"git/commits/{original}"] = dict(message="Factory-request: " + product.fingerprint(issue))
    data[f"compare/{original}...A"] = dict(status="ahead", merge_base_commit=dict(sha=original))
    data[f"commits/{original}/check-runs"], data[f"commits/{original}/statuses"] = [], []
    monkeypatch.setattr(product, "api", data.__getitem__)
    body = a.preview(branch, 21)[1]
    assert "factory Developer" in body and "later edits" not in body and "HiddenGoal" not in body
    assert "Opened by: automation" in body and "/issues/20" in body and "/pull/21" in body
    assert f"/commit/{original}" in body
    with pytest.raises(Problem):
        product.verified_issue(branch, pr["body"], original)
    pr["head"]["sha"] = "A"
    body = a.preview(branch, 21)[1]
    assert "later edits unknown" in body and "factory Developer (original proposal)" in body
    data[f"compare/{original}...A"]["status"] = "diverged"
    with pytest.raises(Problem, match="descend"):
        a.preview(branch, 21)
    data[f"compare/{original}...A"]["status"] = "ahead"
    issue["body"] = "Changed"
    with pytest.raises(Problem):
        a.preview(branch, 21)
    pr["body"] = "Closes #22"
    with pytest.raises(Problem, match="Closes #20"):
        a.preview(branch, 21)
    pr["body"] = "Closes #20"

    def missing(path):
        assert path == "git/ref/tags/factory-request/issue-20"
        raise subprocess.CalledProcessError(1, "gh")

    monkeypatch.setattr(product, "api", missing)
    with pytest.raises(subprocess.CalledProcessError):
        a.preview(branch, 21)


def test_check_origin_and_precedence(work):
    branch, _, data = work
    job = dict(id=1, name="test", head_sha="A", status="completed", conclusion="success",
               app=dict(slug="github-actions"), details_url=a.URL + "/actions/runs/12/job/1")
    data["commits/A/check-runs"].append(job)
    data["actions/runs/12"] = dict(head_sha="A", path=".github/workflows/unrelated.yml")
    data["commits/A/statuses"].append(dict(context="Approval bot", state="success", creator=dict(login="other")))
    body = a.preview(branch, 21)[1]
    assert "Investigate" in body and "passed" not in body and "approved" not in body
    data["actions/runs/12"]["path"] = ".github/workflows/build.yml"
    job.update(conclusion="failure")
    assert "Make corrections" in a.preview(branch, 21)[1]
    data["commits/A/statuses"] = [dict(context="Approval bot", creator=dict(login=a.BOT_LOGIN), state="success")]
    assert "Make corrections" in a.preview(branch, 21)[1]
    job.update(conclusion="success")
    data["commits/A/check-runs"].append(dict(job, id=2, details_url=a.URL + "/actions/runs/15/job/2"))
    data["actions/runs/15"] = dict(head_sha="A", path=".github/workflows/other.yml")
    report = a.preview(branch, 21)[1]
    assert "Await remaining" in report and "/runs/12/" in report and "/runs/15/" not in report
    data["actions/runs/15"] = dict(head_sha="older", path=".github/workflows/build.yml")
    assert "Investigate" in a.preview(branch, 21)[1]
    data["commits/A/check-runs"].pop()
    data["commits/A/statuses"][0]["state"] = "error"
    assert "Investigate" in a.preview(branch, 21)[1]
