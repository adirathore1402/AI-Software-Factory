import base64
from types import SimpleNamespace

import pytest

import activity as a
import product_request as product
import review_pr


@pytest.fixture
def work(monkeypatch):
    branch = "task/SPEC-032-r1/T01"
    pr = dict(number=21, head=dict(ref=branch, repo=dict(full_name=a.FACTORY_REPO), sha="A"),
              base=dict(ref="main"), user=dict(type="User", login=a.FACTORY_REPO.split("/")[0]),
              body="Closes #20\nImplementation: Chat-assisted\nHiddenGoal", state="open", merged=False)
    data = {"pulls": [], "commits/A/check-runs": [], "commits/A/statuses": [],
            "issues/20/comments": [], "issues/21/comments": [], "writes": []}
    monkeypatch.setattr(a, "tracked", lambda *_: ("abc", 20))
    monkeypatch.setattr(a, "api_list", lambda path, *args: data[path.split("?")[0]])

    def api(path, *args):
        if path == "contents/factory.toml?ref=M":
            return dict(encoding="base64", content=base64.b64encode(b'[releases]\n"release.yml"=["product/"]'))
        if path.startswith("actions/runs/"):
            return data[path]
        if path == "pulls/21":
            return pr
        if path == "pulls/22":
            return data["pulls"][1]
        assert path in ("issues/20/comments", "issues/21/comments", "issues/22/comments",
                        "issues/comments/20", "issues/comments/21", "issues/comments/22")
        body = args[-1].removeprefix("body=")
        data["writes"].append((path, body))
        if args[1] == "POST":
            data[path].append(dict(id=int(path.split("/")[1]), user=dict(login=a.BOT_LOGIN), body=body))
            return data[path][-1]
        else:
            number = path.split("/")[-1]
            data[f"issues/{number}/comments"][-1]["body"] = body

    monkeypatch.setattr(a, "api", api)
    return branch, pr, data


def test_both_pages_follow_current_head_and_restore_missing_reports(work, monkeypatch):
    branch, pr, data = work
    issue, pull = data["issues/20/comments"], data["issues/21/comments"]
    a.refresh(branch)
    assert "SPEC-032-r1" in issue[0]["body"] and "Waiting for a PR" in issue[0]["body"]
    data["pulls"].append(pr)
    pull.append(dict(user=dict(login="SampleAuthor"), body=a.MARK + "\nApproved"))

    def expect(*parts):
        a.refresh(branch)
        assert len(issue) == 1 and len(pull) == 2 and pull[0]["body"].endswith("Approved")
        body = issue[0]["body"]
        assert body == pull[-1]["body"] and all(part in body for part in parts)
        assert all(text not in body for text in ("HiddenGoal", "PrivateTrace", "SampleAuthor"))
        return body

    expect("#20", "#21", "Opened by: owner", "Chat-assisted (reported)", "pending", "Wait for checks")
    job = dict(id=1, app=dict(slug="github-actions"), name="test", status="completed",
               head_sha="A", details_url=a.URL + "/actions/runs/1/job/1",
               conclusion="success", output="PrivateTrace")
    data["actions/runs/1"] = dict(head_sha="A", path=".github/workflows/build.yml")
    data["actions/runs/4"] = dict(head_sha="A", path=".github/workflows/other.yml")
    data["commits/A/check-runs"].append(dict(job, id=4, conclusion="failure",
                                            details_url=a.URL + "/actions/runs/4/job/4"))
    data["commits/A/check-runs"].append(job)
    expect("passed", "pending", "/runs/1", "/commit/A/checks", "another test check")
    data["commits/A/check-runs"].pop(0)
    bot = dict(context="Approval bot", creator=dict(login=a.BOT_LOGIN), state="success")
    data["commits/A/statuses"].append(bot)
    data["commits/A/statuses"].insert(0, dict(bot, creator=dict(login="other"), state="failure"))
    expect("passed", "approved", "gate blocked", "conflicting approval")
    data["commits/A/statuses"].pop(0)
    expect("passed", "approved", "Await merge")
    pr["head"]["sha"] = "B"
    pr["user"]["login"] = "SampleAuthor"
    pr["body"] = "Closes #20"
    data["commits/B/check-runs"], data["commits/B/statuses"] = [], []
    assert expect("Opened by: contributor", "Implementation: unknown", "/commit/B/checks").count("pending") == 2
    data["commits/B/statuses"].append(bot)
    data["actions/runs/2"] = dict(head_sha="B", path=".github/workflows/build.yml")
    job.update(head_sha="B", details_url=a.URL + "/actions/runs/2/job/1")
    data["commits/B/check-runs"].append(dict(job, conclusion="failure"))
    expect("failed", "approved", "corrections")
    monkeypatch.setattr(a, "changed_paths", lambda n: {"README.md"})
    pr.update(merged=True, merged_by=dict(type="Bot"), merge_commit_sha="M")
    expect("failed", "corrections", "No release required")
    pr.update(merged=False)
    data["commits/B/check-runs"].append(dict(job, id=2, details_url=a.URL + "/actions/runs/2/job/2"))
    data["commits/B/statuses"].append(dict(bot, state="failure"))
    expect("passed", "changes requested", "corrections")
    pr["head"]["sha"] = "A"
    job.update(head_sha="A", details_url=a.URL + "/actions/runs/1/job/1")
    pr.update(merged=True, merged_by=dict(type="Bot"), merge_commit_sha="M")
    monkeypatch.setattr(a, "changed_paths", lambda n: {"product/src/calculator.py"})
    run = dict(head_sha="A", head_branch="main", id=3, event="push", status="completed", conclusion="success")
    data["actions/workflows/release.yml/runs"] = [run]
    expect("by: automation", "Wait for release")
    run.update(head_sha="M", conclusion="failure")
    expect("Release failed", "/runs/3")
    run.update(conclusion="success")
    result = expect("Complete.", "/runs/3): passed")
    pull.pop()
    issue[0]["body"] = a.MARK + "\nstale"
    assert expect() == expect() == result


