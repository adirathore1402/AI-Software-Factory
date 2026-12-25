import io
import json
import shutil
import subprocess
import zipfile
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

import pytest
import yaml
from azure.core.pipeline.transport import RequestsTransport

import deploy_agents as agents
import release as r

A, B = "a" * 40, "b" * 40
PRIOR = B + "@" + "1" * 32 + "@" + "f" * 64


@pytest.fixture
def host(monkeypatch, tmp_path):
    state = SimpleNamespace(marker="ready", head=A, writes=[], settled=True, receipt=None, observed=None,
                            active="1" * 32, next_id="2" * 32, complete=True, app=PRIOR, records={},
                            event=tmp_path / "event.json", tag=None)

    def command(*args):
        if args[:2] == ("git", "rev-parse"):
            return A.encode()
        if args == ("gh", "api", f"repos/{r.REPO}"):
            return json.dumps({"full_name": r.REPO, "default_branch": "main"})
        if args[:2] == ("gh", "api"):
            return json.dumps({"ref": "refs/heads/main", "object": {"type": "commit", "sha": state.head}})
        if args[:3] == ("az", "webapp", "show"):
            if "enabledHostNames" in args:
                return json.dumps([f"example.scm.{r.APP_DOMAIN}"])
            return json.dumps({"id": "/site", "tags": {
                **state.records, r.TAG: state.marker, "other": "unchanged", "factorySettled": state.receipt,
                "factoryObserved": state.observed, "factoryApp": state.app}})
        if args[:5] == ("az", "webapp", "log", "deployment", "list"):
            return json.dumps([{"id": state.active, "complete": state.settled, "active": True,
                                "status": 4, "tag": state.tag}])
        if args[:2] == ("az", "rest"):
            tags = json.loads(Path(args[args.index("--body") + 1][1:]).read_text())["tags"]
            assert tags["other"] == "unchanged"
            state.marker = tags[r.TAG]
            state.records = {k: v for k, v in tags.items() if k in (
                "factoryBefore", "factoryAcknowledged", "factoryVerified")}
            state.receipt = tags.get("factorySettled")
            state.observed = tags.get("factoryObserved")
            state.app = tags.get("factoryApp")
            return
        if args[:2] == ("git", "ls-tree"):
            assert args[3] == A
            return b"100644 blob 1\tproduct/app.py\x00100644 blob 2\tproduct/src/calculator.py\x00"
        if args[:2] == ("git", "cat-file"):
            return args[-1].encode()
        if args[:2] == ("git", "show"):
            return b"1798200000"
        pytest.fail("Unexpected release command")

    def send(transport, request, **kwargs):
        url = urlsplit(request.url)
        assert request.method == "POST" and url.hostname == f"example.scm.{r.APP_DOMAIN}"
        assert url.path == "/api/publish" and url.scheme == "https"
        assert state.marker.startswith("pending:app:") and type(request.content) is bytes
        assert parse_qs(url.query)["deploymentTag"] == [state.marker.split(":")[4]]
        with zipfile.ZipFile(io.BytesIO(request.content)) as package:
            assert package.read("version.txt").decode().strip() == A
            assert package.read("app.py") == b"1" and package.read("src/calculator.py") == b"2"
        state.writes.append("app")
        state.active, state.settled = state.next_id, state.complete
        state.tag = state.marker.split(":")[4] if state.active == "2" * 32 else "other"
        return Mock(status_code=202)

    monkeypatch.setattr(r.BearerTokenCredentialPolicy, "on_request", lambda *args: None)
    monkeypatch.setattr(RequestsTransport, "send", send)
    monkeypatch.setattr(r, "command", command)
    monkeypatch.setattr(r.time, "sleep", lambda _: None)
    state.event.write_text(json.dumps({"inputs": {"revision": A}}))
    for name, value in dict(GITHUB_SHA=A, BUILT_REVISION=A, GITHUB_EVENT_PATH=str(state.event), GITHUB_RUN_ID="123",
                            GITHUB_REF="refs/heads/main", GITHUB_EVENT_NAME="workflow_dispatch",
                            WEBAPP_NAME="example", AZURE_RESOURCE_GROUP="unused", RECONCILE="no",
                            GITHUB_REPOSITORY=r.REPO, GITHUB_WORKFLOW_REF=workflow("release")).items():
        monkeypatch.setenv(name, value)
    return state


