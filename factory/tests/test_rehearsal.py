import importlib.util
import json
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing
from dataclasses import replace
from itertools import count
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from uuid import uuid4

import pytest

import rehearsal as r


@pytest.fixture
def local(monkeypatch):
    work = Path.cwd() / "scratch" / uuid4().hex
    work.mkdir(parents=True)
    # Keep real WSGI requests but remove scheduler noise from threshold tests.
    with monkeypatch.context() as patch:
        patch.chdir(work)
        patch.setattr(r, "time", SimpleNamespace(perf_counter_ns=count(step=10).__next__,
                                                 time_ns=r.time.time_ns))
        yield
    shutil.rmtree(work)


def cli(*args, success=False):
    result = subprocess.run([sys.executable, "-I", "-S", "-B", r.__file__, *args],
                            capture_output=True, timeout=10)
    assert result.returncode == (0 if success else 1) and not result.stderr
    report = json.loads(result.stdout)
    assert "Local rehearsal" in report["notice"] and "not deployment evidence" in report["notice"]
    return report


def router():
    with closing(sqlite3.connect(r.HOME / "state.db")) as db:
        return r.service(db), r.observe(db)


def test_only_ordered_exact_merged_main_releases(local):
    first, second = r.EVIDENCE
    docs = replace(first, run=51259456180, branch="docs", revision="other", merged=False,
                   deployment=("other", "skipped"), smoke=None)
    for invalid in [
        (), (first, docs), (second, first), (first, first), (first, second, first),
        (first, replace(second, merged=False)), (first, replace(second, branch="docs")),
        (first, replace(second, run=docs.run)), (first, replace(second, build=first.build)),
        (first, replace(second, run=float(second.run))),
        (replace(first, deployment=(r.OLD, "skipped")), second),
        (first, replace(second, smoke=None)), (first, replace(second, smoke=first.smoke)),
        (first, second, replace(first, smoke=(r.OLD, "failure"))),
    ]:
        assert r.rehearse(1, records=invalid)["outcome"] == "blocked"
    assert not r.HOME.exists()
    result = r.rehearse(1, records=(first, docs, second))
    assert result["outcome"] == "promoted"
    assert [release["run"] for release in result["releases"]] == [51253573716, 51419482839]


def test_local_only_and_no_private_input_logged(local):
    for options in (dict(destination="live"), dict(spend=True), dict(baseline="unknown"),
                    dict(trial="private"), dict(spend=0)):
        assert r.rehearse(1, **options)["outcome"] == "blocked"
    assert "private" not in json.dumps(cli("1", "private"))
    assert not r.HOME.exists()


@pytest.mark.parametrize("file", ["app.py", "src/calculator.py", "version.txt"])
def test_substitution_after_measurement_refused(local, monkeypatch, file):
    measure = r.measure

    def substitute(revision):
        runs = measure(revision)
        if revision == r.NEW:
            (r.HOME / revision / file).write_bytes(b"private")
        return runs

    monkeypatch.setattr(r, "measure", substitute)
    result = r.rehearse(1)
    assert result["candidate"]["total"] == 200 and result["outcome"] == "failed"
    assert router() == ((r.OLD, 0), (r.OLD, True))
    assert "private" not in json.dumps(result)
    with pytest.raises(ValueError):
        r.application(r.NEW)


def test_a_changed_sample_app_does_not_change_the_rehearsal(local, monkeypatch):
    factory = Path("copy/factory")
    shutil.copytree(r.SAVED_APP, factory / "rehearsal_app")
    shutil.copy(r.__file__, factory)
    product = Path("copy/product")
    (product / "src").mkdir(parents=True)
    (product / "app.py").write_text("raise RuntimeError\n")
    (product / "src/calculator.py").write_text("def average(a, b):\n    return (a + b) / 2\n")
    spec = importlib.util.spec_from_file_location("changed_app_rehearsal", factory / "rehearsal.py")
    changed = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, changed)
    spec.loader.exec_module(changed)
    changed.time = r.time
    assert changed.rehearse(1)["outcome"] == "promoted"


