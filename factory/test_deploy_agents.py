import pytest
from azure.core.exceptions import AzureError

import deploy_agents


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