def workflow(name):
    return f"{r.REPO}/.github/workflows/{name}.yml@refs/heads/main"


@pytest.mark.parametrize("field,value", [
    ("BUILT_REVISION", B), ("EXPECTED_REVISION", B), ("EXPECTED_REVISION", ""),
    ("EXPECTED_REVISION", "main"), ("GITHUB_SHA", B), ("GITHUB_REF", "refs/heads/other"),
])
def test_ambiguous_delivery_stops_before_activation(host, monkeypatch, field, value, capsys):
    if field == "EXPECTED_REVISION":
        host.event.write_text(json.dumps({"inputs": {"revision": value}}))
    else:
        monkeypatch.setenv(field, value)
    with pytest.raises(SystemExit, match="before activation"):
        r.execute("app", lambda _: pytest.fail("started"))
    assert host.marker == "ready"
    assert "main" not in capsys.readouterr().out


def test_push_uses_exact_after_commit(host, monkeypatch):
    monkeypatch.setenv("GITHUB_EVENT_NAME", "push")
    host.event.write_text(json.dumps({"after": A}))
    assert r.Release("app").revision == A
    host.event.write_text(json.dumps({"after": B}))
    with pytest.raises(SystemExit):
        r.Release("app")


@pytest.mark.parametrize("revision", [None, "private invalid input"])
def test_invalid_intent_reports_run_without_echoing_input(host, capsys, revision):
    host.event.write_text(json.dumps({"inputs": {"revision": revision}}))
    with pytest.raises(SystemExit, match="before activation"):
        r.execute("app", r.app)
    report = capsys.readouterr().out
    assert "app | intended invalid | run 123" in report and "private" not in report
    assert not host.writes


@pytest.mark.parametrize("case", ["moved", "tampered", "stale", "healthy", "unchanged", "stale digest"])
def test_app_switch_and_recovery(host, case, monkeypatch, tmp_path):
    package = r.package

    def prepare(revision, path):
        digest = package(revision, path)
        if case == "moved":
            host.head = B
        if case == "tampered":
            path.write_bytes(b"wrong")
        return digest

    monkeypatch.setattr(r, "package", prepare)
    smoke = Mock(return_value=B)
    monkeypatch.setattr(r, "smoke", smoke)
    if case == "stale digest":
        host.app = PRIOR.replace(B, A)
        smoke.return_value = A
        with pytest.raises(SystemExit, match="before activation"):
            r.execute("app", r.app)
        assert not host.writes and host.marker == "ready"
        return
    if case in ("healthy", "unchanged"):
        if case == "unchanged":
            host.app = f"{A}@{host.active}@{package(A, tmp_path / 'verified.zip').hex()}"
        smoke.side_effect = [B, A] if case == "healthy" else [A]
        r.execute("app", r.app)
        assert host.marker == "ready" and host.writes == (["app"] if case == "healthy" else [])
        assert host.app.startswith(A + "@" + host.active + "@")
        return
    if case in ("moved", "tampered"):
        with pytest.raises(SystemExit, match="before activation"):
            r.execute("app", r.app)
        assert not host.writes and host.marker == "ready"
        return
    with pytest.raises(SystemExit, match="recovery required"):
        r.execute("app", r.app)
    assert host.writes == ["app"]
    host.head = A
    with pytest.raises(SystemExit):
        r.execute("app", r.app)
    monkeypatch.setenv("RECONCILE", "yes")
    with pytest.raises(SystemExit):
        r.execute("app", r.app)
    assert host.marker.startswith("pending:app:")
    host.receipt = host.marker
    smoke.return_value = "c" * 40
    with pytest.raises(SystemExit):
        r.execute("app", r.app)
    assert host.marker.startswith("pending:app:")
    smoke.return_value = B
    host.settled = False
    with pytest.raises(SystemExit, match="recovery NOT verified"):
        r.execute("app", r.app)
    assert host.marker.startswith("pending:app:")
    host.settled = True
    with pytest.raises(SystemExit, match="recovery NOT verified"):
        r.execute("app", r.app)
    host.active = "1" * 32
    r.execute("app", r.app)
    assert host.marker == "ready"


