
import logging

from fastapi import HTTPException
from server import mock_blockchain

logger = logging.getLogger(__name__)


def register_audit_for_mode(
    mode: str,
    file_hash: str,
    report_hash: str
) -> dict | None:

    if mode == "off":
        return None

    if mode != "mock":
        raise RuntimeError("Invalid blockchain mode")

    try:
        result = mock_blockchain.register_audit(
            file_hash,
            report_hash
        )

        return {
            "status": "simulated_success",
            "session_id": mock_blockchain.MOCK_SESSION_ID,
            **result
        }

    except Exception:

        logger.exception("Mock blockchain registration failed")

        return {
            "status": "simulated_failed",
            "session_id": mock_blockchain.MOCK_SESSION_ID,
            "audit_id": None,
            "transaction_hash": None,
            "block_number": None
        }


def get_mock_reference(metadata: dict):

    mock_audit = metadata.get("mock_audit")

    if (
        metadata.get("blockchain_mode") != "mock"
        or not isinstance(mock_audit, dict)
        or mock_audit.get("status") != "simulated_success"
    ):
        raise HTTPException(
            status_code=409,
            detail="No successful mock audit registration"
        )

    if mock_audit.get("session_id") != mock_blockchain.MOCK_SESSION_ID:
        raise HTTPException(
            status_code=409,
            detail="Mock audit belongs to another session"
        )

    audit_id = mock_audit.get("audit_id")

    if type(audit_id) is not int or audit_id < 1:
        raise HTTPException(
            status_code=500,
            detail="Invalid mock audit ID"
        )

    try:
        record = mock_blockchain.get_audit(audit_id)

    except KeyError:
        raise HTTPException(
            status_code=409,
            detail="Mock audit record not found"
        )

    except Exception:

        logger.exception("Audit registry read failed")

        raise HTTPException(
            status_code=503,
            detail="Audit registry is unavailable"
        )

    if not isinstance(record, dict):
        raise HTTPException(
            status_code=500,
            detail="Invalid audit record"
        )

    return (
        audit_id,
        record,
        mock_blockchain.MOCK_SESSION_ID
    )
