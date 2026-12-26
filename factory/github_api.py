"""Repository-scoped GitHub requests shared by review, merge and spec handoff."""

import json
import os
import subprocess

BOT_LOGIN = "github-actions[bot]"


def api(path, *options, timeout=None):
    command = ["gh", "api", f"repos/{os.environ['GH_REPO']}/{path}", *options]
    done = subprocess.run(command, check=True, capture_output=True, encoding="utf-8", timeout=timeout)
    return json.loads(done.stdout)


def api_list(path, key=None, **options):
    pages = api(path, "--paginate", "--slurp", **options)
    return [item for page in pages for item in (page[key] if key else page)]
