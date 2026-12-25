"""Shared main-only activation gate. Both workflows use the same concurrency group and journal."""

import hashlib
import http.client
import io
import json
import os
import re
import secrets
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path

from azure.core import PipelineClient
from azure.core.exceptions import AzureError
from azure.core.pipeline.policies import BearerTokenCredentialPolicy, CustomHookPolicy
from azure.core.rest import HttpRequest
from azure.identity import AzureCliCredential

REPO = "adirathore1402/AI-Software-Factory"
TAG = "factoryRelease"
APP_DOMAIN = "azurewebsites.net"
SHA = re.compile("[0-9a-f]{40}")
APP_RECORD = re.compile("([0-9a-f]{40})@([0-9a-f]{32})@([0-9a-f]{64})")


def require(condition):
    if not condition:
        raise SystemExit("Release evidence missing or inconsistent.")


def command(*args):
    return subprocess.run(args, capture_output=True, check=True, timeout=180).stdout


def main_head():
    repo = json.loads(command("gh", "api", f"repos/{REPO}"))
    require(repo["full_name"] == REPO and repo["default_branch"] == "main")
    ref = json.loads(command("gh", "api", f"repos/{REPO}/git/ref/heads/main"))
    require(ref["ref"] == "refs/heads/main" and ref["object"]["type"] == "commit")
    return ref["object"]["sha"]


def check_revision(revision):
    require(command("git", "rev-parse", "HEAD").decode().strip() == revision)
    require(main_head() == revision)


def webapp():
    name = os.environ["WEBAPP_NAME"]
    require(re.fullmatch("[a-zA-Z0-9-]+", name))
    return name


def site_args():
    return ["--name", webapp(), "--resource-group", os.environ["AZURE_RESOURCE_GROUP"]]


def site_tags():
    site = json.loads(command("az", "webapp", "show", *site_args(), "--query", "{id:id,tags:tags}", "-o", "json"))
    tags = site["tags"]
    require(isinstance(tags, dict) and isinstance(tags.get(TAG), str))
    return site["id"], tags


def journal(expected=None, replacement=None, *, app_record=None, agent_records=None):
    site, tags = site_tags()
    if expected is None:
        return tags[TAG]
    require(tags[TAG] == expected)
    tags.pop("factorySettled", None)
    tags.pop("factoryObserved", None)
    if app_record is not None:
        require(APP_RECORD.fullmatch(app_record))
        tags["factoryApp"] = app_record
    if agent_records:
        require(all(len(value) <= 256 for value in agent_records.values()))
        tags.update(agent_records)
    tags[TAG] = replacement
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "tags.json"
        path.write_text(json.dumps({"tags": tags}), encoding="utf-8")
        command("az", "rest", "--method", "patch", "--url", site + "?api-version=2024-04-01",
                "--body", "@" + str(path), "--output", "none")
    saved = site_tags()[1]
    require(saved[TAG] == replacement)
    if app_record is not None:
        require(saved.get("factoryApp") == app_record)
    if agent_records:
        require(all(saved.get(key) == value for key, value in agent_records.items()))


def intended_revision():
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    if os.environ["GITHUB_EVENT_NAME"] == "push":
        return event.get("after")
    return event.get("inputs", {}).get("revision")