@pytest.mark.parametrize("used_before", [False, True])
@pytest.mark.parametrize("missing", [False, True])
@pytest.mark.parametrize("file", ["app.py", "src/calculator.py"])
def test_a_changed_or_missing_saved_file_blocks_before_running_the_app(local, monkeypatch, file, missing, used_before):
    if used_before:
        assert r.rehearse(1)["outcome"] == "promoted"
    saved = Path("saved")
    shutil.copytree(r.SAVED_APP, saved)
    if missing:
        (saved / file).unlink()
    else:
        data = (saved / file).read_bytes()
        (saved / file).write_bytes(data[:-2] + b"#" + data[-1:])
    monkeypatch.setattr(r, "SAVED_APP", saved)
    loaded = []
    monkeypatch.setattr(r, "application", loaded.append)
    assert r.rehearse(1)["outcome"] == "blocked"
    assert not loaded and r.HOME.exists() == used_before


def test_stamp_changed_while_loading_cannot_be_served(local, monkeypatch):
    r.HOME.mkdir(parents=True)
    r.stage(r.saved_packages())
    package = r.package

    def change_stamp(revision):
        parts = package(revision)
        (r.HOME / revision / "version.txt").write_text(r.OLD + "\n")
        return parts

    monkeypatch.setattr(r, "package", change_stamp)
    with pytest.raises(ValueError):
        r.application(r.NEW)


def test_package_replaced_during_route_update_cannot_commit(local):
    assert r.rehearse(1, "rollback")["outcome"] == "failed"
    with closing(sqlite3.connect(r.HOME / "state.db")) as db:
        def replace_at_update(statement):
            if statement.startswith("UPDATE service"):
                (r.HOME / r.NEW / "app.py").write_bytes(b"replacement")

        db.set_trace_callback(replace_at_update)
        report = r.promote(db, 2, "promote")
        assert report["outcome"] == "failed" and r.service(db) == (r.OLD, 2)


def samples(revision, ns):
    return [[r.Sample(query, ns, "ok", revision, answer) for query, answer in r.CASES]
            for _ in range(2)]


def test_190th_includes_failures_and_deadlines():
    old, new = samples(r.OLD, 10), samples(r.NEW, 15)
    for runs in (old, new):
        runs[0][0] = replace(runs[0][0], status="error", ns=100)
        runs[1][0] = replace(runs[1][0], status="timeout", ns=0)
    healthy = r.summarize(old, r.OLD)
    assert healthy == dict(total=200, failed=2, wrong=0, p95_ns=10)
    for i in range(1, 10):
        new[0][i] = replace(new[0][i], ns=16)
        candidate = r.summarize(new, r.NEW)
        assert candidate["p95_ns"] == (15 if i <= 8 else 16)
        assert r.passes(healthy, candidate) == (i <= 8)
    assert not r.passes(r.summarize(samples(r.OLD, 0), r.OLD), candidate)


def test_deadline_and_both_passes(local, monkeypatch):
    r.HOME.mkdir(parents=True)
    r.stage(r.saved_packages())
    assert [[s.query for s in run] for run in r.measure(r.NEW)] == [[q for q, _ in r.CASES]] * 2

    def timeout(environ, headers):
        raise TimeoutError

    query = r.CASES[0][0]
    assert r.request(timeout, query) == r.Sample(query, r.DEADLINE_NS, "timeout")
    monkeypatch.setattr(r.time, "perf_counter_ns", iter([5, 5 + r.DEADLINE_NS]).__next__)
    assert r.request(r.application(r.OLD), query) == r.Sample(query, r.DEADLINE_NS, "timeout")


def test_worker_scheduling_time_counts_toward_deadline(monkeypatch):
    clock = [0]

    class CompletesAtDeadline:
        def __init__(self, target, daemon):
            self.target = target

        def start(self):
            pass

        def join(self, timeout):
            clock[0] = r.DEADLINE_NS
            self.target()

        def is_alive(self):
            return False

    def app(environ, headers):
        headers("200 OK", [("X-Version", r.NEW)])
        return [b"<output>3</output>"]

    monkeypatch.setattr(r, "Thread", CompletesAtDeadline)
    monkeypatch.setattr(r.time, "perf_counter_ns", lambda: clock[0])
    query = r.CASES[0][0]
    assert r.request(app, query) == r.Sample(query, r.DEADLINE_NS, "timeout")


def test_stalled_request_returns_before_the_app_finishes(monkeypatch):
    released = Event()
    finished = Event()

    def stalled(environ, headers):
        released.wait(2)
        finished.set()
        return []

    monkeypatch.setattr(r, "DEADLINE_NS", 100_000_000)
    query = r.SMOKE[0]
    try:
        assert r.request(stalled, query) == r.Sample(query, r.DEADLINE_NS, "timeout")
        assert not finished.is_set()
    finally:
        released.set()
    assert finished.wait(2)