def test_head_moves_while_hashing_final_archive(host, monkeypatch):
    monkeypatch.setattr(r, "smoke", lambda: B)
    read = Path.read_bytes

    def move(path):
        data = read(path)
        if path.name == "app.zip" and host.marker != "ready":
            host.head = B
        return data

    monkeypatch.setattr(Path, "read_bytes", move)
    with pytest.raises(SystemExit, match="before activation"):
        r.execute("app", r.app)
    assert not host.writes


def test_package_replaced_while_rechecking_main_never_reaches_uploader(host, monkeypatch):
    package, check, read = r.package, r.Release.check_write, Path.read_bytes
    monkeypatch.setattr(r, "smoke", lambda: B)
    host.checked = False

    def prepare(revision, path):
        host.path = path
        return package(revision, path)

    def observe(path):
        data = read(path)
        if path.name == "app.zip" and host.marker != "ready":
            host.checked = True
        return data

    def swap(gate):
        check(gate)
        if host.checked:
            host.path.write_bytes(b"replacement")

    monkeypatch.setattr(Path, "read_bytes", observe)
    monkeypatch.setattr(r, "package", prepare)
    monkeypatch.setattr(r.Release, "check_write", swap)
    with pytest.raises(SystemExit, match="before activation"):
        r.execute("app", r.app)
    assert not host.writes


def test_transport_receives_pinned_bytes_even_if_file_replaced(host, monkeypatch):
    monkeypatch.setattr(r, "smoke", Mock(side_effect=[B, A]))
    package, send = r.package, RequestsTransport.send

    def prepare(revision, path):
        host.path = path
        return package(revision, path)

    def replace(transport, request, **kwargs):
        host.path.write_bytes(b"replacement")
        assert r.hashlib.sha256(request.content).hexdigest() == host.marker.split(":")[-1][1:]
        return send(transport, request, **kwargs)

    monkeypatch.setattr(r, "package", prepare)
    monkeypatch.setattr(RequestsTransport, "send", replace)
    r.execute("app", r.app)
    assert host.writes == ["app"] and host.marker == "ready"


def test_transport_failure_is_private_and_not_retried(host, monkeypatch, capsys):
    monkeypatch.setattr(r, "smoke", lambda: B)
    send = Mock(side_effect=RuntimeError("PrivateTrace"))
    monkeypatch.setattr(RequestsTransport, "send", send)
    with pytest.raises(SystemExit, match="uncertain activation") as stopped:
        r.execute("app", r.app)
    assert "PrivateTrace" not in str(stopped.value) + str(capsys.readouterr())
    assert send.call_count == 1 and host.marker.startswith("pending:app:") and host.app == PRIOR


@pytest.mark.parametrize("record", [None, PRIOR.replace(B, A), PRIOR.replace("1" * 32, "3" * 32)])
def test_mismatched_baseline_stops_before_upload(host, monkeypatch, record):
    host.app = record
    monkeypatch.setattr(r, "smoke", lambda: B)
    with pytest.raises(SystemExit, match="before activation"):
        r.execute("app", r.app)
    assert not host.writes and host.marker == "ready"


def test_restore_under_new_deployment_needs_exact_package_and_operation(host, monkeypatch):
    monkeypatch.setattr(r, "smoke", lambda: B)
    with pytest.raises(SystemExit, match="recovery required"):
        r.execute("app", r.app)
    monkeypatch.setenv("RECONCILE", "yes")
    host.receipt = host.marker
    host.active = "3" * 32
    restored = PRIOR.replace("1" * 32, host.active)
    for wrong in (None, PRIOR, restored.replace("f" * 64, "e" * 64)):
        host.observed = wrong
        with pytest.raises(SystemExit):
            r.execute("app", r.app)
        assert host.marker == host.receipt
    host.observed = restored
    r.execute("app", r.app)
    assert host.marker == "ready" and host.app == restored and host.receipt is None


def test_original_deployment_cannot_override_conflicting_recovery_receipt(host, monkeypatch):
    monkeypatch.setattr(r, "smoke", lambda: B)
    with pytest.raises(SystemExit, match="recovery required"):
        r.execute("app", r.app)
    monkeypatch.setenv("RECONCILE", "yes")
    host.active = "1" * 32
    host.receipt = host.marker
    host.observed = PRIOR[:-1] + "0"
    with pytest.raises(SystemExit, match="recovery NOT verified"):
        r.execute("app", r.app)
    assert host.marker == host.receipt


