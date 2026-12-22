import re
from pathlib import Path

from open_pr import description


def test_description_uses_the_template_headings_and_closes_the_issue():
    template = (Path(__file__).parents[1] / ".github" / "pull_request_template.md").read_text(encoding="utf-8")
    text = description(7, {"product/clock.py": "", "product/test_clock.py": ""})
    expected = re.findall("^## .+$", template, re.MULTILINE)
    expected.remove("## Type of change")  # The factory does not know it.
    assert re.findall("^## .+$", text, re.MULTILINE) == expected
    assert re.search(r"\bCloses #7\b", text)
    assert "approved" not in text.lower()  # The Approval bot must decide by itself.
    assert "- `product/clock.py`\n- `product/test_clock.py`" in text
