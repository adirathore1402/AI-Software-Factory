"""Private SPEC-045 rehearsal. No listener, external release lookup or deployment."""

import builtins
import hashlib
import json
import re
import sqlite3
import sys
import time
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from threading import BoundedSemaphore, Thread
from types import ModuleType


NOTICE = "Local rehearsal only; not deployment evidence or permission to release."
# The approved files, not the current app. They stay as they are when product/ changes.
SAVED_APP = Path(__file__).resolve().with_name("rehearsal_app")
HOME = Path("scratch/rehearsal")
OLD = "f4700663a69b3b07aa6c81d2dc5cda422f16ca27"
NEW = "8509b81a7cb59b0ca25de62f9bfe2928cd02b43a"
DIGEST = {
    OLD: "2721ea3fa7f53ee4b6ba74111c5ff5c336d52d450ffb705b69e0882944320d2d",
    NEW: "2bc1cbdb88f722f88380838de69dbb6b6143c059029c77a5e78c9b96e5f3132f",
}
FILES = ("version.txt", "app.py", "src/calculator.py")
DEADLINE_NS = 1_000_000_000
_WORKERS = BoundedSemaphore(3)
CASES = tuple((f"operation=add&a={i}&b=3", str(i + 3)) for i in range(100))
SMOKE = CASES[2]


@dataclass(frozen=True)
class Release:
    run: int
    revision: str
    branch: str
    merged: bool
    build: tuple[str, str]
    deployment: tuple[str, str]
    smoke: tuple[str, str] | None


# Reviewed offline Release records, in merge order. Not inferred from workflow status.
EVIDENCE = (
    Release(51253573716, OLD, "main", True, (OLD, "success"), (OLD, "success"), (OLD, "success")),
    Release(51419482839, NEW, "main", True, (NEW, "success"), (NEW, "success"), (NEW, "success")),
)


def verified(records):
    if not isinstance(records, (list, tuple)):
        return False
    selected = []
    for record in records:
        if not isinstance(record, Release) or type(record.run) is not int:
            return False
        if (record.branch != "main" and record.run not in (51253573716, 51419482839)
                and record.revision not in (OLD, NEW)):
            continue
        check = (record.revision, "success")
        if (record.branch != "main" or record.merged is not True or
                (record.build, record.deployment, record.smoke) != (check, check, check)):
            return False
        selected.append((record.run, record.revision))
    return selected == [(51253573716, OLD), (51419482839, NEW)]


def regular(path):
    if path.is_symlink() or path.is_junction() or (path.exists() and not (path.is_file() or path.is_dir())):
        raise ValueError("not local")
    return path


def verify(revision, parts):
    if revision not in DIGEST or parts[0] != (revision + "\n").encode():
        raise ValueError("unknown version")
    if hashlib.sha256(b"\0".join(parts)).hexdigest() != DIGEST[revision]:
        raise ValueError("unapproved package")


def saved_packages():
    regular(SAVED_APP)
    regular(SAVED_APP / "src")
    sources = [regular(SAVED_APP / name).read_bytes().replace(b"\r\n", b"\n") for name in FILES[1:]]
    packages = {revision: [(revision + "\n").encode(), *sources] for revision in (OLD, NEW)}
    for revision, parts in packages.items():
        verify(revision, parts)
    return packages


def stage(packages):
    for revision, parts in packages.items():
        slot = HOME / revision
        slot.mkdir()
        (slot / "src").mkdir()
        for name, data in zip(FILES, parts):
            (slot / name).write_bytes(data)


def package(revision):
    if revision not in DIGEST:
        raise ValueError("unknown slot")
    slot = regular(HOME / revision)
    regular(slot / "src")
    if ({p.name for p in slot.iterdir()} != {"version.txt", "app.py", "src"} or
            list((slot / "src").iterdir()) != [slot / FILES[2]]):
        raise ValueError("unexpected package contents")
    parts = tuple(regular(slot / name).read_bytes() for name in FILES)
    verify(revision, parts)
    return parts


