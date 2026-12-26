import base64
import json
import re
import subprocess
import sys

import pytest
from markdown_it import MarkdownIt

import activity as a
import product_request as product
import spec_issues
from checks import Problem

TASK = "task/SPEC-040-r1/T01"
PIN, HEAD, MERGE = "a" * 40, "b" * 40, "c" * 40
OWNER = dict(login=a.OWNER.upper(), type="User")
BOT = dict(login=spec_issues.BOT_LOGIN, type="Bot")


def github_html(text):
    """Imitate the GitHub markup this preview relies on: Issue links and math containers."""
    html = MarkdownIt().enable(["table", "strikethrough"]).render(text)
    html = re.sub(r"<p>(\$\$.*?\$\$)</p>", r"<p><math-renderer>\1</math-renderer></p>", html, flags=re.S)
    link = rf'<a class="issue-link js-issue-link" href="{a.URL}/issues/\1">#\1</a>'
    return re.sub(rf"(?<=[\s>])(?:#|GH-|{a.URL}/issues/)([0-9]+)", link, html)


@pytest.fixture
def work(monkeypatch):
    monkeypatch.setenv("GH_REPO", a.FACTORY_REPO)
    monkeypatch.delenv("GH_HOST", raising=False)
    pr = dict(number=21, head=dict(ref=TASK, sha=HEAD, repo=dict(full_name=a.FACTORY_REPO)),
              base=dict(ref="main", repo=dict(full_name=a.FACTORY_REPO)),
              body="Closes #20\nImplementation: Chat-assisted\nPrivateTrace",
              user=OWNER, state="open", merged=False)
    prefix = "tags/factory-task/SPEC-040-r1/T01/"
    data = {
        "pulls/21": pr, "pulls": [],
        "issues/20": dict(id=42, number=20, state="open", user=BOT, body="HiddenGoal"),
        "git/matching-refs/" + prefix: [dict(ref="refs/" + prefix + name, object=dict(type="commit", sha=PIN))
                                       for name in ("claim", "issue-20-42")],
        f"contents/specs/SPEC-040-r1.md?ref={PIN}": dict(encoding="base64", content=base64.b64encode(
            b"# SPEC-040-r1\n\n## Product ask\nHiddenGoal\n\n## Acceptance criteria\n- Show links.").decode()),
        "closing": dict(number=21, headRefOid=HEAD, baseRefName="main",
                        baseRepository=dict(nameWithOwner=a.FACTORY_REPO),
                        headRepository=dict(nameWithOwner=a.FACTORY_REPO),
                        closingIssuesReferences=[dict(url=f"{a.URL}/issues/20")]),
    }
    for module in (a, spec_issues, product):
        monkeypatch.setattr(module, "api", data.__getitem__)

    def pulls(path):
        assert "state=all" in path and TASK in path
        return data["pulls"]

    def view(args, **options):
        if args == ["gh", "api", "markdown", "--input", "-"]:
            request = json.loads(options["input"])
            assert (request["mode"], request["context"]) == ("gfm", a.FACTORY_REPO)
            return subprocess.CompletedProcess(args, 0, github_html(request["text"]))
        assert args[:4] == ["gh", "api", "graphql", "-f"] and args[4].startswith("query=query(")
        assert args[5:] == ["-f", f"owner={a.OWNER}", "-f", f"name={a.FACTORY_REPO.split('/')[1]}", "-F", "number=21"]
        reply = {"body": pr["body"], "headRefName": pr["head"]["ref"], **data["closing"]}
        refs = reply["closingIssuesReferences"]
        reply["closingIssuesReferences"] = {"totalCount": len(refs), "nodes": refs}
        return subprocess.CompletedProcess(args, 0, json.dumps({"data": {"repository": {"pullRequest": reply}}}))

    monkeypatch.setattr(a, "api_list", pulls)
    monkeypatch.setattr(a.subprocess, "run", view)
    return pr, data


