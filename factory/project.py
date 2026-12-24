"""The project the factory works on, as described in its factory.toml."""

import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

FACTORY = Path(__file__).resolve().parent

# The project can be another repo than the one the factory is in. Without PROJECT_DIR it is the same one.
ROOT = Path(os.environ.get("PROJECT_DIR") or FACTORY.parent).resolve()

# Names cannot start with a dot, so ".." and ".github" are refused.
FOLDER = re.compile(r"[A-Za-z0-9_][\w-]*(/[A-Za-z0-9_][\w-]*)*", re.ASCII)


@dataclass(frozen=True)
class Project:
    source: str
    tests: str
    releases: dict[str, list[str]] = field(default_factory=dict)

    def allows(self, path):
        """The factory may write only Python files directly inside the two folders."""
        source, tests = re.escape(self.source), re.escape(self.tests)
        allowed = rf"({source}/[a-z][a-z0-9_]*|{tests}/test_[a-z0-9_]+)\.py"
        return re.fullmatch(allowed, path) is not None


def real_path(root, path):
    """The full path, refused if a link leads somewhere else or if it is part of the factory itself."""
    expected = root.resolve() / path
    actual = (root / path).resolve()
    if actual != expected:
        raise ValueError(f"{path} is or goes through a link, which the factory.toml folders may not")
    if actual.is_relative_to(FACTORY):
        raise ValueError(f"{path} is part of the factory itself, which the factory.toml folders may not be")
    return actual


def read_project(root):
    project = parse_project((root / "factory.toml").read_text(encoding="utf-8"))
    for folder in (project.source, project.tests):
        real_path(root, folder)
    return project


def parse_project(text):
    """Validate configuration without resolving historical paths on today's filesystem."""
    settings = tomllib.loads(text)
    releases = settings.pop("releases", {})
    if not isinstance(releases, dict):
        raise ValueError("releases in factory.toml must be a table")
    for workflow, paths in releases.items():
        if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.ya?ml", workflow):
            raise ValueError("Each release in factory.toml must name a workflow file")
        if not isinstance(paths, list) or not paths or not all(
            isinstance(path, str) and re.fullmatch(r"[\w.-]+(?:/[\w.-]+)*/?", path)
            and not {".", ".."}.intersection(path.split("/"))
            for path in paths
        ):
            raise ValueError("Each release in factory.toml needs a list of relative files or folders")
    if settings.keys() != {"source", "tests"}:
        raise ValueError('factory.toml needs "source" and "tests", with optional "releases"')
    for name, folder in settings.items():
        if not isinstance(folder, str) or not FOLDER.fullmatch(folder):
            raise ValueError(f'"{name}" in factory.toml must be a folder such as "product/src"')
    if settings["source"] == settings["tests"]:
        raise ValueError('"source" and "tests" in factory.toml must be different folders')
    return Project(**settings, releases=releases)


PROJECT = read_project(ROOT)
