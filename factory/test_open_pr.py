import json
import os
import re
import subprocess
import sys
from pathlib import Path

from open_pr import description

FACTORY = Path(__file__).parent


def test_the_change_goes_to_the_repo_in_project_dir(tmp_path):
    """Runs the real script with real git. Only `gh`, which would call GitHub, is replaced."""
    project, remote = tmp_path / "project", tmp_path / "remote.git"
    env = {
        **os.environ, "PROJECT_DIR": str(project), "ISSUE_NUMBER": "7", "ISSUE_TITLE": "Add double",
        "GIT_AUTHOR_NAME": "x", "GIT_AUTHOR_EMAIL": "x", "GIT_COMMITTER_NAME": "x", "GIT_COMMITTER_EMAIL": "x",
    }

    def git(*command):
        done = subprocess.run(["git", *command], check=True, capture_output=True, encoding="utf-8", env=env)
        return done.stdout.strip()

    git("init", "--quiet", "--bare", str(remote))
    git("init", "--quiet", str(project))
    git("-C", str(project), "remote", "add", "origin", str(remote))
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
    assert done.returncode == 0, done.stderr
    # No --base, so the pull request goes to the project's default branch, whatever its name is.
    assert "gh pr create --head agent/issue-7 --title Add double --body\n" in done.stdout
    assert git("--git-dir", str(remote), "show", "agent/issue-7:lib/double.py") == code.strip()
    assert git("--git-dir", str(remote), "show", "--format=%s", "--name-only", "agent/issue-7").split("\n\n") == [
        "Add double", "lib/double.py",
    ]


def test_description_uses_the_template_headings_and_closes_the_issue():
    template = (Path(__file__).parents[1] / ".github" / "pull_request_template.md").read_text(encoding="utf-8")
    text = description(7, {"product/clock.py": "", "product/test_clock.py": ""})
    expected = re.findall("^## .+$", template, re.MULTILINE)
    expected.remove("## Type of change")  # The factory does not know it.
    assert re.findall("^## .+$", text, re.MULTILINE) == expected
    assert re.search(r"\bCloses #7\b", text)
    assert "approved" not in text.lower()
    assert "- `product/clock.py`\n- `product/test_clock.py`" in text