def test_unstarted_call_does_not_supply_a_measurement(monkeypatch):
    from threading import BoundedSemaphore

    monkeypatch.setattr(r, "_WORKERS", BoundedSemaphore(0))
    runs = samples(r.NEW, 10)
    runs[0][0] = r.request(None, r.CASES[0][0])
    summary = r.summarize(runs, r.NEW)
    assert summary["total"] == 199 and summary["p95_ns"] is None
    assert not r.passes(r.summarize(samples(r.OLD, 10), r.OLD), summary)


def test_incorrect_success_at_deadline_is_not_an_acceptable_timeout():
    runs = samples(r.NEW, 10)
    runs[1][-1] = replace(runs[1][-1], ns=r.DEADLINE_NS, answer="wrong")
    summary = r.summarize(runs, r.NEW)
    assert summary["failed"] == 1 and summary["wrong"] == 1
    assert not r.passes(r.summarize(samples(r.OLD, 10), r.OLD), summary)


@pytest.mark.parametrize("duration,expected", [(15, "promoted"), (16, "failed")])
def test_latency_gate_controls_the_actual_switch(local, monkeypatch, duration, expected):
    def measure(revision):
        runs = samples(revision, 10 if revision == r.OLD else duration)
        runs[0][0] = replace(runs[0][0], status="error")
        runs[1][0] = replace(runs[1][0], status="timeout", ns=0)
        return runs

    monkeypatch.setattr(r, "measure", measure)
    result = r.rehearse(1)
    assert result["outcome"] == expected
    assert result["healthy"]["failed"] == result["candidate"]["failed"] == 2
    assert router()[0] == ((r.NEW, 1) if expected == "promoted" else (r.OLD, 0))


@pytest.mark.parametrize("revision", [r.OLD, r.NEW])
@pytest.mark.parametrize("fault", ["three", "wrong", "missing", "wrong input", "missing duration"])
def test_either_bad_run_prevents_switch(local, monkeypatch, revision, fault):
    def measure(slot):
        runs = samples(slot, 10)
        if slot == revision:
            last = runs[1]
            if fault == "three":
                last[:3] = [replace(s, status="error") for s in last[:3]]
            elif fault == "wrong":
                last[-1] = replace(last[-1], answer="private")
            elif fault == "missing":
                last.pop()
            elif fault == "wrong input":
                last[0] = last[1]
            else:
                last[-1] = replace(last[-1], ns=None)
        return runs

    monkeypatch.setattr(r, "measure", measure)
    result = r.rehearse(1)
    assert result["outcome"] == "failed" and "private" not in json.dumps(result)
    assert router() == ((r.OLD, 0), (r.OLD, True))
    assert cli("1") == result


def test_failed_trial_cannot_reuse_stale_predecessor_smoke(local, monkeypatch):
    measure = r.measure

    def lose_predecessor(revision):
        runs = measure(revision)
        if revision == r.NEW:
            (r.HOME / r.OLD / "version.txt").unlink()
            runs[-1].pop()
        return runs

    monkeypatch.setattr(r, "measure", lose_predecessor)
    result = r.rehearse(1)
    assert result["outcome"] == "incident" and result["served"] is None
    assert not result["smoke_ok"] and result["smoke_result"] is None
    (r.HOME / r.OLD / "version.txt").write_bytes((r.OLD + "\n").encode())
    assert cli("1") == result and cli("2")["outcome"] == "blocked"
    assert router() == ((r.OLD, 0), (r.OLD, True))


def test_switched_app_replay_and_rollback(local):
    failed = r.rehearse(1, "rollback")
    assert failed["outcome"] == "failed" and failed["failed_revision"] == r.OLD
    assert 0 <= failed["recovery_ns"] < 300_000_000_000 and not failed["slow_recovery"]
    assert router() == ((r.OLD, 2), (r.OLD, True))
    promoted = r.rehearse(2)
    assert promoted["outcome"] == "promoted" and promoted["served"] == r.NEW and promoted["smoke_ok"]
    assert failed["smoke_result"] == promoted["smoke_result"] == "5"
    for key in ("healthy", "candidate"):
        assert promoted[key] == dict(total=200, failed=0, wrong=0, p95_ns=10)
    assert cli("2", success=True) == promoted and cli("1") == failed
    assert r.rehearse(3)["outcome"] == "blocked"
    assert router() == ((r.NEW, 3), (r.NEW, True))


