"""One live readiness request. Only the exit status crosses the process boundary."""

import os
import sys

from azure.ai.projects import AIProjectClient
from azure.identity import AzureCliCredential


def ready(client, model):
    reply = client.with_options(timeout=30, max_retries=0).responses.create(
        model=model, input="Reply with exactly READY and nothing else.", store=False, max_output_tokens=128,
    )
    if reply.status != "completed" or reply.error is not None or reply.incomplete_details is not None:
        return False
    messages = [item for item in reply.output if item.type != "reasoning"]
    if len(messages) != 1 or messages[0].type != "message":
        return False
    message = messages[0]
    return (message.status == "completed" and message.role == "assistant"
            and message.phase in (None, "final_answer") and len(message.content) == 1
            and message.content[0].type == "output_text" and message.content[0].text == "READY")


if __name__ == "__main__":
    with AzureCliCredential() as credential, AIProjectClient(
        endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"], credential=credential
    ) as project, project.get_openai_client() as client:
        raise SystemExit(0 if ready(client, sys.argv[1]) else 1)
