"""Send the agents in factory/agents/*.md to Microsoft Foundry.

python factory/deploy_agents.py          preview only
python factory/deploy_agents.py --apply  create new versions of changed agents
"""

import argparse
import os
from pathlib import Path

import yaml
from azure.ai.projects import AIProjectClient
from azure.ai.projects.models import PromptAgentDefinition, Reasoning
from azure.core.exceptions import AzureError, ResourceNotFoundError
from azure.identity import AzureCliCredential
from dotenv import load_dotenv

from orchestrator import hide_azure_details

FACTORY = Path(__file__).resolve().parent
SETTINGS = {"name", "model", "reasoning", "tools"}


def read_agent(path):
    parts = path.read_text(encoding="utf-8").split("---\n", 2)
    if len(parts) != 3 or parts[0].strip():
        raise SystemExit(f"{path.name}: settings must sit between two --- lines")

    settings = yaml.safe_load(parts[1])
    if not isinstance(settings, dict) or set(settings) != SETTINGS:
        raise SystemExit(f"{path.name}: settings must be exactly {sorted(SETTINGS)}")
    if settings["tools"] != []:
        raise SystemExit(f"{path.name}: tools are not supported yet, use []")

    instructions = parts[2].strip()
    if not instructions:
        raise SystemExit(f"{path.name}: instructions are empty")

    definition = PromptAgentDefinition(
        model=settings["model"],
        instructions=instructions,
        reasoning=Reasoning(effort=settings["reasoning"]),
        tools=[],
    )
    return settings["name"], definition


def changed_fields(live, wanted):
    live, wanted = live.as_dict(), wanted.as_dict()
    return sorted(
        key for key in live.keys() | wanted.keys() if live.get(key) != wanted.get(key)
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="update Foundry")
    apply = parser.parse_args().apply

    load_dotenv(FACTORY.parent / ".env")
    endpoint = os.environ.get("FOUNDRY_PROJECT_ENDPOINT")
    if not endpoint:
        raise SystemExit("Set FOUNDRY_PROJECT_ENDPOINT in the .env file")

    agents = [read_agent(path) for path in sorted((FACTORY / "agents").glob("*.md"))]

    with AzureCliCredential() as credential, AIProjectClient(
        endpoint=endpoint, credential=credential
    ) as project:
        for name, definition in agents:
            try:
                latest = project.agents.get(name).versions.latest
            except ResourceNotFoundError:
                status = "new agent"
            else:
                fields = changed_fields(latest.definition, definition)
                if not fields:
                    print(f"{name}: no changes (version {latest.version})")
                    continue
                status = f"changed: {', '.join(fields)} (now version {latest.version})"

            if not apply:
                print(f"{name}: {status}. Add --apply to update Foundry.")
                continue
            created = project.agents.create_version(name, definition=definition)
            print(f"{name}: {status} -> created version {created.version}")


def run():
    try:
        main()
    except AzureError as error:
        raise SystemExit(f"AZURE ERROR: {hide_azure_details(str(error))}") from None


if __name__ == "__main__":
    run()