def application(revision):
    """Execute only the exact bytes just hashed, never imports from a slot or stale .pyc."""
    _, page, source = package(revision)
    calculator = ModuleType("calculator")
    exec(source, vars(calculator))

    def load(name, *args):
        if name == "calculator":
            return calculator
        return builtins.__import__(name, *args)

    namespace = {"__file__": str(HOME / revision / "app.py"),
                 "__builtins__": dict(vars(builtins), __import__=load)}
    exec(page, namespace)
    if namespace["VERSION"] != revision:
        raise ValueError("served stamp changed during load")
    return namespace["app"]


@dataclass(frozen=True)
class Sample:
    query: str
    ns: int
    status: str
    version: str = ""
    answer: str = ""


def request(app, query):
    # Bound both the waiter and the number of stalled, read-only WSGI calls.
    result = []

    def run():
        try:
            result.append(_sample(app, query, started))
        finally:
            _WORKERS.release()

    if not _WORKERS.acquire(blocking=False):
        return Sample(query, 0, "not_started")
    started = time.perf_counter_ns()
    worker = Thread(target=run, daemon=True)
    try:
        worker.start()
    except RuntimeError:
        _WORKERS.release()
        return Sample(query, 0, "not_started")
    worker.join(DEADLINE_NS / 1_000_000_000)
    if worker.is_alive():
        return Sample(query, DEADLINE_NS, "timeout")
    return result[0] if result else Sample(query, 0, "incomplete")


def _sample(app, query, started):
    response = {}

    def headers(status, fields):
        response.update(status=status, version=dict(fields).get("X-Version", ""))

    try:
        body = b"".join(app({"QUERY_STRING": query}, headers))
    except TimeoutError:
        return Sample(query, DEADLINE_NS, "timeout")
    except Exception:
        return Sample(query, min(DEADLINE_NS, time.perf_counter_ns() - started), "error")
    elapsed = time.perf_counter_ns() - started
    if elapsed >= DEADLINE_NS:
        return Sample(query, DEADLINE_NS, "timeout")
    if not response.get("status", "").startswith("2"):
        return Sample(query, elapsed, "error")
    outputs = re.findall(rb"<output>([^<]*)</output>", body)
    answer = outputs[0].decode("ascii", "replace") if len(outputs) == 1 else ""
    return Sample(query, elapsed, "ok", response["version"], answer)


def measure(revision):
    app = application(revision)
    return [[request(app, query) for query, _ in CASES] for _ in range(2)]


def summarize(runs, revision):
    durations = []
    failures = wrong = 0
    complete = len(runs) == 2
    for run in runs:
        complete &= len(run) == 100
        for (query, expected), sample in zip(CASES, run):
            if (not isinstance(sample, Sample) or sample.query != query or
                    type(sample.ns) is not int or sample.ns < 0 or
                    sample.status not in ("ok", "error", "timeout")):
                complete = False
                continue
            timeout = sample.status == "timeout" or sample.ns >= DEADLINE_NS
            durations.append(DEADLINE_NS if timeout else sample.ns)
            if timeout or sample.status == "error":
                failures += 1
            if sample.status == "ok" and (sample.version, sample.answer) != (revision, expected):
                wrong += 1
    return {"total": len(durations), "failed": failures, "wrong": wrong,
            "p95_ns": sorted(durations)[189] if complete else None}


def passes(healthy, candidate):
    return (all(m["total"] == 200 and m["p95_ns"] is not None and
                m["failed"] <= 2 and not m["wrong"] for m in (healthy, candidate))
            and healthy["p95_ns"] > 0 and candidate["p95_ns"] * 2 <= healthy["p95_ns"] * 3)


def service(db):
    (row,) = db.execute("SELECT revision, switches FROM service")
    if type(row[1]) is not int or row[1] < 0:
        raise ValueError("invalid switch count")
    return row


def observe(db):
    """Read through the durable router, not the intended target."""
    try:
        sample = request(application(service(db)[0]), SMOKE[0])
        if sample.status == "ok" and sample.version in DIGEST:
            return sample.version, sample.answer == SMOKE[1]
    except (ValueError, OSError, sqlite3.Error):
        pass
    return None, False


def switch(db, revision):
    package(revision)
    db.execute("UPDATE service SET revision=?, switches=switches+1", (revision,))
    # Still inside the transaction: a changed package must not commit the route.
    package(revision)
    db.commit()