def test_waiting_only_for_open_unstarted_assignment(work):
    pr, data = work
    issue, body = a.preview(TASK)
    assert issue == 20 and "Waiting" in body and f"/blob/{PIN}/specs/SPEC-040-r1.md" in body
    assert "Implementation" not in body and "by:" not in body and "HiddenGoal" not in body
    fork = dict(ref=TASK, sha=HEAD, repo=dict(full_name="other/repo"))
    unrelated = [dict(pr, state="closed", base=dict(ref="develop")), dict(pr, head=fork)]
    data["pulls"] = unrelated
    assert "Waiting" in a.preview(TASK)[1]
    for existing, reason in [(dict(pr, state="closed"), "existing PR"),
                             (dict(pr, head=dict(fork, repo=dict(full_name=a.FACTORY_REPO.upper()))), "existing PR"),
                             (dict(pr, head=dict(fork, repo=None)), "existing PR"),
                             (dict(pr, head=dict(fork, repo=dict(full_name=None))), "Unknown PR"),
                             (dict(pr, head=dict(fork, repo=dict(full_name=7))), "Unknown PR"),
                             (dict(pr, head=dict(fork, repo=dict(full_name="not a repository"))), "Unknown PR"),
                             (dict(pr, head=dict(fork, ref=None)), "Unknown PR"),
                             (dict(pr, base=dict(ref="")), "Unknown PR"),
                             (dict(pr, base=dict(ref="main ")), "Unknown PR")]:
        data["pulls"] = [*unrelated, existing]
        with pytest.raises(SystemExit, match=reason):
            a.preview(TASK)
    data["pulls"] = []
    data["issues/20"]["state"] = "closed"
    with pytest.raises(SystemExit, match="closed"):
        a.preview(TASK)
    assert "/issues/20" in a.preview(TASK, 21)[1]


@pytest.mark.parametrize("number", [None, 21])
def test_task_records_must_agree_exactly(work, number):
    _, data = work
    issue, (claim, link) = data["issues/20"], data["git/matching-refs/tags/factory-task/SPEC-040-r1/T01/"]
    for record, key, value in [(issue, "id", 43), (issue, "id", 42.0), (issue, "number", 22), (issue, "number", 20.0),
                               (issue, "state", "unrecognized"), (issue, "user", OWNER), (issue, "pull_request", {}),
                               (issue, "user", dict(BOT, type="User")),
                               (link["object"], "sha", HEAD), (link["object"], "type", "tag"),
                               (claim["object"], "type", "tag"), (link, "ref", claim["ref"]), (claim, "ref", "claim")]:
        original = dict(record)
        record[key] = value
        with pytest.raises(SystemExit, match="Issue identity|task records"):
            a.preview(TASK, number)
        record.clear()
        record.update(original)
    refs = data["git/matching-refs/tags/factory-task/SPEC-040-r1/T01/"]
    for duplicate in (claim, link):
        refs.append(duplicate)
        with pytest.raises(SystemExit, match="task records"):
            a.preview(TASK, number)
        refs.pop()
    assert a.preview(TASK, number)[0] == 20


@pytest.mark.parametrize("change", ["fork", "branch", "base", "base repository", "number", "head", "linked number",
                                    "linked branch", "linked base", "linked base repository", "linked fork", "links",
                                    "other issue", "task", "body", "host", "malformed", "merge state",
                                    "merged while open", "converter timeout", "lookup timeout", "unavailable"])