@pytest.mark.parametrize("recovery", ["ok", "wrong", "unavailable"])
def test_wrong_candidate_answer_requires_verified_recovery(local, monkeypatch, recovery):
    observe = r.observe

    def fault(db):
        revision, correct = observe(db)
        _, switches = r.service(db)
        if switches == 1 or (switches == 2 and recovery == "wrong"):
            return revision, False
        if switches == 2 and recovery == "unavailable":
            return None, False
        return revision, correct

    monkeypatch.setattr(r, "observe", fault)
    result = r.rehearse(1)
    assert result["failed_revision"] == r.NEW and not result["failed_smoke_ok"]
    if recovery == "ok":
        assert result["outcome"] == "failed" and result["smoke_result"] == "5"
    else:
        assert result["outcome"] == "incident" and result["recovery_ns"] is None
        assert cli("2")["outcome"] == "blocked"


def test_wrong_recovery_revision_despite_correct_answer_latches_incident(local):
    result = r.rehearse(1, "incident")
    assert result["served"] == r.NEW and result["smoke_ok"] and result["recovery_ns"] is None
    assert result["outcome"] == "incident" and cli("1") == result
    assert cli("2")["outcome"] == "blocked"
    assert router() == ((r.OLD, 2), (r.OLD, True))


@pytest.mark.parametrize("failure", [OSError, sqlite3.OperationalError])
def test_switch_acknowledgement_lost_after_commit(local, monkeypatch, failure):
    switch = r.switch

    def lose_response(db, revision):
        switch(db, revision)
        if revision == r.NEW:
            raise failure("private")

    monkeypatch.setattr(r, "switch", lose_response)
    result = r.rehearse(1)
    assert result["outcome"] == "failed" and result["smoke_result"] == "5"
    assert result["served"] == r.OLD and 0 <= result["recovery_ns"] < 300_000_000_000
    assert cli("1") == result and router() == ((r.OLD, 2), (r.OLD, True))


def test_failed_restoration_write_latches_incident(local, monkeypatch):
    switch = r.switch

    def fail_restore(db, revision):
        if revision == r.OLD:
            raise sqlite3.OperationalError("private")
        switch(db, revision)

    monkeypatch.setattr(r, "switch", fail_restore)
    result = r.rehearse(1, "rollback")
    assert result["outcome"] == "incident" and result["recovery_ns"] is None
    assert "private" not in json.dumps(result)
    assert cli("2")["outcome"] == "blocked" and router()[0] == (r.NEW, 1)


def test_restart_observes_before_recovery_and_never_starts_second_run(local):
    assert r.rehearse(1, "interrupt")["outcome"] == "switching"
    assert router() == ((r.NEW, 1), (r.NEW, True))
    result = cli("2")
    assert result["run"] == 1 and result["restart_observed"] == r.NEW
    assert result["outcome"] == "failed" and result == cli("1")
    assert router() == ((r.OLD, 2), (r.OLD, True))


@pytest.mark.parametrize("switches", [0, 3])
def test_restart_refuses_route_inconsistent_with_saved_intent(local, switches):
    assert r.rehearse(1, "interrupt")["switches"] == 1
    with closing(sqlite3.connect(r.HOME / "state.db")) as db:
        db.execute("UPDATE service SET switches=?", (switches,))
        db.commit()
    result = cli("2")
    assert result["outcome"] == "incident" and result["restart_observed"] == r.NEW
    assert result["recovery_ns"] is None and cli("3")["outcome"] == "blocked"
    assert router() == ((r.NEW, switches), (r.NEW, True))


def test_changed_completed_result_is_neither_replayed_nor_used_to_authorize_a_switch(local):
    assert r.rehearse(1, "rollback")["outcome"] == "failed"
    with closing(sqlite3.connect(r.HOME / "state.db")) as db:
        report = json.loads(db.execute("SELECT report FROM runs WHERE run=1").fetchone()[0])
        report["next_action"] = "private"
        db.execute("UPDATE runs SET report=? WHERE run=1", (json.dumps(report),))
        db.commit()
    for run in ("1", "2"):
        result = cli(run)
        assert result["outcome"] == "blocked" and "private" not in json.dumps(result)
    assert router()[0] == (r.OLD, 2)


@pytest.mark.parametrize("field,value", [("run", 2), ("outcome", "promoted"), ("releases", [])])
def test_conflicting_interrupted_record_cannot_switch(local, field, value):
    assert r.rehearse(1, "interrupt")["outcome"] == "switching"
    with closing(sqlite3.connect(r.HOME / "state.db")) as db:
        report = json.loads(db.execute("SELECT report FROM runs WHERE run=1").fetchone()[0])
        report[field] = value
        db.execute("UPDATE runs SET report=? WHERE run=1", (json.dumps(report),))
        db.commit()
    assert cli("2")["outcome"] == "blocked"
    assert router()[0] == (r.NEW, 1)


