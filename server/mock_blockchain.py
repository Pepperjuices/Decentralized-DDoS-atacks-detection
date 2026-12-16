
import hashlib
import os
import re

from threading import Lock
from uuid import uuid4


# Temporary registry stored in process memory
_registry = {}

_lock = Lock()

_next_audit_id = 1

MOCK_SESSION_ID = str(uuid4())


def validate_hash(value: str) -> None:

    if not isinstance(value, str):
        raise ValueError("Hash must be a string")

    if not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("Invalid SHA-256 hash")


def register_audit(
    file_hash: str,
    report_hash: str
) -> dict:

    global _next_audit_id

    # Validate input hashes
    validate_hash(file_hash)
    validate_hash(report_hash)

    # Simulate blockchain failure
    if os.getenv("MOCK_BLOCKCHAIN_FAIL") == "1":
        raise ConnectionError(
            "Simulated blockchain failure"
        )

    with _lock:

        audit_id = _next_audit_id

        _next_audit_id += 1

        # Generate a synthetic transaction identifier
        tx_data = (
            f"mock:{MOCK_SESSION_ID}:"
            f"{audit_id}:{file_hash}:{report_hash}"
        )

        transaction_hash = "0x" + hashlib.sha256(
            tx_data.encode("utf-8")
        ).hexdigest()

        # Save hashes
        _registry[audit_id] = {
            "file_hash": file_hash,
            "report_hash": report_hash
        }

    # Test result, not a real blockchain receipt
    return {
        "audit_id": audit_id,
        "transaction_hash": transaction_hash,
        "block_number": audit_id
    }


def get_audit(audit_id: int) -> dict:

    if type(audit_id) is not int or audit_id < 1:
        raise ValueError("Invalid audit ID")

    with _lock:

        if audit_id not in _registry:
            raise KeyError("Audit not found")

        return dict(_registry[audit_id])