def test_forged_link_or_missing_record_cannot_publish(work, monkeypatch):
    branch, pr, data = work
    data["pulls"].append(pr)
    pr.update(body="Closes #30")
    with pytest.raises(SystemExit, match="Wrong task"):
        a.refresh(branch, 21)
    assert not data["issues/20/comments"] and not data["issues/21/comments"]
    a.refresh(branch)
    assert "Waiting for a correctly linked PR" in data["issues/20/comments"][0]["body"]
    assert not data["issues/21/comments"]
    data["issues/20/comments"].clear()
    monkeypatch.setattr(a, "tracked", lambda *_: a.require(False, "Missing tag"))
    with pytest.raises(SystemExit, match="Missing tag"):
        a.refresh(branch)
    assert not data["issues/20/comments"] and not data["issues/21/comments"]


def test_product_authorship_is_limited_to_original(work, monkeypatch):
    _, pr, data = work
    pr["head"]["ref"] = "agent/issue-20"
    pr.update(merged=True, merged_by=pr["user"], user=dict(type="Bot"), merge_commit_sha="M")
    data["pulls"].append(pr)
    monkeypatch.setattr(a, "changed_paths", lambda n: {"README.md"})
    original = "a" * 40
    issue = dict(id=123, number=20, user=dict(id=1), title="Example", body="", state="closed")
    records = {
        "issues/20": issue,
        "git/matching-refs/tags/factory-origin/20/123-1": [],
        f"compare/{original}...A": dict(status="ahead", merge_base_commit=dict(sha=original)),
        f"git/commits/{original}": dict(message="Factory-request: " + product.fingerprint(issue)),
    }
    monkeypatch.setattr(product, "api", records.__getitem__)
    with pytest.raises(KeyError, match="factory-request"):
        a.refresh(pr["head"]["ref"])
    records["git/ref/tags/factory-request/issue-20"] = dict(object=dict(type="commit", sha=original))
    pr.update(body="Closes #30")
    with pytest.raises(SystemExit, match="Wrong task link"):
        a.refresh(pr["head"]["ref"])
    assert not data["issues/20/comments"] and not data["issues/21/comments"]
    pr.update(body="Closes #20")
    records[f"compare/{original}...old"] = dict(status="diverged")
    data["pulls"].append(dict(pr, number=19, state="closed", head=dict(pr["head"], sha="old")))
    a.refresh(pr["head"]["ref"])
    for n in [20, 21]:
        text = data[f"issues/{n}/comments"][0]["body"]
        assert "factory Developer (original proposal); later edits unknown" in text
        assert "Opened by: automation" in text and "by: owner" in text
    origin = "tags/factory-origin/20/123-1"
    issue.update(title="Edited legacy request")
    read = a.api
    with monkeypatch.context() as legacy:
        legacy.setattr(a, "api", lambda path, *args: records[path] if path.startswith("git/ref/") else read(path, *args))
        with pytest.raises(SystemExit, match="No verified product PR"):
            a.refresh(pr["head"]["ref"], 21)
        assert all("Manual review required" in data[f"issues/{n}/comments"][0]["body"] for n in (20, 21))
        assert all("factory Developer" not in data[f"issues/{n}/comments"][0]["body"] for n in (20, 21))
    records[f"git/matching-refs/{origin}"] = [dict(ref="refs/" + origin, object=dict(type="commit", sha=original))]
    issue.update(title="Edited after merge", state="open")
    with pytest.raises(product.Problem, match="requirements changed"):
        product.verified_issue(pr["head"]["ref"], pr["body"], "A")
    pr.update(merged=False)
    data["commits/A/statuses"].append(dict(context="Approval bot", state="failure", creator=dict(login=a.BOT_LOGIN)))
    a.refresh(pr["head"]["ref"], 21)
    assert all("changes requested" in data[f"issues/{n}/comments"][0]["body"] for n in (20, 21))
    data["commits/A/statuses"].clear()
    pr.update(merged=True)
    monkeypatch.setattr(a, "changed_paths", lambda n: {"product/src/example.py"})
    data["actions/workflows/release.yml/runs"] = [dict(head_sha="M", head_branch="main", event="push",
        id=3, status="completed", conclusion="success")]
    pr["merged_at"] = "2026-01-02T00:00:00Z"
    a.refresh(pr["head"]["ref"], 21)
    a.refresh(pr["head"]["ref"], 21)
    assert all("/runs/3): passed" in data[f"issues/{n}/comments"][0]["body"] for n in (20, 21))


