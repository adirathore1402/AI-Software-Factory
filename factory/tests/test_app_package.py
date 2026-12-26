import hashlib
import io
import subprocess
import zipfile
from pathlib import Path

import pytest

from app_package import PackageError, build, verify


def git(*args):
    return subprocess.run(["git", "--no-pager", "-c", "user.name=Test", "-c", "user.email=fixture",
                           *args], capture_output=True, check=True).stdout.decode().strip()


@pytest.fixture
def revision(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2025-01-02T03:04:06Z")
    git("init", "-b", "main")
    git("config", "core.autocrlf", "false")
    src = Path("product/src")
    (src / "nested").mkdir(parents=True)
    Path("product/app.py").write_bytes(b"raise AssertionError('not executed')\n")
    (src / "calculator.py").write_bytes(b"original\n")
    (src / "nested" / "data.bin").write_bytes(b"\0\xff")
    Path("product/version.txt").write_bytes(b"wrong")
    git("add", "product")
    git("commit", "-m", "baseline")
    return git("rev-parse", "HEAD")


def test_committed_bytes_only(revision, capsys):
    payload, digest = build(revision)
    Path("product/src/calculator.py").write_bytes(b"changed")
    Path("product/src/extra.py").touch()
    Path("product/app.py").unlink()
    assert build(revision) == (payload, digest)
    assert digest == hashlib.sha256(payload).hexdigest()
    verified = verify(revision, payload, digest)
    assert type(verified) is bytes and verified == payload
    with zipfile.ZipFile(io.BytesIO(verified)) as archive:
        assert sorted(archive.namelist()) == ["app.py", "src/calculator.py", "src/nested/data.bin", "version.txt"]
        assert archive.read("app.py") == b"raise AssertionError('not executed')\n"
        assert archive.read("version.txt") == (revision + "\n").encode()
        assert archive.read("src/calculator.py") == b"original\n"
        assert archive.read("src/nested/data.bin") == b"\0\xff"
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("setting", ["GIT_ICASE_PATHSPECS", "GIT_GLOB_PATHSPECS"])
def test_path_matching_preferences_do_not_change_package_inputs(revision, monkeypatch, setting):
    payload, digest = build(revision)
    monkeypatch.setenv(setting, "1")
    assert verify(revision, payload, digest) == payload


def test_log_output_encoding_does_not_change_snapshot(revision):
    payload, digest = build(revision)
    git("config", "i18n.logOutputEncoding", "UTF-16")
    assert verify(revision, payload, digest) == payload


def test_wrong_payload_digest_or_commit(revision):
    payload, digest = build(revision)
    git("commit", "--allow-empty", "-m", "same inputs")
    other = git("rev-parse", "HEAD")
    assert git("show", "-s", "--format=%ct", revision) == git("show", "-s", "--format=%ct", other)
    for candidate, checksum in [(payload[:-1] + b"x", digest), (payload, "0" * 64),
                                (bytearray(payload), digest), build(other)]:
        with pytest.raises(PackageError, match="verification failed"):
            verify(revision, candidate, checksum)


def test_package_needs_only_the_selected_snapshot_not_its_parent(revision):
    git("commit", "--allow-empty", "-m", "selected release")
    selected = git("rev-parse", "HEAD")
    payload, digest = build(selected)
    Path(".git", "objects", revision[:2], revision[2:]).rename(Path("unavailable-parent"))
    assert build(selected) == (payload, digest)
    assert verify(selected, payload, digest) == payload
    with pytest.raises(PackageError):
        build(revision)


def test_reject_non_commits_and_missing_objects(revision, capsys):
    for value in ("main", revision[:8], "A" * 40, "0" * 40, git("rev-parse", "HEAD^{tree}")):
        with pytest.raises(PackageError):
            build(value)
    payload, digest = build(revision)
    oid = git("rev-parse", "HEAD:product/app.py")
    Path(".git", "objects", oid[:2], oid[2:]).rename(Path("unavailable"))
    with pytest.raises(PackageError, match="input unavailable"):
        verify(revision, payload, digest)
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("target,other", [
    ("product/app.py", "product/src/calculator.py"),
    ("product/src", "product/src/nested"),
])
def test_reject_misplaced_object(revision, target, other):
    def loose(path):
        oid = git("rev-parse", "HEAD:" + path)
        return Path(".git", "objects", oid[:2], oid[2:])

    target_object = loose(target)
    replacement = loose(other).read_bytes()
    target_object.rename(Path("original"))
    target_object.write_bytes(replacement)
    with pytest.raises(PackageError, match="Inconsistent local package input"):
        build(revision)


def test_reject_canonically_equivalent_names_before_case_folding(revision):
    oid = git("rev-parse", "HEAD:product/app.py")
    for suffix in ("a\u0345\u0300", "a\u0300\u0345"):
        git("update-index", "--add", "--cacheinfo", "100644", oid, "product/src/" + suffix)
    git("commit", "-m", "equivalent names with reordered combining marks")
    with pytest.raises(PackageError, match="Conflicting"):
        build(git("rev-parse", "HEAD"))


def test_reject_empty_tree_instead_of_silently_omitting_it(revision):
    calculator = git("rev-parse", "HEAD:product/src/calculator.py")
    app = git("rev-parse", "HEAD:product/app.py")

    def tree(entries):
        return subprocess.run(["git", "mktree"], input=entries.encode(),
                              capture_output=True, check=True).stdout.strip().decode()

    src = tree(f"100644 blob {calculator}\tcalculator.py\n040000 tree {tree('')}\tempty\n")
    product = tree(f"100644 blob {app}\tapp.py\n040000 tree {src}\tsrc\n")
    root = tree(f"040000 tree {product}\tproduct\n")
    selected = git("commit-tree", root, "-m", "empty non-file input")
    with pytest.raises(PackageError):
        build(selected)


@pytest.mark.parametrize("path,mode", [
    ("app.py", None), ("src/calculator.py", None), ("src/calculator.py", "120000"),
    ("src/linked", "160000"), ("src/data.", "100644"), ("src/NUL.txt", "100644"),
    ("src/CONIN$", "100644"), ("src/ConOut$.txt", "100644"),
    ("src/CALCULATOR.py", "100644"), ("src/NESTED", "100644"),
    ("src/CALCUL~1.PY", "100644"), ("src/calcu\u200clator.py", "100644"),
    ("src/invalid\x7f.txt", "100644"), ("src/next\u0085line.txt", "100644"),
    ("src/line\u2028break", "100644"), ("src/paragraph\u2029break", "100644"),
    ("src/" + "a" * 256, "100644"),
])
def test_reject_invalid_tree(revision, path, mode):
    if mode is None:
        git("rm", "--cached", "product/" + path)
    else:
        git("config", "core.ignorecase", "false")
        git("config", "core.protectNTFS", "false")
        oid = revision if mode == "160000" else git("rev-parse", "HEAD:product/app.py")
        git("update-index", "--add", "--cacheinfo", mode, oid, "product/" + path)
    git("commit", "-m", "invalid package inputs")
    with pytest.raises(PackageError):
        build(git("rev-parse", "HEAD"))
