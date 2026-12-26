"""Build and verify app bytes from local Git objects. No checkout or deployment."""

import hashlib
import io
import os
import re
import subprocess
import time
import unicodedata
import zipfile


class PackageError(ValueError):
    """A safe failure message for the caller; never include paths or Git output."""


def _git(*args, data=None):
    # The package has fixed, literal inputs, independent of the caller's Git preferences.
    env = os.environ.copy()
    for key in ("GIT_ICASE_PATHSPECS", "GIT_GLOB_PATHSPECS", "GIT_NOGLOB_PATHSPECS"):
        env.pop(key, None)
    env.update(GIT_LITERAL_PATHSPECS="1", GIT_ALLOW_PROTOCOL="")
    try:
        return subprocess.run(
            ["git", "--no-pager", "--no-lazy-fetch", "--no-replace-objects", *args],
            env=env, input=data,
            capture_output=True, check=True, timeout=30,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        raise PackageError("Local package input unavailable.") from None


def _object(kind, oid):
    # cat-file can read a misplaced loose object without checking its ID.
    data = _git("cat-file", kind, oid)
    if _git("hash-object", "-t", kind, "--stdin", data=data).strip() != oid.encode():
        raise PackageError("Inconsistent local package input.")
    return data


def _key(name):
    for part in name.split("/"):
        stem = part.split(".")[0].rstrip().upper()
        # A short alias depends on the destination's existing directory entries.
        if len(stem) <= 8 and re.fullmatch(r"[^. ]+~[0-9]+(?:\.[^. ]{1,3})?", part):
            raise PackageError("Ambiguous short package name.")
        if (not part or len(part.encode("utf-8")) > 255 or part.endswith((" ", "."))
                or re.search(r'[<>:"\\|?*]', part)
                or any(unicodedata.category(char) in {"Cc", "Cf", "Zl", "Zp"} for char in part)
                or stem in {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
                or re.fullmatch(r"(?:COM|LPT)[1-9¹²³]", stem)):
            raise PackageError("Unsafe package path.")
    # Order combining marks before folding can turn a mark into a letter.
    return unicodedata.normalize("NFC", unicodedata.normalize("NFD", name).casefold())


def _sources(revision):
    tree = _git("ls-tree", "-rtz", "--full-tree", revision, "--", "product/app.py", "product/src")
    seen = set()
    files = {}
    for entry in tree.rstrip(b"\0").split(b"\0"):
        meta, path = entry.decode("utf-8").split("\t", 1)
        mode, kind, oid = meta.split()
        if path == "product" and mode == "040000" and kind == "tree":
            _object("tree", oid)
            continue
        if path not in ("product/app.py", "product/src") and not path.startswith("product/src/"):
            raise PackageError("Unexpected package input.")
        name = path.removeprefix("product/")
        key = _key(name)
        if key in seen:
            raise PackageError("Conflicting package paths.")
        seen.add(key)
        if mode == "040000" and kind == "tree" and name != "app.py":
            if not _object("tree", oid):
                raise PackageError("Empty package directory.")
            continue
        if mode not in ("100644", "100755") or kind != "blob" or name == "src":
            raise PackageError("Expected a regular file.")
        files[name] = oid
    if not {"app.py", "src/calculator.py"} <= files.keys():
        raise PackageError("Missing app or calculator.")
    return files


def build(revision: str) -> tuple[bytes, str]:
    """Return a ZIP and its lowercase SHA-256 hex digest."""
    if type(revision) is not str or not re.fullmatch("[0-9a-f]{40}", revision):
        raise PackageError("Expected a full commit ID.")
    # Check the resolved ID too: a ref can have a 40-character hexadecimal name.
    identity = _git("cat-file", "--batch-check=%(objectname) %(objecttype)", data=f"{revision}\n".encode())
    if identity != f"{revision} commit\n".encode():
        raise PackageError("Expected a local commit.")

    try:
        commit = _object("commit", revision)
        root = commit.split(b"\n", 1)[0].decode("ascii")
        if not re.fullmatch("tree [0-9a-f]{40}", root):
            raise PackageError("Invalid commit tree.")
        _object("tree", root[5:])
        files = _sources(revision)
        # Git show can read the parent even with the patch suppressed.
        seconds = int(_git("log", "--no-walk", "--no-patch", "--no-show-signature",
                           "--encoding=UTF-8", "--format=%ct", revision, "--"))
        stamp = time.gmtime(min(max(seconds, 315532800), 4354819198))[:6]  # ZIP years 1980-2107
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            for name in [*sorted(files), "version.txt"]:
                data = (revision + "\n").encode() if name == "version.txt" else _object("blob", files[name])
                info = zipfile.ZipInfo(name, stamp)
                info.create_system = 3  # Fixed Unix metadata, including when built on Windows.
                info.external_attr = 0o100644 << 16
                archive.writestr(info, data)
    except PackageError:
        raise
    except (ValueError, OverflowError, OSError, zipfile.LargeZipFile):
        raise PackageError("Could not package committed files.") from None
    payload = buffer.getvalue()
    return payload, hashlib.sha256(payload).hexdigest()


def verify(revision: str, payload: bytes, digest: str) -> bytes:
    """Return only the immutable bytes of a fresh, exactly matching build."""
    expected, checksum = build(revision)
    if type(payload) is not bytes or type(digest) is not str or payload != expected or digest != checksum:
        raise PackageError("Package verification failed.")
    return expected