def test_reconcile_redeployed_candidate_only_with_original_zip(host, monkeypatch, tmp_path):
    monkeypatch.setattr(r, "smoke", lambda: B)
    with pytest.raises(SystemExit, match="recovery required"):
        r.execute("app", r.app)
    monkeypatch.setenv("RECONCILE", "yes")
    monkeypatch.setattr(r, "smoke", lambda: A)
    host.receipt = host.marker
    host.active = "3" * 32
    host.observed = f"{A}@{host.active}@{'0'*64}"
    with pytest.raises(SystemExit):
        r.execute("app", r.app)
    expected = f"{A}@{host.active}@{r.package(A, tmp_path / 'expected.zip').hex()}"
    host.observed = expected
    r.execute("app", r.app)
    assert host.marker == "ready" and host.app == expected


@pytest.mark.parametrize("committed", [False, True])
def test_uncertain_clear_never_claims_success_or_a_confirmed_block(host, monkeypatch, committed):
    monkeypatch.setattr(r, "smoke", lambda: B)
    with pytest.raises(SystemExit, match="recovery required"):
        r.execute("app", r.app)
    monkeypatch.setenv("RECONCILE", "yes")
    host.active = "1" * 32
    host.receipt = host.marker
    journal = r.journal

    def lose_reply(*args, **kwargs):
        if not args:
            return journal()
        if committed:
            journal(*args, **kwargs)
        raise TimeoutError()

    monkeypatch.setattr(r, "journal", lose_reply)
    with pytest.raises(SystemExit, match="journal transition unconfirmed"):
        r.execute("app", r.app)
    assert (host.marker == "ready") == committed


@pytest.mark.parametrize("complete,active", [(False, "2" * 32), (True, "3" * 32)])
def test_good_smoke_does_not_replace_terminal_operation_evidence(host, monkeypatch, complete, active):
    host.complete, host.next_id = complete, active
    monkeypatch.setattr(r, "smoke", Mock(side_effect=[B, A]))
    with pytest.raises(SystemExit, match="uncertain activation"):
        r.execute("app", r.app)
    assert host.marker.startswith("pending:app:")


def test_substitution_during_journal_write_never_uploads(host, monkeypatch):
    package, journal = r.package, r.journal
    monkeypatch.setattr(r, "smoke", lambda: B)

    def prepare(revision, path):
        host.archive = path
        return package(revision, path)

    def record(*args):
        value = journal(*args)
        if args:
            host.archive.write_bytes(b"replacement")
        return value

    monkeypatch.setattr(r, "package", prepare)
    monkeypatch.setattr(r, "journal", record)
    with pytest.raises(SystemExit, match="before activation"):
        r.execute("app", r.app)
    assert host.marker.startswith("pending:app:") and not host.writes


def test_zip_substitution_before_first_read_is_not_the_reference(host, monkeypatch):
    monkeypatch.setattr(r, "smoke", lambda: B)
    original = Path.write_bytes

    def swap(path, data):
        return original(path, b"replacement" if path.name == "app.zip" else data)

    monkeypatch.setattr(Path, "write_bytes", swap)
    with pytest.raises(SystemExit, match="before activation"):
        r.execute("app", r.app)
    assert not host.writes and host.marker == "ready"