def save(db, report, outcome, action):
    try:
        switches = service(db)[1]
    except (ValueError, sqlite3.Error):
        if outcome != "incident":
            raise
        switches = None
    report.update(outcome=outcome, next_action=action, switches=switches,
                  smoke_result=SMOKE[1] if report["smoke_ok"] else None)
    payload = json.dumps(report)
    db.execute("INSERT OR REPLACE INTO runs VALUES (?, ?, ?, ?)",
               (report["run"], outcome, payload, hashlib.sha256(payload.encode()).digest()))
    db.commit()
    return report


def incident(db, report):
    return save(db, report, "incident", "Stop switches; investigate local service.")


def observed_route(db, report):
    try:
        return service(db)[0]
    except (ValueError, sqlite3.Error):
        report.update(served=None, smoke_ok=False)
        return None


def failed_trial(db, report, action):
    report["served"], report["smoke_ok"] = observe(db)
    if report["served"] != OLD or not report["smoke_ok"]:
        return incident(db, report)
    return save(db, report, "failed", action)


def mark_failure(db, report):
    if report["detected_ns"] is None:
        report["detected_ns"] = time.time_ns()
        save(db, report, "recovering", "Verify predecessor.")


def recover(db, report, observed):
    route = observed_route(db, report)
    if route not in (OLD, NEW):
        return incident(db, report)
    if route == NEW:
        try:
            switch(db, OLD)
        except (OSError, ValueError, sqlite3.Error):
            db.rollback()
            report["restore_acknowledged"] = False
        observed = observe(db)
    if report["trial"] == "incident":
        observed = NEW, observed[1]
    report["served"], report["smoke_ok"] = observed
    if observed_route(db, report) != OLD or observed != (OLD, True):
        return incident(db, report)
    elapsed = time.time_ns() - report["detected_ns"]
    if elapsed < 0:
        return incident(db, report)
    report.update(recovery_ns=elapsed, slow_recovery=elapsed >= 300_000_000_000)
    return save(db, report, "failed", "Investigate slow recovery." if report["slow_recovery"]
                else "Predecessor verified; review failed promotion.")


def release_records():
    return [dict(run=r.run, revision=r.revision, sha256=DIGEST[r.revision]) for r in EVIDENCE]


def recorded(run, outcome, payload, checksum):
    if not isinstance(payload, str) or hashlib.sha256(payload.encode()).digest() != checksum:
        raise ValueError("changed local rehearsal record")
    report = json.loads(payload)
    if (not isinstance(report, dict) or type(report.get("run")) is not int or report["run"] != run
            or report.get("outcome") != outcome or report.get("notice") != NOTICE
            or report.get("releases") != release_records()):
        raise ValueError("conflicting local rehearsal record")
    return report


