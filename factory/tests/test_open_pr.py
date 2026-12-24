import hashlib
import json
import os
import re
import subprocess
import sys

import pytest

from checks import Problem
from open_pr import description
from product_request import ready_request
from project import FACTORY


@pytest.fixture
def ready():
    return {
        "repository": {"full_name": "owner/project", "owner": {"id": 9}},
        "action": "labeled", "label": {"name": "ready"}, "sender": {"id": 9},
        "issue": {"id": 32, "number": 7, "user": {"id": 9}, "title": "Add double", "body": "Double \u00e9\r\n"},
    }


@pytest.mark.parametrize("field", ["sender", "author", "repository", "number", "label", "secret", "pr"])
def test_wrong_request_stops_before_publication(ready, field, tmp_path, monkeypatch):
    if field == "sender":
        ready["sender"]["id"] = 8
    elif field == "author":
        ready["issue"]["user"]["id"] = 8
    elif field == "repository":
        ready["repository"]["full_name"] = "owner/other"
    elif field == "number":
        ready["issue"]["number"] = 8
    elif field == "label":
        ready["label"]["name"] = "blocked"
    elif field == "secret":
        ready["issue"]["body"] = "someone@" + "company.com"
    else:
        ready["issue"]["pull_request"] = {}
    path = tmp_path / "event.json"
    path.write_text(json.dumps(ready), encoding="utf-8")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(path))
    monkeypatch.setenv("GH_REPO", "owner/project")
    with pytest.raises(Problem):
        ready_request(7)


@pytest.mark.parametrize("conflict", [False, True])
def test_the_change_goes_to_the_repo_in_project_dir(tmp_path, ready, conflict):
    """Runs the real script with real git. Only `gh`, which would call GitHub, is replaced."""
    project, remote = tmp_path / "project", tmp_path / "remote.git"
    event = tmp_path / "event.json"
    event.write_text(json.dumps(ready), encoding="utf-8")
    env = {
        **os.environ, "PROJECT_DIR": str(project), "ISSUE_NUMBER": "7", "ISSUE_TITLE": "Add double",
        "GH_REPO": "owner/project", "GITHUB_EVENT_PATH": str(event),
        "GIT_AUTHOR_NAME": "x", "GIT_AUTHOR_EMAIL": "x", "GIT_COMMITTER_NAME": "x", "GIT_COMMITTER_EMAIL": "x",
    }

    def git(*command):
        done = subprocess.run(["git", *command], check=True, capture_output=True, encoding="utf-8", env=env)
        return done.stdout.strip()

    git("init", "--quiet", "--bare", str(remote))
    git("init", "--quiet", str(project))
    git("-C", str(project), "remote", "add", "origin", str(remote))
    tag = "refs/tags/factory-request/issue-7"
    if conflict:
        git("-C", str(project), "commit", "--allow-empty", "-m", "Earlier publication")
        git("-C", str(project), "push", "origin", f"HEAD:{tag}")
        original = git("-C", str(project), "rev-parse", "HEAD")
    (project / "factory.toml").write_text('source = "lib"\ntests = "checks"\n', encoding="utf-8")
    code = "def double(x):\n    return x * 2\n"
    result = tmp_path / "result.json"
    result.write_text(json.dumps({"files": [{"path": "lib/double.py", "content": code}]}), encoding="utf-8")

    script = (
        "import sys, open_pr\n"
        "real = open_pr.run\n"
        "open_pr.run = lambda *command: print(*command[:-1]) if command[0] == 'gh' else real(*command)\n"
        "sys.argv = ['open_pr.py', sys.argv[1]]\n"
        "open_pr.main()\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", script, str(result)], cwd=FACTORY, env=env, capture_output=True, encoding="utf-8",
    )
    if conflict:
        assert done.returncode != 0 and "gh pr create" not in done.stdout
        assert git("--git-dir", str(remote), "show-ref") == f"{original} {tag}"
        return
    assert done.returncode == 0, done.stderr
    head = git("--git-dir", str(remote), "rev-parse", "agent/issue-7")
    assert git("--git-dir", str(remote), "rev-parse", tag) == head
    assert git("--git-dir", str(remote), "rev-parse", "refs/tags/factory-origin/7/32-9") == head
    message = git("--git-dir", str(remote), "log", "-1", "--format=%B", head)
    expected = hashlib.sha256('[32,7,9,"Add double","Double \u00e9\\r\\n"]'.encode()).hexdigest()
    assert message.endswith(f"Factory-request: {expected}") and "Double " not in message
    # No --base, so the pull request goes to the project's default branch, whatever its name is.
    assert "gh pr create --head agent/issue-7 --title Add double --body\n" in done.stdout
    assert git("--git-dir", str(remote), "show", "agent/issue-7:lib/double.py") == code.strip()
    assert git("--git-dir", str(remote), "show", "--format=%s", "--name-only", "agent/issue-7").split("\n\n") == [
        "Add double", "lib/double.py",
    ]


def test_description_uses_the_template_headings_and_closes_the_issue():
    template = (FACTORY.parent / ".github" / "pull_request_template.md").read_text(encoding="utf-8")
    text = description(7, {"product/clock.py": "", "product/test_clock.py": ""})
    expected = re.findall("^## .+$", template, re.MULTILINE)
    expected.remove("## Type of change")  # The factory does not know it.
    assert re.findall("^## .+$", text, re.MULTILINE) == expected
    assert re.search(r"\bCloses #7\b", text)
    assert "approved" not in text.lower()
    assert "- `product/clock.py`\n- `product/test_clock.py`" in text