def test_checked_definitions_requires_clean_tracked_and_untracked_inputs(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "factory" / "agents"
    shutil.copytree(agents.FACTORY / "agents", folder)
    skill = tmp_path / ".github" / "skills" / "pr-review" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    shutil.copyfile(agents.REVIEW_SKILL, skill)
    monkeypatch.setattr(agents, "FACTORY", folder.parent)
    monkeypatch.setattr(agents, "REVIEW_SKILL", skill)
    tracked = folder / "github-question.txt"
    tracked.write_text("approved")
    for args in (["init", "-q"], ["add", "."], ["-c", "user.name=Test", "-c", "user.email=x",
                                               "commit", "-qm", "fixture"]):
        subprocess.run(["git", *args], check=True)
    revision = r.command("git", "rev-parse", "HEAD").decode().strip()
    expected = dict(agents.checked_definitions(revision))
    assert len(expected) == 6
    read = Path.read_text
    with monkeypatch.context() as changed:
        def substitute(path, *args, **kwargs):
            text = read(path, *args, **kwargs)
            return text + "\nUnverified instructions" if path in (tracked, skill, folder / "developer.md") else text

        changed.setattr(Path, "read_text", substitute)
        assert agents.fingerprint(dict(agents.checked_definitions(revision))) == agents.fingerprint(expected)
    tracked.write_text("substitution")
    with pytest.raises(SystemExit):
        agents.checked_definitions(revision)
    tracked.write_text("approved")
    (folder / "extra.md").write_text("unverified")
    with pytest.raises(SystemExit):
        agents.checked_definitions(revision)


@pytest.mark.parametrize("status,version,body,expected", [
    (200, A, b"<output>5</output>", A), (500, A, b"<output>5</output>", None),
    (200, A + "x", b"<output>5</output>", None), (200, A, b"<output>6</output>", None),
])
def test_smoke_requires_status_revision_and_result(host, monkeypatch, status, version, body, expected):
    response = Mock(status=status)
    response.getheader.return_value = version
    response.read.return_value = body
    connection = Mock()
    connection.getresponse.return_value = response
    monkeypatch.setattr(r.http.client, "HTTPSConnection", Mock(return_value=connection))
    assert r.smoke() == expected


@pytest.mark.parametrize("case", [
    "ok", "second failed", "wrong definition", "wrong version", "moved", "interrupted", "substituted", "source lost",
])
def test_agent_batch_rechecks_every_write_and_the_active_set(host, monkeypatch, capsys, case):
    monkeypatch.setenv("GITHUB_WORKFLOW_REF", workflow("release-agents"))
    old = agents.PromptAgentDefinition(model="A", instructions="old")
    new = agents.PromptAgentDefinition(model="A", instructions="new")
    live = {role: SimpleNamespace(version="1", definition=old) for role in ("Developer", "Reviewer")}
    source = [(name, new) for name in live]
    def checked(_):
        if case == "source lost" and host.writes:
            raise OSError()
        return source.copy()
    monkeypatch.setattr(agents, "checked_definitions", checked)
    def probe(model):
        if case == "substituted":
            source[1] = ("Reviewer", old)
    monkeypatch.setattr(agents, "check_model", probe)
    monkeypatch.setattr(agents, "AzureCliCredential", nullcontext)

    def create(name, definition):
        assert host.marker.startswith("pending:agents:")
        if name == "Reviewer" and case == "second failed":
            raise agents.AzureError("PrivateTrace")
        host.writes.append(name)
        live[name] = SimpleNamespace(version="2", definition=old if case == "wrong definition" else definition)
        if case == "moved":
            host.head = B
        if case == "interrupted":
            raise KeyboardInterrupt()
        return SimpleNamespace(version="3" if case == "wrong version" else "2")

    client = SimpleNamespace(get=lambda name: SimpleNamespace(versions=SimpleNamespace(latest=live[name])),
                             get_version=lambda name, v: SimpleNamespace(name=name, version=v, definition=old),
                             create_version=create)
    monkeypatch.setattr(agents, "AIProjectClient", lambda **_: nullcontext(SimpleNamespace(agents=client)))
    monkeypatch.setenv("FOUNDRY_PROJECT_ENDPOINT", "unused")
    monkeypatch.setattr(agents, "load_dotenv", Mock())
    monkeypatch.setattr(agents.sys, "argv", ["deploy_agents.py", "--apply"])
    if case == "substituted":
        with pytest.raises(SystemExit, match="before activation"):
            agents.run()
        assert host.marker == "ready" and not host.writes
        return
    if case == "ok":
        agents.run()
        assert host.marker == "ready" and len(host.writes) == 2
        return
    with pytest.raises(SystemExit, match="recovery required") as stopped:
        agents.run()
    output = str(stopped.value) + str(capsys.readouterr())
    assert "PrivateTrace" not in output
    if case == "second failed":
        assert "partial activation" in output and "Confirmed changes: Developer version 2" in output
        assert "Not confirmed: Reviewer" in output and "Reviewer: verified active version 1" in output
        recovered = agents.predecessor(SimpleNamespace(agents=client), r.site_tags()[1], host.marker.split(":")[-2])
        assert recovered == {"Developer": old, "Reviewer": old}
        assert json.loads(host.records["factoryBefore"]) == {"Developer": "1", "Reviewer": "1"}
        assert json.loads(host.records["factoryVerified"]) == {"Developer": "2"}
        assert json.loads(host.records["factoryAcknowledged"]) == {"Developer": "2"}
    if case == "source lost":
        assert "partial activation" in output and "Not attempted: Reviewer" in output
        assert "Confirmed changes: Developer version 2" in output
        assert host.writes == ["Developer"]
    if case == "wrong definition":
        assert "Developer: acknowledged version 2" in output
        expected = agents.state_digest(dict(source), {"Developer": "2", "Reviewer": "1"})
        assert host.marker.endswith(":" + expected)
    if case in ("wrong version", "wrong definition", "interrupted"):
        assert "uncertain activation" in output and "Confirmed changes:" not in output
        assert host.writes == ["Developer"]
    assert host.marker.startswith("pending:agents:")
    if case in ("moved", "second failed", "interrupted"):
        assert host.writes == ["Developer"]
    host.head = A
    monkeypatch.setenv("GITHUB_WORKFLOW_REF", workflow("release"))
    with pytest.raises(SystemExit):
        r.execute("app", lambda _: pytest.fail("pending agent release did not block the app"))


def test_workflows_serialize_and_forward_build_evidence():
    folder = Path(__file__).parents[2] / ".github" / "workflows"
    groups = set()
    for file in ("release.yml", "release-agents.yml"):
        flow = yaml.safe_load((folder / file).read_text())
        groups.add(flow["concurrency"]["group"])
        assert flow["concurrency"]["cancel-in-progress"] is False
        assert flow[True]["workflow_dispatch"]["inputs"]["revision"]["required"]
        deploy = flow["jobs"]["deploy"]
        assert deploy["needs"] == "build" and deploy["environment"] == "azure-dev"
        env = deploy.get("env", {}) | deploy["steps"][-1]["env"]
        assert "needs.build.outputs.revision" in env["BUILT_REVISION"]
        assert "inputs.revision" not in str(flow["jobs"])
    assert len(groups) == 1


def test_missing_journal_or_moved_head_after_wait_never_activates(host):
    host.marker = None
    with pytest.raises(SystemExit):
        r.execute("app", lambda _: pytest.fail("missing journal"))
    host.marker = "ready"
    host.head = B
    with pytest.raises(SystemExit):
        r.execute("app", lambda _: pytest.fail("stale run"))


def test_partial_agent_recovery_requires_a_complete_match_and_live_validation(host, monkeypatch):
    monkeypatch.setenv("GITHUB_WORKFLOW_REF", workflow("release-agents"))
    monkeypatch.setenv("RECONCILE", "yes")
    old = agents.PromptAgentDefinition(model="A", instructions="old")
    new = agents.PromptAgentDefinition(model="A", instructions="new")
    live = {"Developer": new, "Spec-Validator": old}
    wanted = dict.fromkeys(live, new)
    previous = dict.fromkeys(live, old)
    before = agents.state_digest(previous, dict.fromkeys(live, "1"))
    after = agents.state_digest(wanted, dict.fromkeys(live, "2"))
    marker = f"pending:agents:123:{A}:Developer-1234567890abcdef:{before}:{after}"
    host.marker = host.receipt = marker
    check = Mock()
    monkeypatch.setattr(agents, "check_validator", check)
    monkeypatch.setattr(agents, "checked_definitions", lambda _: list(wanted.items()))
    monkeypatch.setattr(agents, "AzureCliCredential", nullcontext)

    def get(name):
        current = SimpleNamespace(version="2", definition=live[name])
        return SimpleNamespace(versions=SimpleNamespace(latest=current))

    project = SimpleNamespace(agents=SimpleNamespace(get=get))
    monkeypatch.setattr(agents, "AIProjectClient", lambda **_: nullcontext(project))
    with pytest.raises(SystemExit):
        agents.deploy("unused", r.Release("agents"))
    assert host.marker == marker
    live.update(previous)
    with pytest.raises(SystemExit, match="recovery NOT verified"):
        r.execute("agents", lambda gate: agents.deploy("unused", gate))
    check.assert_not_called()
    assert host.marker == marker
    live.update(wanted)
    host.observed = "999"
    with pytest.raises(SystemExit, match="recovery NOT verified"):
        r.execute("agents", lambda gate: agents.deploy("unused", gate))
    assert host.marker == marker
    host.observed = None
    check.side_effect = SystemExit("not verified")
    with pytest.raises(SystemExit):
        agents.deploy("unused", r.Release("agents"))
    assert host.marker == marker
    check.side_effect = None
    agents.deploy("unused", r.Release("agents"))
    assert host.marker == "ready"


def test_recover_absent_new_role_only_after_confirming_absence_again(host, monkeypatch):
    monkeypatch.setenv("GITHUB_WORKFLOW_REF", workflow("release-agents"))
    monkeypatch.setenv("RECONCILE", "yes")
    old = agents.PromptAgentDefinition(model="A", instructions="old")
    before = agents.state_digest({"Developer": old, "Reviewer": None}, {"Developer": "1"})
    host.marker = host.receipt = f"pending:agents:123:{A}:Reviewer-1234567890abcdef:{before}:d{'a'*64}"
    wanted = [("Developer", old), ("Reviewer", old)]
    monkeypatch.setattr(agents, "checked_definitions", lambda _: wanted)
    monkeypatch.setattr(agents, "AzureCliCredential", nullcontext)
    existing = SimpleNamespace(versions=SimpleNamespace(latest=SimpleNamespace(version="1", definition=old)))
    lookup = Mock(side_effect=[existing, agents.ResourceNotFoundError(), existing, existing,
                               existing, agents.ResourceNotFoundError(), existing, agents.ResourceNotFoundError()])
    project = SimpleNamespace(agents=SimpleNamespace(get=lookup))
    monkeypatch.setattr(agents, "AIProjectClient", lambda **_: nullcontext(project))
    with pytest.raises(SystemExit):
        agents.deploy("unused", r.Release("agents"))
    assert host.marker.startswith("pending:agents:")
    agents.deploy("unused", r.Release("agents"))
    assert host.marker == "ready" and lookup.call_count == 8


def test_lost_final_response_requires_settlement_and_complete_intended_definitions(host, monkeypatch):
    monkeypatch.setenv("GITHUB_WORKFLOW_REF", workflow("release-agents"))
    old = agents.PromptAgentDefinition(model="A", instructions="old")
    new = agents.PromptAgentDefinition(model="A", instructions="new")
    live = {name: SimpleNamespace(version="1", definition=old) for name in ("Developer", "Reviewer")}
    monkeypatch.setattr(agents, "checked_definitions", lambda _: [(name, new) for name in live])
    monkeypatch.setattr(agents, "check_model", Mock())
    monkeypatch.setattr(agents, "AzureCliCredential", nullcontext)

    def create(name, definition):
        live[name] = SimpleNamespace(version="2", definition=definition)
        if name == "Reviewer":
            raise TimeoutError()
        host.earlier = host.marker
        return live[name]

    client = SimpleNamespace(get=lambda name: SimpleNamespace(versions=SimpleNamespace(latest=live[name])),
                             get_version=lambda name, v: SimpleNamespace(name=name, version=v, definition=old),
                             create_version=create)
    monkeypatch.setattr(agents, "AIProjectClient", lambda **_: nullcontext(SimpleNamespace(agents=client)))
    with pytest.raises(TimeoutError):
        agents.deploy("unused", r.Release("agents"))
    monkeypatch.setenv("RECONCILE", "yes")
    host.receipt = host.earlier
    with pytest.raises(SystemExit):
        agents.deploy("unused", r.Release("agents"))
    assert host.marker.startswith("pending:agents:")
    host.receipt = host.marker
    with pytest.raises(SystemExit):
        agents.deploy("unused", r.Release("agents"))
    host.observed = "2"
    live["Developer"].version = "3"
    with pytest.raises(SystemExit):
        agents.deploy("unused", r.Release("agents"))
    assert host.marker.startswith("pending:agents:")
    live["Developer"].version = "2"
    agents.deploy("unused", r.Release("agents"))
    assert host.marker == "ready" and host.receipt is None


@pytest.mark.parametrize("conflict", ["agent", "version", "disabled", "draft", "failed", "definition"])
def test_recovery_rejects_conflicting_final_agent_read(host, monkeypatch, conflict):
    from azure.ai.projects.models import AgentDetails

    monkeypatch.setenv("GITHUB_WORKFLOW_REF", workflow("release-agents"))
    monkeypatch.setenv("RECONCILE", "yes")
    role = "Developer"
    wanted = agents.PromptAgentDefinition(model="A", instructions="approved")
    target = agents.state_digest({role: wanted}, {role: "2"})
    host.marker = host.receipt = f"pending:agents:123:{A}:{role}-1234567890abcdef:{'a'*64}:{target}"
    version = dict(name=role, version="2", definition=wanted.as_dict())
    agent = dict(name=role, state="enabled", versions={"latest": version})
    first = AgentDetails(agent)
    if conflict == "agent":
        agent["name"] = "Reviewer"
    elif conflict == "version":
        version["name"] = "Reviewer"
    elif conflict == "disabled":
        agent["state"] = "disabled"
    elif conflict == "definition":
        version["definition"]["temperature"] = None
    else:
        version.update({"draft": True} if conflict == "draft" else {"status": "failed"})
    client = SimpleNamespace(get=Mock(side_effect=[first, AgentDetails(agent)]))
    monkeypatch.setattr(agents, "checked_definitions", lambda _: [(role, wanted)])
    monkeypatch.setattr(agents, "AzureCliCredential", nullcontext)
    monkeypatch.setattr(agents, "AIProjectClient", lambda **_: nullcontext(SimpleNamespace(agents=client)))
    with pytest.raises(SystemExit, match="recovery NOT verified"):
        r.execute("agents", lambda gate: agents.deploy("unused", gate))
    assert host.marker == host.receipt and client.get.call_count == 2


@pytest.mark.parametrize("case", ["head moved", "validator failed", "wrong receipt", "wrong payload", "prior drift"])
def test_batch_reports_only_attempted_and_fully_verified_roles(host, monkeypatch, capsys, case):
    monkeypatch.setenv("GITHUB_WORKFLOW_REF", workflow("release-agents"))
    old = agents.PromptAgentDefinition(model="A", instructions="old")
    new = agents.PromptAgentDefinition(model="A", instructions="new")
    roles = ("Developer", "Spec-Validator")
    live = {name: SimpleNamespace(name=name, version="1", definition=old) for name in roles}

    def create(name, definition):
        host.writes.append(name)
        live[name] = SimpleNamespace(name=name, version="2", definition=definition)
        if case == "wrong receipt":
            return SimpleNamespace(name="Reviewer", version="2", definition=definition)
        if case == "wrong payload":
            return SimpleNamespace(name=name, version="2", definition=old)
        if case == "head moved":
            host.head = B
        return live[name]

    def checked(_):
        if case == "prior drift" and host.writes:
            live["Developer"] = SimpleNamespace(name="Developer", version="3", definition=new)
        return [(name, new) for name in roles]

    def validate(project, definition=None, *, version=None):
        if version and case == "validator failed":
            raise SystemExit("live evaluation failed")

    client = SimpleNamespace(get=lambda name: SimpleNamespace(versions=SimpleNamespace(latest=live[name])),
                             get_version=lambda name, v: SimpleNamespace(name=name, version=v, definition=old),
                             create_version=create)
    monkeypatch.setattr(agents, "checked_definitions", checked)
    monkeypatch.setattr(agents, "check_model", Mock())
    monkeypatch.setattr(agents, "check_validator", validate)
    monkeypatch.setattr(agents, "AzureCliCredential", nullcontext)
    monkeypatch.setattr(agents, "AIProjectClient", lambda **_: nullcontext(SimpleNamespace(agents=client)))
    with pytest.raises(SystemExit, match="recovery required"):
        r.execute("agents", lambda gate: agents.deploy("unused", gate))
    output = capsys.readouterr().out
    assert host.marker.startswith("pending:agents:")
    assert host.writes == (list(roles) if case == "validator failed" else ["Developer"])
    assert json.loads(host.records["factoryVerified"]) == ({} if case.startswith("wrong") else {"Developer": "2"})
    if case == "validator failed":
        assert "Not confirmed: Spec-Validator" in output and "Spec-Validator version 2" not in output
    else:
        assert "Not attempted: Spec-Validator" in output and "Not confirmed: Spec-Validator" not in output