def test_cli_rejects_inconsistent_evidence_without_partial_output(work, monkeypatch, capsys, change):
    pr, data = work
    branch = TASK
    if change == "fork":
        pr["head"]["repo"]["full_name"] = "other/repo"
    elif change == "branch":
        pr["head"]["ref"] = "unrelated"
    elif change == "base":
        pr["base"]["ref"] = "other"
    elif change == "base repository":
        pr["base"]["repo"]["full_name"] = "other/repo"
    elif change == "number":
        pr["number"] = 21.0
    elif change == "linked number":
        data["closing"]["number"] = 23
    elif change == "linked branch":
        data["closing"]["headRefName"] = "unrelated"
    elif change == "linked base":
        data["closing"]["baseRefName"] = "other"
    elif change == "linked base repository":
        data["closing"]["baseRepository"] = dict(nameWithOwner="other/repo")
    elif change == "linked fork":
        data["closing"]["headRepository"] = None
    elif change == "head":
        data["closing"]["headRefOid"] = PIN
    elif change == "links":
        data["closing"]["closingIssuesReferences"].append(dict(url=f"{a.URL}/issues/22"))
    elif change == "other issue":
        data["closing"]["closingIssuesReferences"] = [dict(url=f"{a.URL}/issues/22")]
    elif change == "task":
        # The claim and Issue are valid, but the pinned specification has no T02.
        branch = pr["head"]["ref"] = TASK.replace("T01", "T02")
        records = {key: value for key, value in data.items() if "/T01/" in key}
        data.update(json.loads(json.dumps(records).replace("/T01/", "/T02/")))
    elif change == "body":
        pr["body"] = "```\nCloses #20\n```"
    elif change == "host":
        monkeypatch.setenv("GH_HOST", "github.example.org")
    elif change == "merge state":
        pr["merged"] = None
    elif change == "merged while open":
        pr.update(merged=True, merge_commit_sha=MERGE)
    elif change.endswith("timeout"):
        answer, stalled = a.subprocess.run, "markdown" if change.startswith("converter") else "graphql"

        def stall(args, **options):
            assert options["timeout"]
            if stalled in args:
                raise subprocess.TimeoutExpired(args, options["timeout"])
            return answer(args, **options)

        monkeypatch.setattr(a.subprocess, "run", stall)
    elif change == "malformed":
        monkeypatch.setattr(a.subprocess, "run", lambda args, **_: subprocess.CompletedProcess(args, 0, "null"))
    else:
        del data["pulls/21"]
    monkeypatch.setattr(sys, "argv", ["activity.py", branch, "21"])
    with pytest.raises(SystemExit) as stopped:
        a.main()
    assert stopped.value.code and capsys.readouterr().out == ""
    assert str(stopped.value).startswith("Cannot verify factory activity.")
    assert "PrivateTrace" not in str(stopped.value)


@pytest.mark.parametrize("args", [
    [], ["unrelated"], [TASK, "0"], [TASK, "PrivateTrace"], [TASK, "21", "PrivateTrace"], ["agent/issue-20"],
])
def test_invalid_invocations_are_private(work, monkeypatch, capsys, args):
    monkeypatch.setattr(sys, "argv", ["activity.py", *args])
    with pytest.raises(SystemExit) as stopped:
        a.main()
    output = capsys.readouterr()
    assert stopped.value.code and not output.out and "PrivateTrace" not in output.err + str(stopped.value)


def test_cli_requires_plain_closing_line_even_when_github_agrees(work, monkeypatch, capsys):
    pr, _ = work
    monkeypatch.setattr(sys, "argv", ["activity.py", TASK, "21"])
    a.main()
    assert "/issues/20" in capsys.readouterr().out
    for body in ("Closes #20 trailing words", "Closes #20 and #22", "Closes #22", "> Closes #20"):
        pr["body"] = body
        with pytest.raises(SystemExit):
            a.main()
        assert not capsys.readouterr().out