class Release:
    def __init__(self, kind):
        env = os.environ
        workflow = "release.yml" if kind == "app" else "release-agents.yml"
        self.kind = kind
        self.revision = intended_revision()
        self.run = env["GITHUB_RUN_ID"]
        self.pending = None
        self.changed = []
        self.started = False
        self.attempting = None
        self.remaining = []
        self.clearing = False
        self.app_record = None
        self.agent_records = {}
        self.acknowledged = {}
        self.verified = {}
        require(re.fullmatch("[1-9][0-9]*", self.run))
        valid = isinstance(self.revision, str) and SHA.fullmatch(self.revision)
        print(f"{kind} | intended {self.revision if valid else 'invalid'} | run {self.run}", flush=True)
        require(valid)
        require(env["GITHUB_REPOSITORY"] == REPO and env["GITHUB_REF"] == "refs/heads/main"
                and env["GITHUB_WORKFLOW_REF"] == f"{REPO}/.github/workflows/{workflow}@refs/heads/main"
                and env["GITHUB_EVENT_NAME"] in ("push", "workflow_dispatch")
                and self.revision == env["GITHUB_SHA"] == env["BUILT_REVISION"]
                and env["RECONCILE"] in ("yes", "no"))
        self.recover = env["RECONCILE"] == "yes"
        require(not self.recover or env["GITHUB_EVENT_NAME"] == "workflow_dispatch")
        check_revision(self.revision)
        self.entry = journal()
        if self.entry != "ready":
            print("Unresolved activation: recovery required.")
            require(self.recover and self.entry.startswith(f"pending:{kind}:"))
            self.receipt = self.settlement()
        else:
            require(not self.recover)

    def settlement(self):
        _, tags = site_tags()
        require(tags[TAG] == self.entry and tags.get("factorySettled") == self.entry)
        return tags.get("factoryObserved")

    def before(self, previous, target):
        check_revision(self.revision)
        last = self.pending or "ready"
        operation = f"{self.attempting or 'app'}-{secrets.token_hex(8)}"
        self.pending = f"pending:{self.kind}:{self.run}:{self.revision}:{operation}:{previous}:{target}"
        require(len(self.pending) <= 256)
        if self.kind == "agents":
            journal(last, self.pending, agent_records=self.agent_records)
        else:
            journal(last, self.pending)
        require(journal() == self.pending)
        self.check_write()

    def check_write(self):
        require(self.revision == intended_revision() == os.environ["GITHUB_SHA"]
                == os.environ["BUILT_REVISION"])
        check_revision(self.revision)

    def seal_versions(self, target, name, version):
        """Persist the acknowledged version set before reading it back from the provider."""
        sealed = self.pending.rsplit(":", 1)[0] + ":" + target
        self.acknowledged[name] = version
        self.agent_records["factoryAcknowledged"] = json.dumps(self.acknowledged)
        journal(self.pending, sealed, agent_records=self.agent_records)
        self.pending = sealed

    def record_verified(self, name, version):
        self.verified[name] = version
        self.agent_records["factoryVerified"] = json.dumps(self.verified)
        journal(self.pending, self.pending, agent_records=self.agent_records)

    def reconcile(self, observed):
        _, _, run, revision, operation, previous, target = self.entry.split(":")
        require(SHA.fullmatch(revision) and re.fullmatch("[1-9][0-9]*", run)
                and re.fullmatch("[A-Za-z-]+-[0-9a-f]{16}", operation))
        require(re.fullmatch("[0-9a-f]{64}", previous)
                and re.fullmatch("d?[0-9a-f]{64}", target))
        require(observed in (previous, target))
        check_revision(self.revision)
        require(self.settlement() == self.receipt)
        self.clearing = True
        journal(self.entry, "ready", app_record=self.app_record)
        print(f"Recovery verified for run {run} at {revision}: "
              + ("predecessor" if observed == previous else "intended state")
              + ". Activation unblocked; no new deployment.")

    def finish(self):
        check_revision(self.revision)
        if self.pending:
            self.clearing = True
            journal(self.pending, "ready", app_record=self.app_record)
            print("Verified activation. Recovery not required.")
        else:
            print("Verified no change. Recovery not required.")


def smoke():
    client = http.client.HTTPSConnection(f"{webapp()}.{APP_DOMAIN}", timeout=20)
    try:
        client.request("GET", "/?operation=add&a=2&b=3")
        response = client.getresponse()
        version = response.getheader("X-Version", "")
        if response.status == 200 and SHA.fullmatch(version) and b"<output>5</output>" in response.read():
            return version
    except (OSError, http.client.HTTPException):
        return None
    finally:
        client.close()


def package(revision, path):
    # App Service may skip files with unchanged ZIP timestamps.
    stamp = time.gmtime(int(command("git", "show", "-s", "--format=%ct", revision)))[:6]
    tree = command("git", "ls-tree", "-rz", revision, "--", "product/app.py", "product/src/")
    records = tree.rstrip(b"\0").split(b"\0")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for record in records:
            info, filename = record.split(b"\t", 1)
            mode, kind, blob = info.decode().split()
            require(mode == "100644" and kind == "blob")
            name = filename.decode().removeprefix("product/")
            archive.writestr(zipfile.ZipInfo(name, stamp), command("git", "cat-file", "blob", blob))
        require({"app.py", "src/calculator.py"} <= set(archive.namelist()))
        archive.writestr(zipfile.ZipInfo("version.txt", stamp), revision + "\n")
    payload = buffer.getvalue()
    digest = hashlib.sha256(payload).digest()
    path.write_bytes(payload)
    return digest


def deployment(operation=None):
    history = json.loads(command("az", "webapp", "log", "deployment", "list", *site_args(),
                                 "--query", "[].{id:id,complete:complete,active:active,status:status,tag:deployment_tag}",
                                 "-o", "json"))
    require(isinstance(history, list) and history and all(item["complete"] is True for item in history))
    active = [item for item in history if item["active"] is True]
    require(len(active) == 1 and active[0]["status"] == 4)
    if operation is not None:
        require([item for item in history if item.get("tag") == operation] == active)
    identity = active[0]["id"].replace("-", "")
    require(re.fullmatch("[0-9a-f]{32}", identity))
    return identity


def record_hash(record):
    return hashlib.sha256(record.encode("ascii")).hexdigest()


