import pytest

import checks
import orchestrator
from project import Project, read_project


@pytest.fixture
def other_project(monkeypatch, tmp_path):
    """A project that keeps its files in other folders than this repo does."""
    project = Project(source="app/my-code", tests="checks")
    for module in (checks, orchestrator):
        monkeypatch.setattr(module, "PROJECT", project)
    monkeypatch.setattr(orchestrator, "ROOT", tmp_path)
    return project


def test_settings_are_read(tmp_path):
    (tmp_path / "factory.toml").write_text('source = "app/my-code"\ntests = "checks"\n', encoding="utf-8")
    assert read_project(tmp_path) == Project(source="app/my-code", tests="checks")


@pytest.mark.parametrize("settings", [
    'source = "src"',
    'source = "src"\ntests = "tests"\nextra = "x"',
    'source = "src"\ntests = "src"',
    'source = "src"\ntests = 1',
    *(f'source = {folder}\ntests = "tests"' for folder in (
        '""', '"/src"', '"src/"', '"../src"', '"src/../x"', '".github"', '"C:/src"', "'src\\x'", '"src\\n"',
    )),
])
def test_settings_that_are_refused(tmp_path, settings):
    (tmp_path / "factory.toml").write_text(settings, encoding="utf-8")
    with pytest.raises(ValueError, match="factory.toml"):
        read_project(tmp_path)


def test_the_factory_works_in_the_projects_own_folders(other_project):
    files = {
        "app/my-code/prices.py": "def double(price):\n    return price * 2\n",
        "checks/test_prices.py": "from prices import double\n\n\ndef test_double():\n    assert double(2) == 4\n",
    }
    assert all(other_project.allows(path) for path in files)
    assert not other_project.allows("product/src/prices.py")

    checks.check_safe_to_run(files)
    passed, output = checks.run_tests(files)
    assert passed, output

    orchestrator.save(files)
    assert orchestrator.read_files() == files