def test_role_labels_are_independent_and_do_not_copy_submitted_content(work):
    pr, _ = work
    body = a.preview(TASK, 21)[1]
    assert "/pull/21" in body and f"/commit/{HEAD}" in body and "Merged" not in body
    assert "Opened by: owner" in body and "Chat-assisted (reported)" in body and "PrivateTrace" not in body
    actors = [(OWNER, "owner"), (BOT, "automation"), (dict(type="User", login="SampleAuthor"), "contributor"),
              (None, "unknown"), ("SampleAuthor", "unknown"), (dict(type="User", login="ghost"), "unknown"),
              (dict(type="Bot"), "unknown"), (dict(type="User", login="Sample_Author"), "contributor"),
              (dict(type="Bot", login="SampleAuthor"), "automation"),
              (dict(type="User", login="SampleAuthor[bot]"), "unknown"),
              (dict(type="User", login="SampleAuthor "), "unknown"), (dict(type="User", login="a/b"), "unknown"),
              (dict(type="User", login="SampleAuthor-"), "unknown"), (dict(type="User", login="a" * 40), "unknown")]
    for opener, opened in actors:
        for merger, merged in actors:
            pr.update(user=opener, state="closed", merged=True, merged_by=merger, merge_commit_sha=MERGE)
            body = a.preview(TASK, 21)[1]
            assert f"Opened by: {opened}\n" in body
            assert body.endswith(f"- Merged at [{MERGE[:8]}]({a.URL}/commit/{MERGE}) by: {merged}")
            assert "SampleAuthor" not in body


def test_examples_and_approval_do_not_declare_authorship(work):
    pr, _ = work
    line = "Implementation: Chat-assisted"
    for example in ("Approval bot: approved", f"```\n{line}\n```", f"> {line}", f"[{line}](https://example.org)",
                    f"# {line}", f"{line}\n{line}", "Implementation: Chat&#45;assisted",
                    r"Implementation: Chat\-assisted"):
        pr["body"] = f"Closes #20\n\n{example}"
        assert "Implementation: unknown" in a.preview(TASK, 21)[1]


def test_markdown_hard_breaks_end_plain_directives_but_literal_backslashes_do_not(work):
    pr, _ = work
    pr["body"] = "Closes #20\\\nImplementation: Chat-assisted\\\nSummary"
    issue, report = a.preview(TASK, 21)
    assert issue == 20 and "Chat-assisted (reported)" in report
    pr["body"] = "Closes #20\\\\\nSummary"
    with pytest.raises(SystemExit, match="visible"):
        a.preview(TASK, 21)


def test_table_cells_are_not_directives_and_multiline_code_does_not_shift_plain_lines(work):
    pr, _ = work
    fields = "Closes #20\nImplementation: Chat-assisted"
    pr["body"] = "Field |\n--- |\n" + fields
    with pytest.raises(SystemExit, match="visible"):
        a.preview(TASK, 21)
    pr["body"] = "Closes #20\n\nField |\n--- |\nImplementation: Chat-assisted"
    assert "Implementation: unknown" in a.preview(TASK, 21)[1]
    pr["body"] = "`example\ncontinued`\n" + fields
    assert "Chat-assisted (reported)" in a.preview(TASK, 21)[1]


def test_inline_html_and_quoted_examples_are_not_plain_declarations(work):
    pr, _ = work
    pr["body"] = "Example <code>\nCloses #20\n</code>"
    with pytest.raises(SystemExit, match="visible"):
        a.preview(TASK, 21)
    pr["body"] = "Closes #20\n\nExample <code>\nImplementation: Chat-assisted\n</code>"
    assert "Implementation: unknown" in a.preview(TASK, 21)[1]
    pr["body"] = "Closes #20\n\n> Closes #22\n\n```\nCloses #23\n```"
    assert "/issues/20" in a.preview(TASK, 21)[1]


def test_plain_lines_beside_a_comment_and_same_head_body_change(work):
    pr, data = work
    pr["body"] = "Closes #20\nSummary <!--note-->\nImplementation: Chat-assisted\nFooter <br> here"
    assert "Chat-assisted (reported)" in a.preview(TASK, 21)[1]
    data["closing"]["body"] = "Closes #20"
    with pytest.raises(SystemExit, match="PR changed"):
        a.preview(TASK, 21)


