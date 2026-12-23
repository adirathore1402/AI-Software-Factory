import pytest
from azure.core.exceptions import AzureError

import deploy_agents
from telemetry import AGENTS


def test_every_deployed_role_gets_the_same_read_contract_and_keeps_its_normal_role():
    folder = deploy_agents.FACTORY / "agents"
    contract = (folder / "github-question.txt").read_text(encoding="utf-8").strip()
    roles = set()
    for path in folder.glob("*.md"):
        name, agent = deploy_agents.read_agent(path)
        roles.add(name)
        assert agent.instructions.startswith(contract)
        assert agent.instructions.endswith(deploy_agents.read_instructions(path)[1])
        expected = {
            "github_read": ["key"], "github_search": ["query"], "learn_read": ["key"], "azure_read": ["key"]}
        if name == "Approver":
            expected["get_task_context"] = []
            [lookup] = [tool for tool in agent.tools if tool.name == "get_task_context"]
            assert lookup.parameters["properties"] == {}
        assert {tool.name: tool.parameters["required"] for tool in agent.tools} == expected
        assert all(tool.strict and not tool.parameters["additionalProperties"] for tool in agent.tools)
    assert roles == AGENTS


def test_only_the_two_review_agents_receive_the_skill():
    skill = deploy_agents.FACTORY.parent / ".github" / "skills" / "pr-review" / "SKILL.md"
    body = skill.read_text(encoding="utf-8").split("---\n", 2)[2].strip()
    agents = dict(deploy_agents.read_agent(path) for path in (deploy_agents.FACTORY / "agents").glob("*.md"))
    assert {name for name, agent in agents.items() if body in agent.instructions} == {"Approver", "Reviewer"}
    for name in ("Approver", "Reviewer"):
        instructions = agents[name].instructions
        assert instructions.count(body) == 1
        assert "DECISION:" in instructions and "PROBLEMS:" in instructions


@pytest.mark.parametrize("text", [
    "No metadata",
    "---\nname: other\ndescription: Review\n---\nInstructions",
    "---\nname: pr-review\ndescription: ' '\n---\nInstructions",
    "---\nname: pr-review\ndescription: Review\n---\n  ",
])
def test_invalid_skill_stops_the_release(tmp_path, monkeypatch, text):
    skill = tmp_path / "SKILL.md"
    skill.write_text(text, encoding="utf-8")
    monkeypatch.setattr(deploy_agents, "REVIEW_SKILL", skill)
    with pytest.raises(SystemExit, match="SKILL.md"):
        deploy_agents.read_agent(deploy_agents.FACTORY / "agents" / "approver.md")


def test_azure_errors_are_shown_without_ids(monkeypatch):
    account_id = "-".join(["12345678", "1234", "1234", "1234", "123456789012"])

    def refuse():
        raise AzureError(f"Identity {account_id} was refused")

    monkeypatch.setattr(deploy_agents, "main", refuse)
    with pytest.raises(SystemExit) as stopped:
        deploy_agents.run()

    assert str(stopped.value) == "AZURE ERROR: Identity [id hidden] was refused"
    # Python would otherwise print the original error, with its IDs, above ours.
    assert stopped.value.__suppress_context__