def test_handoff_replay_and_reused_branch(work, monkeypatch):
    branch, pr, data = work
    spec = SimpleNamespace(key="SPEC-032-r1", tasks=["T01"])
    monkeypatch.setattr(a, "approved_spec", {"17": (spec, "old") }.__getitem__)
    run = dict(path=".github/workflows/spec-issues.yml", display_title="Spec handoff PR 17",
               head_sha="advanced", head_branch="main", conclusion="success")
    assert a.branches(None, {"workflow_run": run}) == [(branch, 0)]
    run["conclusion"] = "failure"
    spec.tasks.append("T02")
    with monkeypatch.context() as m:
        m.setattr(a, "api", lambda path: [{"ref": path + "issue-20-99"}] if "T01" in path else [])
        assert a.branches(None, {"workflow_run": run}) == [(branch, 0)]
    a.refresh(branch)
    data["pulls"].extend([pr, dict(pr, number=22)])
    data["issues/22/comments"] = []
    assert a.branches("21", {}) == [(branch, 21)]
    data["commits/A/pulls"] = [pr, dict(pr, number=22, head=dict(pr["head"], sha="B"))]
    run.update(path=".github/workflows/build.yml", head_branch=branch, head_sha="A")
    assert a.branches(None, {"workflow_run": run}) == [(branch, 21)]
    a.refresh(branch, 21)
    assert "#21" in data["issues/21/comments"][0]["body"]
    assert "#22" in data["issues/20/comments"][0]["body"]
    data["pulls"][1]["state"] = "closed"
    a.refresh(branch, 22)
    assert data["issues/20/comments"][0]["body"] == data["issues/21/comments"][0]["body"]
    assert "Closed without merge" in data["issues/22/comments"][0]["body"]