def test_html_quote_across_paragraphs_cannot_claim_authorship_or_duplicate_closure(work):
    pr, _ = work
    pr["body"] = "Closes #20\n\n<blockquote>\n\nImplementation: Chat-assisted\n\n</blockquote>"
    assert "Implementation: unknown" in a.preview(TASK, 21)[1]
    pr["body"] = "<blockquote>\n\nCloses #20\n\n</blockquote>\n\nCloses #20\nImplementation: Chat-assisted"
    assert "Chat-assisted (reported)" in a.preview(TASK, 21)[1]
    pr["body"] = "<blockquote>\n\nCloses #20\n\n</blockquote>"
    with pytest.raises(SystemExit, match="visible"):
        a.preview(TASK, 21)


def test_html_cannot_manufacture_a_plain_paragraph_or_line_break(work):
    pr, _ = work
    for body in ("<p>Closes #20</p>", '<p align="center">\nCloses #20\n</p>',
                 "Closes #20<br>Implementation: Chat-assisted"):
        pr["body"] = body
        with pytest.raises(SystemExit, match="visible"):
            a.preview(TASK, 21)
    for declaration in ("<p>Implementation: Chat-assisted</p>", "<p>\nImplementation: Chat-assisted\n</p>"):
        pr["body"] = f"Closes #20\n\n{declaration}"
        assert "Implementation: unknown" in a.preview(TASK, 21)[1]


def test_display_math_neither_establishes_nor_displaces_plain_lines(work):
    pr, _ = work
    declaration = "Implementation: Chat-assisted"
    pr["body"] = f"$$\nCloses #20\n{declaration}\n$$"
    with pytest.raises(SystemExit, match="visible"):
        a.preview(TASK, 21)
    pr["body"] = f"Closes #20\n\n$$\n{declaration}\n$$"
    assert "Implementation: unknown" in a.preview(TASK, 21)[1]
    pr["body"] = f"Closes #20\n{declaration}\n\n$$\nCloses #20\n{declaration}\n$$"
    issue, report = a.preview(TASK, 21)
    assert issue == 20 and "Chat-assisted (reported)" in report


@pytest.mark.parametrize("example", [
    "$$\n{}\n$$", "```\n{}\n```", "> {}", "Field |\n--- |\n{}", "<details>\n\n{}\n\n</details>",
])
def test_lookalikes_cannot_borrow_a_literal_line_from_any_example(work, example):
    pr, _ = work
    declaration = "Implementation: Chat-assisted"
    for lookalike in ("Closes \\#20", "Closes &#35;20", "<p>Closes #20</p>"):
        pr["body"] = f"{lookalike}\n\n{declaration}\n\n" + example.format("Closes #20")
        with pytest.raises(SystemExit, match="visible"):
            a.preview(TASK, 21)
    for lookalike in ("Implementation: Chat&#45;assisted", "Implementation&#58; Chat-assisted",
                      f"<p>{declaration}</p>"):
        pr["body"] = f"Closes #20\n\n{lookalike}\n\n" + example.format(declaration)
        assert "Implementation: unknown" in a.preview(TASK, 21)[1]
        # A lookalike beside a genuine line is contradictory evidence.
        pr["body"] = f"Closes #20\n\n{declaration}\n\n{lookalike}"
        assert "Implementation: unknown" in a.preview(TASK, 21)[1]


def test_multiline_link_labels_are_not_plain_lines(work):
    pr, _ = work
    declaration = "Implementation: Chat-assisted"
    for line, before in ((declaration, "Closes #20"), ("Closes #20", declaration)):
        label = f"[Notes\n{line}\n]"
        for example in (f"{label}\n\n[Notes {line}]: https://example.org",
                        f"[Notes {line}]\n\n{label}: https://example.org"):
            pr["body"] = f"{before}\n\n{example}"
            if line == declaration:
                assert "Implementation: unknown" in a.preview(TASK, 21)[1]
            else:
                with pytest.raises(SystemExit, match="visible"):
                    a.preview(TASK, 21)
            # The same example does not displace a genuine line elsewhere.
            pr["body"] = f"Closes #20\n\n{declaration}\n\n{example}"
            assert "Chat-assisted (reported)" in a.preview(TASK, 21)[1]