def archive_identity(path):
    info = path.lstat()
    require(not path.is_symlink() and path.is_file())
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def publish(release, path, digest):
    identity = archive_identity(path)
    payload = path.read_bytes()
    require(hashlib.sha256(payload).digest() == digest)
    operation = release.pending.split(":")[4]
    hosts = json.loads(command("az", "webapp", "show", *site_args(), "--query", "enabledHostNames", "-o", "json"))
    host = f"{webapp()}.scm.{APP_DOMAIN}"
    require(isinstance(hosts, list) and host in hosts)
    site = f"https://{host}"
    request = HttpRequest("POST", site + "/api/publish", content=payload,
                          params={"type": "zip", "async": "true", "deploymentTag": operation},
                          headers={"Content-Type": "application/octet-stream"})

    def before_send(outgoing):
        require(not release.started and journal() == release.pending)
        release.check_write()
        require(archive_identity(path) == identity and outgoing.http_request.content == payload)
        print("App: attempting activation; recovery required if interrupted.", flush=True)
        release.started = True

    with AzureCliCredential() as credential:
        auth = BearerTokenCredentialPolicy(credential, "https://management.azure.com/.default")
        with PipelineClient(site, policies=[auth, CustomHookPolicy(raw_request_hook=before_send)]) as client:
            result = client.send_request(request, connection_timeout=20, read_timeout=180)
            require(release.started and result.status_code in (200, 202))
    return operation


def recover_app(release, baseline, served, active):
    _, _, _, revision, _, prior, target = release.entry.split(":")
    require(prior == record_hash(baseline))
    old, old_id, old_digest = baseline.split("@")
    prefix = f"{served}@{active}@"
    if baseline.startswith(prefix):
        require(release.receipt is None or release.receipt == baseline)
        record = baseline
        observed = prior
    else:
        record = release.receipt
        require(isinstance(record, str) and APP_RECORD.fullmatch(record) and record.startswith(prefix))
        digest = record.split("@")[2]
        require(active != old_id)
        if served == old:
            require(digest == old_digest)
            observed = prior
        else:
            require(served == revision)
            observed = "d" + digest
    release.app_record = record
    release.reconcile(observed)


def app(release):
    baseline = site_tags()[1]["factoryApp"]
    require(APP_RECORD.fullmatch(baseline))
    prior_id = deployment()
    previous = smoke()
    require(previous is not None and prior_id == deployment())
    print(f"Verified served app {previous}")
    if release.recover:
        return recover_app(release, baseline, previous, prior_id)
    require(baseline.startswith(f"{previous}@{prior_id}@"))
    if previous == release.revision:
        with tempfile.TemporaryDirectory() as folder:
            expected = package(previous, Path(folder) / "app.zip")
            require(baseline.endswith("@" + expected.hex()))
    if previous != release.revision:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "app.zip"
            digest = package(release.revision, path)
            require(hashlib.sha256(path.read_bytes()).digest() == digest)
            release.before(record_hash(baseline), "d" + digest.hex())
            require(site_tags()[1]["factoryApp"] == baseline and deployment() == prior_id)
            operation = publish(release, path, digest)
            print("App upload acknowledged; awaiting active deployment and smoke verification.", flush=True)
            for _ in range(30):
                if smoke() == release.revision:
                    identity = deployment(operation)
                    require(identity != prior_id)
                    release.app_record = f"{release.revision}@{identity}@{digest.hex()}"
                    print(f"Verified served app {release.revision}")
                    break
                time.sleep(10)
            else:
                raise SystemExit("App verification failed.")
    release.finish()


def execute(kind, activate):
    release = None
    try:
        release = Release(kind)
        activate(release)
    except (SystemExit, OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError,
            RuntimeError, AzureError, OverflowError,
            KeyboardInterrupt):
        if release and release.clearing:
            raise SystemExit(f"{kind}: live state verified; journal transition unconfirmed. "
                             "Inspect recovery state before further work.") from None
        if release and release.recover:
            raise SystemExit(f"{kind}: recovery NOT verified. Further activation blocked.") from None
        if release and release.pending:
            state = "stopped before activation"
            if release.started:
                state = "partial activation" if release.changed and (release.attempting or release.remaining) else "uncertain activation"
            if release.changed:
                print("Confirmed changes: " + ", ".join(release.changed), flush=True)
            if release.attempting:
                print(f"Not confirmed: {release.attempting}", flush=True)
            if release.remaining:
                print("Not attempted: " + ", ".join(release.remaining), flush=True)
            raise SystemExit(f"{kind}: {state}; verification failed; recovery required.") from None
        raise SystemExit(f"{kind}: stopped before activation. Verify release evidence and recovery status.") from None


if __name__ == "__main__":
    execute("app", app)
