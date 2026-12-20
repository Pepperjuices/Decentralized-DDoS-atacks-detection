
def test_multiple_files_rejected(client):

    response = client.post(
        "/api/upload",
        files=[
            ("file", ("first.log", b"first")),
            ("file", ("second.log", b"second"))
        ]
    )

    assert response.status_code == 400


def test_extra_fields_rejected(client):

    response = client.post(
        "/api/upload",
        data={"unexpected": "value"},
        files={
            "file": ("sample.log", b"test")
        }
    )

    assert response.status_code == 400


def test_total_body_limit(client):

    content = b"x" * (6 * 1024 * 1024)

    response = client.post(
        "/api/upload",
        files=[
            ("file", ("first.log", content)),
            ("file", ("second.log", content))
        ]
    )

    assert response.status_code == 413


def test_body_limit_without_content_length(client):

    chunks = (
        b"x" * (1024 * 1024)
        for _ in range(12)
    )

    response = client.post(
        "/api/upload",
        content=chunks,
        headers={"Content-Type": "application/octet-stream"}
    )

    assert response.status_code == 413


def test_no_audit_if_metadata_write_fails(
    backend,
    client,
    monkeypatch,
    tmp_path
):

    from server import mock_blockchain

    # Simulate an inaccessible metadata destination
    monkeypatch.setattr(
        backend,
        "METADATA_DIR",
        tmp_path / "nonexistent"
    )

    response = client.post(
        "/api/upload",
        files={
            "file": ("sample.log", b"test")
        }
    )

    assert response.status_code == 500

    assert not list(backend.UPLOAD_DIR.iterdir())
    assert not list(backend.REPORT_DIR.iterdir())

    assert len(mock_blockchain._registry) == 0
