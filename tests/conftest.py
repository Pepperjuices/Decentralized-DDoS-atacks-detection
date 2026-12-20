
import importlib

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def backend(tmp_path, monkeypatch):

    # Use only simulated components
    monkeypatch.setenv("AI_MODE", "mock")
    monkeypatch.setenv("BLOCKCHAIN_MODE", "mock")
    monkeypatch.setenv("MOCK_BLOCKCHAIN_FAIL", "0")

    from server import mock_blockchain

    # Isolate the in-memory audit registry
    monkeypatch.setattr(mock_blockchain, "_registry", {})
    monkeypatch.setattr(mock_blockchain, "_next_audit_id", 1)
    monkeypatch.setattr(
        mock_blockchain,
        "MOCK_SESSION_ID",
        str(uuid4())
    )

    # Load the application with test configuration
    from server import main

    main = importlib.reload(main)

    # Redirect storage to temporary directories
    for name, folder in (
        ("UPLOAD_DIR", "uploads"),
        ("REPORT_DIR", "reports"),
        ("METADATA_DIR", "metadata"),
    ):
        path = tmp_path / folder
        path.mkdir()

        monkeypatch.setattr(main, name, path)

    return main


@pytest.fixture
def client(backend):

    with TestClient(backend.app) as test_client:
        yield test_client


@pytest.fixture
def uploaded(client):

    response = client.post(
        "/api/upload",
        files={
            "file": (
                "sample.log",
                b"test log\n",
                "text/plain"
            )
        }
    )

    assert response.status_code == 201, response.text

    return response.json()