def test_unavailable_restoration_after_restart_blocks_more_switches(local):
    r.rehearse(1, "interrupt")
    (r.HOME / r.OLD / "version.txt").unlink()
    result = cli("1")
    assert result["outcome"] == "incident" and result["recovery_ns"] is None
    assert cli("2")["outcome"] == "blocked"
    assert router() == ((r.NEW, 1), (r.NEW, True))


def test_interrupt_after_restoration_preserves_failure_clock(local, monkeypatch):
    switch = r.switch

    def interrupt(db, revision):
        switch(db, revision)
        if revision == r.OLD:
            raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(r, "switch", interrupt)
        patch.setattr(r.time, "time_ns", lambda: 10)
        with pytest.raises(KeyboardInterrupt):
            r.rehearse(1, "rollback")
    monkeypatch.setattr(r.time, "time_ns", lambda: 300_000_000_010)
    result = r.rehearse(1)
    assert result["restart_observed"] == r.OLD and result["slow_recovery"]
    assert result["recovery_ns"] == 300_000_000_000 and result["outcome"] == "failed"
    assert router() == ((r.OLD, 2), (r.OLD, True))


def test_interrupt_before_restoration_preserves_failure_clock(local, monkeypatch):
    def crash(db, report, observed):
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(r, "recover", crash)
        patch.setattr(r.time, "time_ns", lambda: 10)
        with pytest.raises(KeyboardInterrupt):
            r.rehearse(1, "rollback")
    monkeypatch.setattr(r.time, "time_ns", lambda: 300_000_000_010)
    result = r.rehearse(2)
    assert result["recovery_ns"] == 300_000_000_000 and result["slow_recovery"]
    assert result["failed_revision"] == r.OLD and result["restart_observed"] == r.NEW
    assert result["outcome"] == "failed" and cli("1") == result
    assert router() == ((r.OLD, 2), (r.OLD, True))


def test_unavailable_router_after_interruption_latches_incident(local):
    assert r.rehearse(1, "interrupt")["switches"] == 1
    with closing(sqlite3.connect(r.HOME / "state.db")) as db:
        db.execute("DELETE FROM service")
        db.commit()
    result = cli("2")
    assert result["outcome"] == "incident" and result["run"] == 1
    assert result["served"] is None and not result["smoke_ok"] and result["switches"] is None
    assert result["candidate"]["total"] == 200 and result["recovery_ns"] is None
    assert cli("1") == result
    with closing(sqlite3.connect(r.HOME / "state.db")) as db:
        db.execute("INSERT INTO service VALUES (?, 1)", (r.NEW,))
        db.commit()
    assert cli("3")["outcome"] == "blocked"
    assert router() == ((r.NEW, 1), (r.NEW, True))


@pytest.mark.parametrize("revision", [r.OLD, r.NEW])
def test_route_lost_on_commit_immediately_records_incident(local, monkeypatch, revision):
    original = r.switch

    def lose_route(db, target):
        original(db, target)
        if target == revision:
            db.execute("DELETE FROM service")
            db.commit()

    monkeypatch.setattr(r, "switch", lose_route)
    result = r.rehearse(1, "rollback")
    assert result["outcome"] == "incident" and result["run"] == 1
    assert result["switches"] is None and result["served"] is None and not result["smoke_ok"]
    assert result["candidate"]["total"] == 200 and result["recovery_ns"] is None
    assert cli("1") == result and cli("2")["outcome"] == "blocked"


def test_restart_cannot_switch_on_unavailable_observation(local):
    assert r.rehearse(1, "interrupt")["switches"] == 1
    (r.HOME / r.NEW / "version.txt").unlink()
    result = cli("2")
    assert result["outcome"] == "incident" and result["restart_observed"] is None
    assert result["switches"] == 1 and result["recovery_ns"] is None
    assert cli("1") == result and cli("3")["outcome"] == "blocked"
    assert router()[0] == (r.NEW, 1)


def test_exclusive_even_across_route_commit(local, monkeypatch):
    switch = r.switch

    def compete(db, revision):
        switch(db, revision)
        assert cli("2")["outcome"] == "blocked"

    monkeypatch.setattr(r, "switch", compete)
    assert r.rehearse(1)["outcome"] == "promoted"
    assert router() == ((r.NEW, 1), (r.NEW, True))