def promote(db, run, trial):
    previous = pending = None
    completed_switches = 0
    unresolved = False
    for row in db.execute("SELECT run, outcome, report, checksum FROM runs"):
        record = recorded(*row)
        outcome = record["outcome"]
        if outcome in ("switching", "recovering"):
            if pending is not None:
                raise ValueError("multiple unfinished switches")
            pending = record
        elif outcome in ("promoted", "failed", "blocked", "incident"):
            if outcome != "incident" or record["switches"] is not None:
                completed_switches = max(completed_switches, record["switches"])
            unresolved |= outcome == "incident"
            if record["run"] == run:
                previous = record
        else:
            raise ValueError("unknown state")
    if previous is not None:
        return previous
    try:
        route, switches = service(db)
    except (sqlite3.Error, ValueError):
        if pending is None:
            raise
        pending.update(restart_observed=None, served=None, smoke_ok=False)
        return incident(db, pending)
    if pending is not None:
        report = pending
        observed = observe(db)
        report["restart_observed"] = observed[0]
        report["served"], report["smoke_ok"] = observed
        # Between durable intent and the next report, at most one route update can commit.
        saved = report["switches"]
        allowed = set()
        if saved == completed_switches:
            allowed.add((OLD, saved))
            if report["outcome"] == "switching":
                allowed.add((NEW, saved + 1))
        elif report["outcome"] == "recovering" and saved == completed_switches + 1:
            allowed = {(NEW, saved), (OLD, saved + 1)}
        if (unresolved or completed_switches % 2 or (route, switches) not in allowed
                or observed[0] != route):
            return incident(db, report)
        mark_failure(db, report)
        return recover(db, report, observed)

    if switches != completed_switches or route != (NEW if switches % 2 else OLD):
        raise ValueError("route conflicts with completed rehearsal")
    report = dict(notice=NOTICE, run=run, trial=trial, detected_ns=None, recovery_ns=None,
                  slow_recovery=None, healthy=None, candidate=None, served=None, smoke_ok=False,
                  releases=release_records())
    if unresolved:
        return save(db, report, "blocked", "Resolve local incident first.")
    report["served"], report["smoke_ok"] = observe(db)
    if report["served"] != OLD or not report["smoke_ok"]:
        return save(db, report, "blocked", "A healthy predecessor must be serving.")
    try:
        report["healthy"] = summarize(measure(OLD), OLD)
        report["candidate"] = summarize(measure(NEW), NEW)
        if not passes(report["healthy"], report["candidate"]):
            return failed_trial(db, report, "Review trial measurements.")
        report.update(served=None, smoke_ok=False)
        save(db, report, "switching", "Observe service before resuming.")
        report["served"], report["smoke_ok"] = observe(db)
        if report["served"] != OLD or not report["smoke_ok"]:
            return incident(db, report)
        report.update(served=None, smoke_ok=False)
    except (ValueError, OSError):
        return failed_trial(db, report, "Check pinned packages.")
    try:
        switch(db, NEW)
    except (ValueError, OSError, sqlite3.Error):
        # A missing acknowledgement does not tell us whether the route committed.
        report.update(detected_ns=time.time_ns(), switch_acknowledged=False)
        db.rollback()
        if observed_route(db, report) not in (OLD, NEW):
            return incident(db, report)
        save(db, report, "recovering", "Verify predecessor.")
        return recover(db, report, observe(db))
    route = observed_route(db, report)
    if route not in (OLD, NEW):
        return incident(db, report)
    if trial == "interrupt":
        return dict(report, switches=service(db)[1])
    observed = observe(db)
    if trial in ("rollback", "incident"):
        observed = OLD, observed[1]
    report["served"], report["smoke_ok"] = observed
    if observed_route(db, report) == NEW and observed == (NEW, True):
        return save(db, report, "promoted", "Review local results only.")
    report.update(failed_revision=observed[0], failed_smoke_ok=observed[1])
    mark_failure(db, report)
    return recover(db, report, observed)


def rehearse(run, trial="promote", *, baseline=OLD, destination="local", spend=False, records=EVIDENCE):
    refused = dict(notice=NOTICE, outcome="blocked", next_action="Check local rehearsal inputs.")
    if (type(run) is not int or not 1 <= run <= 999999 or
            trial not in ("promote", "rollback", "interrupt", "incident") or
            baseline != OLD or destination != "local" or spend is not False or not verified(records)):
        return refused
    try:
        packages = saved_packages()
        regular(HOME.parent).mkdir(exist_ok=True, mode=0o700)
        fresh = not regular(HOME).exists()
        if fresh:
            HOME.mkdir(mode=0o700)
        path = regular(HOME / "state.db")
        if not fresh and not path.is_file():
            return refused
        with closing(sqlite3.connect(path, timeout=0)) as db:
            # Retain the process lock across durable intent, route and result commits.
            db.execute("PRAGMA locking_mode=EXCLUSIVE")
            db.execute("BEGIN EXCLUSIVE")
            if fresh:
                stage(packages)
                db.execute("CREATE TABLE service(revision TEXT, switches INTEGER)")
                db.execute("INSERT INTO service VALUES (?, 0)", (OLD,))
                db.execute("CREATE TABLE runs(run INTEGER PRIMARY KEY, outcome TEXT, report TEXT, checksum BLOB)")
                db.commit()
            return promote(db, run, trial)
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError):
        return dict(refused, next_action="Check local lock, packages and journal; retry to reconcile.")


if __name__ == "__main__":
    args = sys.argv[1:]
    number = int(args[0]) if len(args) in (1, 2) and re.fullmatch("[1-9][0-9]{0,5}", args[0]) else 0
    result = rehearse(number, args[1] if len(args) == 2 else "promote")
    print(json.dumps(result))
    sys.exit(0 if result["outcome"] == "promoted" else 1)
