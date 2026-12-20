
import hashlib
import json

import pytest


def test_health(client):

    response = client.get("/")

    assert response.status_code == 200


def test_info(client):

    response = client.get("/api/info")

    assert response.status_code == 200
    assert response.json()["ai_mode"] == "mock"
    assert response.json()["blockchain_mode"] == "mock"


def test_upload(backend, client, uploaded):

    file_id = uploaded["file_id"]

    log_path = backend.UPLOAD_DIR / f"{file_id}.log"
    report_path = backend.REPORT_DIR / f"{file_id}.json"
    metadata_path = backend.METADATA_DIR / f"{file_id}.json"

    assert log_path.is_file()
    assert report_path.is_file()
    assert metadata_path.is_file()

    assert log_path.read_bytes() == b"test log\n"

    assert uploaded["file_sha256"] == hashlib.sha256(
        log_path.read_bytes()
    ).hexdigest()

    assert uploaded["report_sha256"] == hashlib.sha256(
        report_path.read_bytes()
    ).hexdigest()

    assert uploaded["mock_audit"]["status"] == "simulated_success"

    assert client.get(
        f"/api/metadata/{file_id}"
    ).status_code == 200

    assert client.get(
        f"/api/report/{file_id}"
    ).json() == uploaded["report"]


def test_integrity(client, uploaded):

    file_id = uploaded["file_id"]

    local = client.get(f"/api/verify-local/{file_id}")
    registry = client.get(f"/api/verify/{file_id}")

    assert local.status_code == 200
    assert registry.status_code == 200

    assert local.json()["overall_integrity"] is True
    assert registry.json()["overall_integrity"] is True

    assert registry.json()["verification_source"] == "mock_registry"
    assert registry.json()["blockchain_verified"] is False

@pytest.mark.parametrize(
    "filename, content, expected_status",
    [
        ("wrong.txt", b"test", 400),
        ("empty.log", b"", 400),
        ("spaces.log", b"  \n\t", 400),
        ("binary.log", b"\xff\xfe", 400),
        ("null.log", b"hello\x00world", 400),
    ]
)
def test_invalid_upload(
    backend,
    client,
    filename,
    content,
    expected_status
):

    response = client.post(
        "/api/upload",
        files={
            "file": (filename, content, "text/plain")
        }
    )

    assert response.status_code == expected_status

    assert not list(backend.UPLOAD_DIR.iterdir())
    assert not list(backend.REPORT_DIR.iterdir())
    assert not list(backend.METADATA_DIR.iterdir())


def test_large_file(backend, client):

    content = b"x" * (backend.MAX_FILE_SIZE + 1)

    response = client.post(
        "/api/upload",
        files={
            "file": ("large.log", content, "text/plain")
        }
    )

    assert response.status_code == 413
    assert not list(backend.UPLOAD_DIR.iterdir())

@pytest.mark.parametrize(
    "directory, extension, field",
    [
        ("UPLOAD_DIR", "log", "file_integrity"),
        ("REPORT_DIR", "json", "report_integrity"),
    ]
)
def test_tampering(
    backend,
    client,
    uploaded,
    directory,
    extension,
    field
):

    file_id = uploaded["file_id"]

    path = getattr(backend, directory) / f"{file_id}.{extension}"

    path.write_bytes(path.read_bytes() + b"\n")

    for endpoint in ("verify-local", "verify"):

        response = client.get(f"/api/{endpoint}/{file_id}")

        assert response.status_code == 200

        result = response.json()

        assert result[field] is False
        assert result["overall_integrity"] is False


def test_metadata_hash_tampering(
    backend,
    client,
    uploaded
):

    file_id = uploaded["file_id"]

    path = backend.METADATA_DIR / f"{file_id}.json"

    metadata = json.loads(path.read_text())

    metadata["file_sha256"] = "0" * 64
    metadata["report_sha256"] = "1" * 64

    path.write_text(json.dumps(metadata))

    local = client.get(f"/api/verify-local/{file_id}")
    registry = client.get(f"/api/verify/{file_id}")

    assert local.status_code == 200
    assert registry.status_code == 200

    assert local.json()["overall_integrity"] is False
    assert registry.json()["overall_integrity"] is True


def test_corrupted_metadata(backend, client, uploaded):

    file_id = uploaded["file_id"]

    path = backend.METADATA_DIR / f"{file_id}.json"

    path.write_text("{")

    assert client.get(
        f"/api/metadata/{file_id}"
    ).status_code == 500

    assert client.get(
        f"/api/report/{file_id}"
    ).status_code == 200

    assert client.get(
        f"/api/verify-local/{file_id}"
    ).status_code == 500


def test_missing_report(backend, client, uploaded):

    file_id = uploaded["file_id"]

    path = backend.REPORT_DIR / f"{file_id}.json"
    path.unlink()

    assert client.get(
        f"/api/report/{file_id}"
    ).status_code == 404

    assert client.get(
        f"/api/verify/{file_id}"
    ).status_code == 404

def test_mock_blockchain_failure(
    client,
    monkeypatch
):

    monkeypatch.setenv("MOCK_BLOCKCHAIN_FAIL", "1")

    response = client.post(
        "/api/upload",
        files={
            "file": ("sample.log", b"test\n", "text/plain")
        }
    )

    assert response.status_code == 201

    data = response.json()
    file_id = data["file_id"]

    assert data["mock_audit"]["status"] == "simulated_failed"

    local = client.get(f"/api/verify-local/{file_id}")

    assert local.json()["overall_integrity"] is True

    assert client.get(
        f"/api/verify/{file_id}"
    ).status_code == 409


def test_blockchain_off(backend, client, monkeypatch):

    monkeypatch.setattr(backend, "BLOCKCHAIN_MODE", "off")

    response = client.post(
        "/api/upload",
        files={
            "file": ("sample.log", b"test\n", "text/plain")
        }
    )

    assert response.status_code == 201

    data = response.json()
    file_id = data["file_id"]

    assert data["mock_audit"] is None

    assert client.get(
        "/api/info"
    ).json()["blockchain_mode"] == "off"

    assert client.get(
        f"/api/verify/{file_id}"
    ).status_code == 503


def test_invalid_ai_report(backend, client, monkeypatch):

    monkeypatch.setattr(
        backend,
        "analyze_log",
        lambda path: {"invalid": True}
    )

    response = client.post(
        "/api/upload",
        files={
            "file": ("sample.log", b"test\n", "text/plain")
        }
    )

    assert response.status_code == 500

    assert not list(backend.UPLOAD_DIR.iterdir())
    assert not list(backend.REPORT_DIR.iterdir())
    assert not list(backend.METADATA_DIR.iterdir())
