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
    *(f'source = "src"\ntests = "tests"\n{bad}' for bad in (
        'releases = []', '[releases]\n"--help.yml" = ["src/"]', '[releases]\n"job.yml" = "src/"',
        '[releases]\n"job.yml" = ["../src/"]', '[releases]\n"job.yml" = []',
    )),
    *(f'source = {folder}\ntests = "tests"' for folder in (
        '""', '"/src"', '"src/"', '"../src"', '"src/../x"', '".github"', '"C:/src"', "'src\\x'", '"src\\n"',
    )),
])
def test_settings_that_are_refused(tmp_path, settings):
    (tmp_path / "factory.toml").write_text(settings, encoding="utf-8")
    with pytest.raises(ValueError, match="factory.toml"):
        read_project(tmp_path)


@pytest.fixture
def factory_folder(monkeypatch, tmp_path):
    folder = tmp_path / "factory"
    (folder / "inner").mkdir(parents=True)
    (folder / "checks.py").write_text("SAFE = True\n", encoding="utf-8")
    monkeypatch.setattr("project.FACTORY", folder.resolve())
    return folder


def link(path, target):
    try:
        path.symlink_to(target, target_is_directory=target.is_dir())
    except OSError:
        pytest.skip("This computer does not allow links")


@pytest.mark.parametrize("settings", [
    'source = "factory"\ntests = "tests"',
    'source = "factory/inner"\ntests = "tests"',
    'source = "src"\ntests = "factory"',
])
def test_the_factorys_own_folder_is_refused(factory_folder, tmp_path, settings):
    (tmp_path / "factory.toml").write_text(settings, encoding="utf-8")
    with pytest.raises(ValueError, match="part of the factory itself"):
        read_project(tmp_path)


def test_a_folder_that_links_to_the_factory_is_refused(factory_folder, tmp_path):
    link(tmp_path / "src", factory_folder)
    (tmp_path / "factory.toml").write_text('source = "src"\ntests = "tests"', encoding="utf-8")
    with pytest.raises(ValueError, match="link"):
        read_project(tmp_path)


def test_nothing_is_saved_into_the_factory(other_project, factory_folder):
    with pytest.raises(ValueError, match="part of the factory itself"):
        orchestrator.save({"factory/checks.py": "SAFE = False\n"})
    assert (factory_folder / "checks.py").read_text(encoding="utf-8") == "SAFE = True\n"


def test_nothing_is_saved_through_a_link(other_project, factory_folder, tmp_path):
    (tmp_path / "checks").mkdir()
    link(tmp_path / "checks" / "test_prices.py", factory_folder / "checks.py")
    with pytest.raises(ValueError, match="link"):
        orchestrator.save({"checks/test_prices.py": "SAFE = False\n"})
    assert (factory_folder / "checks.py").read_text(encoding="utf-8") == "SAFE = True\n"


def test_nothing_is_read_through_a_link(other_project, tmp_path):
    private = tmp_path / "private.txt"
    private.write_text("not for the agents", encoding="utf-8")
    source = tmp_path / other_project.source
    source.mkdir(parents=True)
    link(source / "notes.py", private)
    with pytest.raises(ValueError, match="link"):
        orchestrator.read_files()


def test_the_agents_are_told_the_projects_folders(other_project):
    messages = []

    def ask(agent, message):
        messages.append((agent, message))
        return {
            "Security-Guard": "DECISION: ALLOW",
            "Planner": "1. Do it",
            "Developer": '{"files": [{"path": "app/my-code/prices.py", "content": "PRICE = 1\\n"}], "notes": "x"}',
        }[agent]

    with pytest.raises(orchestrator.RetriesExhausted, match="after 3 retries") as stopped:
        orchestrator.build(ask, "Add a price", {})
    assert "no tests ran" not in str(stopped.value)
    assert "no tests ran" in messages[-2][1].partition("Problems to fix:\n")[2]

    told = [(agent, message.partition("\n")[0]) for agent, message in messages if agent != "Planner"]
    folders = "Project folders: code in app/my-code/, tests in checks/"
    assert told == [("Security-Guard", folders)] + [("Developer", folders), ("Security-Guard", folders)] * 4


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