def test_delayed_build_event_keeps_premerge_evidence_and_failed_release(work, monkeypatch):
    branch, pr, data = work
    pr.update(merged=True, merged_by=dict(type="Bot", login=a.BOT_LOGIN), merge_commit_sha="M",
              merged_at="2026-01-02T00:00:00Z", state="closed")
    data["pulls"].append(pr)
    data["commits/A/pulls"] = [pr]
    data["commits/A/statuses"].append(dict(context="Approval bot", state="success",
                                           creator=dict(login=a.BOT_LOGIN), created_at="2026-01-01T00:00:00Z"))
    data["commits/A/check-runs"].append(dict(id=1, app=dict(slug="github-actions"), name="test",
        details_url=a.URL + "/actions/runs/1/job/1", head_sha="A", status="completed",
        conclusion="success", completed_at="2026-01-01T00:10:00Z"))
    run = dict(head_sha="A", head_branch=branch, path=".github/workflows/build.yml")
    data["actions/runs/1"] = run
    data["actions/workflows/release.yml/runs"] = [dict(head_sha="M", head_branch="main", event="push",
        id=3, status="completed", conclusion="failure")]
    data["actions/workflows/release-agents.yml/runs"] = []
    read = a.api
    monkeypatch.setattr(a, "api", lambda path, *args: [] if path.startswith("git/") else read(path, *args))
    monkeypatch.setattr(a, "changed_paths", lambda n: {"README.md"})
    for target in a.branches(None, {"workflow_run": run}):
        a.refresh(*target)
    assert [path for path, _ in data["writes"]] == ["issues/20/comments", "issues/21/comments"]
    assert all("Release failed" in body and "[Merged]" in body for _, body in data["writes"])
    for n in (20, 21):
        text = data[f"issues/{n}/comments"][0]["body"]
        assert "Completed before merge: [Build passed]" in text and "Approval bot approved" in text
        assert "Release failed" in text and "/runs/3" in text and "requirements unknown" in text
    pr.update(merged_by=dict(type="User", login="SampleAuthor"))
    jobs = data["commits/A/check-runs"]
    jobs.append(dict(jobs[0], id=2, details_url=a.URL + "/actions/runs/1/job/2",
                     status="in_progress", completed_at=None, conclusion=None, started_at="2026-01-03T00:00:00Z"))
    a.refresh(branch, 21)
    assert "queue time unknown" in data["issues/20/comments"][0]["body"]
    jobs[-1].update(status="completed", completed_at="2026-01-03T00:02:00Z", conclusion="success")
    data["actions/workflows/release.yml/runs"][0]["conclusion"] = "success"
    monkeypatch.setattr(a, "changed_paths", lambda n: {"product/src/example.py"})
    a.refresh(branch, 21)
    for n in (20, 21):
        text = data[f"issues/{n}/comments"][0]["body"]
        assert "post-merge rerun" in text and "Completed before merge:" in text and "**Next:** Complete." in text
    jobs[-1]["conclusion"] = "failure"
    a.refresh(branch, 21)
    for n in (20, 21):
        text = data[f"issues/{n}/comments"][0]["body"]
        assert "follow-up corrections" in text and "/runs/3): passed" in text
    jobs.pop()
    data["commits/A/statuses"].insert(0, dict(data["commits/A/statuses"][0], state="failure"))
    a.refresh(branch, 21)
    assert "Completed before merge:" not in data["issues/20/comments"][0]["body"]


@pytest.mark.parametrize("finished,first", [
    ("2026-01-01T00:01:00Z", "Build passed; review pending"),
    ("2026-01-01T00:03:00Z", "Build pending; review approved"),
])
def test_delayed_automatic_refresh_preserves_order_on_both_pages(work, finished, first):
    branch, pr, data = work
    data["pulls"].append(pr)
    data["commits/A/pulls"] = [pr]
    data["commits/A/statuses"].append(dict(context="Approval bot", state="success",
        creator=dict(login=a.BOT_LOGIN), created_at="2026-01-01T00:02:00Z"))
    data["commits/A/check-runs"].append(dict(id=1, app=dict(slug="github-actions"), name="test",
        details_url=a.URL + "/actions/runs/1/job/1", head_sha="A", status="completed",
        conclusion="success", completed_at=finished))
    run = dict(head_sha="A", head_branch=branch, path=".github/workflows/build.yml")
    data["actions/runs/1"] = run
    for target in a.branches(None, {"workflow_run": run}):
        a.refresh(*target)
    for n in (20, 21):
        writes = [text for path, text in data["writes"] if str(n) in path]
        assert len(writes) == 1 and first in writes[0] and "Await merge" in writes[0]
        assert first + " → Build passed; review approved" in data[f"issues/{n}/comments"][0]["body"]
    a.refresh(branch, 21)
    assert len(data["writes"]) == 2


@pytest.mark.parametrize("result", ["cancelled", "skipped"])
def test_interrupted_checks_are_not_failures(work, result):
    _, pr, data = work
    data["actions/runs/1"] = dict(head_sha="A", path=".github/workflows/build.yml")
    job = dict(id=1, app=dict(slug="github-actions"), name="test", head_sha="A",
               details_url=a.URL + "/actions/runs/1/job/1", status="completed", conclusion=result)
    data["commits/A/check-runs"].append(job)
    assert a.checks("A")[0:3] == (result, "pending", "Investigate and rerun Build.")
    data["actions/workflows/release.yml/runs"] = [dict(job, head_branch="main", event="push")]
    assert a.release("release.yml", "A")[1] == result