def test_rendered_context_decides_which_source_lines_are_plain(work):
    pr, _ = work
    declaration = "Implementation: Chat-assisted"
    fields = f"Closes #20\n    {declaration}"
    many = "```\n" + f"Closes #20\n{declaration}\n" * 25 + "```"
    for body in (fields, f"{fields}\n\n{many}", f"{many}\n\n{fields}"):
        pr["body"] = body
        assert "Chat-assisted (reported)" in a.preview(TASK, 21)[1]
    pr["body"] = f"Closes #20\n\n    {declaration}"
    assert "Implementation: unknown" in a.preview(TASK, 21)[1]


def test_only_plain_declarations_count_even_when_github_deduplicates_the_issue(work):
    pr, _ = work
    pr["body"] = ("Closes #20\n\nImplementation: Chat-assisted\n\n"
                  "Implementation: [Notes](https://example.org)")
    assert "Chat-assisted (reported)" in a.preview(TASK, 21)[1]
    for duplicate in ("Fixes #20", "Resolves: #20", f"Closed {a.URL}/issues/20", "This also fixes #20.",
                      "See [notes](https://example.org), which closes GH-20", "This resolves\n#20",
                      "<p>Fixes &#35;20</p>", "<p>Fixes&#10;&#10;#20</p>", f"Fixes {a.FACTORY_REPO}#20"):
        pr["body"] = f"Closes #20\n\n{duplicate}"
        with pytest.raises(SystemExit, match="visible"):
            a.preview(TASK, 21)
    for separate in ("Details are in #20. An example is `fixes #20`.", "It is close\n\n---\n\n#20 has details",
                     "It is close\n\n#20 has details", "Closes # is the syntax used in the template.",
                     "This fixes #200.", "This fixes other/repo#20.", "Closes #0 is not valid.", "Closes #200"):
        pr["body"] = f"Closes #20\n\n{separate}"
        assert a.preview(TASK, 21)[0] == 20


def test_closing_keywords_match_github_but_not_unicode_lookalikes(work):
    pr, _ = work
    for line in ("Fixes #20", "resolved: #20", "Closes #20.", "Closes #20\n\nClo\u017fes #20", "Fixes GH-20",
                 f"Closes {a.FACTORY_REPO}#20", f"Closes {a.URL}/issues/20\\\nSummary"):
        pr["body"] = line
        assert a.preview(TASK, 21)[0] == 20
    for line in ("Clo\u017fes #20", "Fixes #22", "Refs #20", "Closes other/repo#20", "Closes GH&#45;20"):
        pr["body"] = line
        with pytest.raises(SystemExit, match="visible"):
            a.preview(TASK, 21)


@pytest.mark.parametrize("container", ["<div><p>{}</p></div>", "<div>{}</div>", "<section>\n\n{}\n\n</section>",
                                       "<details>x</details>\n{}", "<span>{}</span>"])
def test_text_that_looks_plain_in_a_container_contradicts_a_genuine_line(work, container):
    pr, _ = work
    fields = "Closes #20\nImplementation: Chat-assisted\n\n"
    pr["body"] = fields + container.format("Fixes #20")
    with pytest.raises(SystemExit, match="visible"):
        a.preview(TASK, 21)
    pr["body"] = fields + container.format("Implementation: Hand-written")
    assert "Implementation: unknown" in a.preview(TASK, 21)[1]


def test_styled_containers_do_not_contradict_a_genuine_line(work, monkeypatch):
    pr, _ = work
    alert = '<div class="markdown-alert"><p>Fixes #20</p><p>Implementation: Hand-written</p></div>'
    monkeypatch.setitem(globals(), "github_html", lambda text, convert=github_html: convert(text) + alert)
    pr["body"] = "Closes #20\nImplementation: Chat-assisted"
    assert "Chat-assisted (reported)" in a.preview(TASK, 21)[1]


