import pytest

import specs
from checks import Problem

PATH = "specs/SPEC-002-r1.md"
TEXT = """# SPEC-002-r1

## Product ask
Show the tested revision to maintainers so they can reproduce a failure.
## Scope
Trace a test run.
## Non-goals
No release.
## Acceptance criteria
- AC-01: A run at A still shows A after main advances to B.
- AC-02: Without a checkout show unknown.
## Verification
Compare the trace with the checkout and run without a checkout.
## Tasks
- T01: AC-01, AC-02
"""


def test_parse_task_criteria():
    spec = specs.parse(PATH, TEXT)
    assert [spec.criteria[key] for key in spec.tasks["T01"]] == [
        "A run at A still shows A after main advances to B.", "Without a checkout show unknown.",
    ]


@pytest.mark.parametrize("change", [
    TEXT.replace("AC-02:", "AC-01:"), TEXT.replace(", AC-02", ""),
    TEXT.replace(", AC-02", ", AC-03"), TEXT + "- T01: AC-01\n",
    TEXT.replace("No release.", ""), TEXT.replace("r1", "r2"),
    TEXT.replace("No release.", "someone" + "@company.com"),
])
def test_reject_bad_spec(change):
    with pytest.raises(Problem):
        specs.parse(PATH, change)


def test_only_one_new_regular_spec_from_reviewed_head():
    def read(*args):
        return results[args]

    diff = ("git", "diff", "--name-only", "-z", "--no-renames", "base...head")
    tree = ("git", "ls-tree", "-r", "--name-only", "base", "specs/")
    mode = ("git", "ls-tree", "head", "--", PATH)
    results = {diff: PATH + "\0", tree: "", mode: "100644 blob file", ("git", "show", "head:" + PATH): TEXT}
    assert specs.candidate(read, "base", "head") == TEXT
    for key, value in [(tree, PATH), (mode, "120000 blob link"), (diff, PATH + "\0app.py\0")]:
        previous, results[key] = results[key], value
        with pytest.raises(Problem):
            specs.candidate(read, "base", "head")
        results[key] = previous
    results[diff] = "app.py\0"
    assert specs.candidate(read, "base", "head") is None