def test_history_uses_concurrent_results_and_groups_ties(work):
    _, _, data = work
    data["actions/runs/1"] = dict(head_sha="A", path=".github/workflows/build.yml")
    job = dict(id=1, app=dict(slug="github-actions"), name="test", head_sha="A", completed_at="02",
               details_url=a.URL + "/actions/runs/1/job/1", status="completed", conclusion="success")
    reviews = [dict(state="success", created_at="03"), dict(state="success", created_at="01")]
    assert a.check_history("A", [job], reviews)[0] == "Build pending; review approved"
    assert a.check_history("A", [job], [dict(state="failure", created_at="02")]) == [
        "Build passed; review changes requested"]
    failed = dict(job, conclusion="failure", completed_at="01")
    retry = dict(job, id=2, details_url=a.URL + "/actions/runs/1/job/2")
    assert a.check_history("A", [failed, retry], reviews[:1]) == [
        "Build failed; review pending", "Build passed; review pending", "Build passed; review approved"]
    retry.update(started_at="02", completed_at="04")
    assert a.check_history("A", [failed, retry], reviews[:1]) == [
        "Build failed; review pending", "Build pending; review pending", "Build pending; review approved",
        "Build passed; review approved"]


def test_review_job_writes_open_state_before_merge_without_authorizing_it(work):
    import yaml
    path = a.Path(a.__file__).parents[1] / ".github" / "workflows" / "approve.yml"
    jobs = yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"]
    assert jobs["merge"]["needs"] == "review" and "needs.reviewed" not in jobs["merge"]["if"]
    assert "activity.py" in jobs["reviewed"]["steps"][-1]["run"]
    assert "merge" in jobs["merged"]["needs"] and "merged" not in jobs["merge"]["needs"]
    branch, pr, data = work
    data["pulls"].append(pr)
    data["commits/A/check-runs"].append(dict(id=1, app=dict(slug="github-actions"), name="test",
        details_url=a.URL + "/actions/runs/1/job/1", head_sha="A", status="completed", conclusion="success"))
    data["actions/runs/1"] = dict(head_sha="A", path=".github/workflows/build.yml")
    a.refresh(branch, 21)
    for n in (20, 21):
        assert "pending" in data[f"issues/{n}/comments"][0]["body"]
    data["commits/A/statuses"].append(dict(context="Approval bot", state="success", creator=dict(login=a.BOT_LOGIN)))
    a.refresh(branch, 21)
    for n in (20, 21):
        text = data[f"issues/{n}/comments"][0]["body"]
        assert "passed" in text and "approved" in text and "Merged" not in text


def test_missing_product_binding_leaves_existing_comment_untouched(work, monkeypatch):
    _, pr, data = work
    branch = pr["head"]["ref"] = "agent/issue-20"
    pr["body"] = "Closes #30"
    data["pulls"].append(pr)
    data["issues/20/comments"].append(dict(user=dict(login=a.BOT_LOGIN), body=a.MARK + "\nExisting"))
    monkeypatch.setattr(product, "api", {}.__getitem__)
    with pytest.raises(KeyError, match="factory-request"):
        a.refresh(branch, 21)
    assert data["issues/20/comments"][0]["body"] == a.MARK + "\nExisting"
    assert not data["issues/21/comments"]


def test_release_rules_pinned_to_merge(monkeypatch):
    tags = []
    def read(path):
        if path.startswith("git/matching-refs"):
            return tags
        if path.startswith("git/commits"):
            return dict(message="Factory-releases: hidden.yml")
        prefix = "old" if path.endswith("ref=M") else "new"
        text = f'[releases]\n"{prefix}.yml"=["src/"]'
        return dict(encoding="base64", content=base64.b64encode(text.encode()))
    monkeypatch.setattr(a, "api", read)
    assert list(a.historical_releases("M", {"src/a"})) == ["old.yml"]
    assert list(a.historical_releases("M", {"src/a", "factory.toml"}, True)) == [None]
    tags.append(dict(ref="refs/tags/factory-policy/M", object=dict(sha="prior")))
    assert list(a.historical_releases("M", {"src/a", "factory.toml"}, True)) == ["new.yml"]


def test_edited_link_retires_stale_activity_and_restores_valid_alternative(work):
    branch, pr, data = work
    data["pulls"].append(pr)
    a.refresh(branch)
    original = dict(pr, number=22)
    pr.update(body="Closes #30")
    with pytest.raises(SystemExit, match="Wrong task link"):
        a.refresh(branch, 21)
    assert "Waiting for a correctly linked PR" in data["issues/20/comments"][0]["body"]
    assert "Link invalid" in data["issues/21/comments"][0]["body"]
    data["pulls"].append(original)
    data["issues/22/comments"] = []
    a.refresh(branch, 21)
    assert "#22" in data["issues/20/comments"][0]["body"]


def test_activity_never_replaces_review_feedback():
    changes = review_pr.as_comment(False, "Correct the result", "abc")
    comments = [dict(viewerDidAuthor=True, body=changes), dict(viewerDidAuthor=True, body=a.MARK)]
    assert review_pr.last_review(comments) == changes