@pytest.mark.parametrize("mismatch", ["ref", "sha"])
def test_product_preview_checks_the_record_it_uses(work, monkeypatch, mismatch):
    pr, data = work
    branch = pr["head"]["ref"] = "agent/issue-20"
    issue = data["issues/20"] = dict(id=25, number=20, state="open", title="Goal", body="", user=dict(id=7))
    tag = "git/ref/tags/factory-request/issue-20"
    commit = f"git/commits/{HEAD}"
    data[tag] = dict(ref="refs/tags/factory-request/issue-20", object=dict(type="commit", sha=HEAD))
    data[commit] = dict(sha=HEAD, message="Factory-request: " + product.fingerprint(issue))
    target = tag if mismatch == "ref" else commit
    reads = []

    def read(path):
        reads.append(path)
        if path == target and reads.count(path) == 1:
            return {**data[path], mismatch: "refs/tags/factory-request/issue-21" if mismatch == "ref" else PIN}
        return data[path]

    monkeypatch.setattr(product, "api", read)
    monkeypatch.setattr(a, "api", read)
    with pytest.raises(SystemExit, match="proposal records"):
        a.preview(branch, 21)
    assert reads.count(target) == 1


def test_product_history_is_not_authorization(work):
    pr, data = work
    branch = "agent/issue-20"
    pr["head"].update(ref=branch)
    pr.update(user=BOT, body="Closes #20. Built by the factory from that issue, which says what is needed and why.", merged=True,
              state="closed", merged_by=OWNER, merge_commit_sha=MERGE)
    issue = dict(id=25, number=20, state="closed", title="Private", body="HiddenGoal", user=dict(id=7))
    data["issues/20"] = issue
    record = data["git/ref/tags/factory-request/issue-20"] = dict(
        ref="refs/tags/factory-request/issue-20", object=dict(type="commit", sha=HEAD))
    commit = data[f"git/commits/{HEAD}"] = dict(
        sha=HEAD, message="Factory-request: " + product.fingerprint(issue))
    with pytest.raises(SystemExit):
        a.preview(branch)
    body = a.preview(branch, 21)[1]
    assert "factory Developer" in body and "later edits" not in body and "HiddenGoal" not in body
    assert "Opened by: automation" in body and "by: owner" in body
    for source, key, wrong in ((record, "ref", "refs/tags/factory-request/issue-22"), (commit, "sha", PIN)):
        right, source[key] = source[key], wrong
        with pytest.raises(SystemExit, match="proposal records"):
            a.preview(branch, 21)
        source[key] = right
    with pytest.raises(Problem, match="open product Issue"):
        product.verified_issue(branch, pr["body"], HEAD)
    pr["body"] = "Fixes #20"
    assert "factory Developer" in a.preview(branch, 21)[1]
    with pytest.raises(Problem, match="Closes #20"):
        product.verified_issue(branch, pr["body"], HEAD)
    pr["head"]["sha"] = data["closing"]["headRefOid"] = PIN
    comparison = data[f"compare/{HEAD}...{PIN}"] = dict(
        status="ahead", merge_base_commit=dict(sha=HEAD), base_commit=dict(sha=HEAD),
        commits=[dict(sha=MERGE), dict(sha=PIN)])
    body = a.preview(branch, 21)[1]
    assert "later edits unknown" in body and f"Original proposal]({a.URL}/commit/{HEAD})" in body
    for key, wrong in (("base_commit", dict(sha=MERGE)), ("commits", [dict(sha=MERGE)]), ("commits", [])):
        right, comparison[key] = comparison[key], wrong
        with pytest.raises(SystemExit, match="comparison"):
            a.preview(branch, 21)
        comparison[key] = right
    comparison["status"] = "diverged"
    with pytest.raises(Problem, match="descend"):
        a.preview(branch, 21)
    comparison["status"] = "ahead"
    issue["state"] = "unrecognized"
    with pytest.raises(Problem, match="Wrong product Issue"):
        a.preview(branch, 21)
    issue["state"] = "closed"
    issue["body"] = "Changed"
    with pytest.raises(Problem, match="requirements changed"):
        a.preview(branch, 21)
