
import logging
import re

from fastapi import HTTPException
from server import mock_blockchain, besu_client

logger = logging.getLogger(__name__)


def register_audit_for_mode(
    mode: str,
    file_hash: str,
    report_hash: str,
    *,
    on_prepared=None
) -> dict | None:

    if mode == "off":
        return None

    if mode == "real":
        return register_real_audit(file_hash, report_hash, on_prepared=on_prepared)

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

def register_real_audit(file_hash, report_hash, *, on_prepared=None):
    tx_hash = None

    def remember(value, identity):
        nonlocal tx_hash
        if on_prepared is not None:
            on_prepared(value, identity)
        tx_hash = value

    try:
        client = besu_client.client()
        result = client.register_audit(
            file_hash, report_hash, on_prepared=remember
        )
        return {"status": "confirmed", **result}
    except Exception as exc:
        # Never put raw RPC errors or credentials in API replies.
        logger.warning("Besu registration incomplete (%s)", type(exc).__name__)
        status = getattr(exc, "status", None)
        if status not in {"pending", "failed"}:
            status = "pending" if tx_hash else "failed"
        return {
            "status": status,
            "transaction_hash": getattr(exc, "transaction_hash", None) or tx_hash,
            "audit_id": None,
            "block_number": None,
        }


def get_real_reference(metadata):
    if metadata.get("blockchain_mode") != "real":
        raise HTTPException(409, "No real audit for this upload")
    status = metadata.get("audit_status")
    if status not in {"confirmed", "pending"}:
        raise HTTPException(409, "Real audit is not confirmed")
    tx_hash = metadata.get("transaction_hash")
    if not isinstance(tx_hash, str) or not re.fullmatch(r"0x[0-9a-f]{64}", tx_hash):
        raise HTTPException(409, "No saved transaction hash")
    identity = metadata.get("audit_network")
    if not isinstance(identity, dict):
        raise HTTPException(409, "Audit network identity missing")
    if status == "confirmed":
        if type(metadata.get("audit_id")) is not int or metadata["audit_id"] < 1:
            raise HTTPException(409, "Invalid stored audit ID")
        if type(metadata.get("block_number")) is not int or metadata["block_number"] < 0:
            raise HTTPException(409, "Invalid stored block number")
    try:
        record = besu_client.client().get_confirmed_audit(tx_hash)
    except Exception as exc:
        if getattr(exc, "status", None) in {"pending", "rejected"}:
            raise HTTPException(409, "Audit transaction not confirmed or rejected") from exc
        logger.warning("Besu read failed (%s)", type(exc).__name__)
        raise HTTPException(503, "Besu registry unavailable") from exc

    if (
        not isinstance(record, dict)
        or record.get("transaction_hash") != tx_hash
        or record.get("audit_network") != identity
        or type(record.get("audit_id")) is not int
        or record["audit_id"] < 1
        or type(record.get("block_number")) is not int
        or record["block_number"] < 0
    ):
        raise HTTPException(409, "Audit receipt or network mismatch")

    if status == "confirmed" and (
        metadata["audit_id"] != record["audit_id"]
        or metadata["block_number"] != record["block_number"]
    ):
        raise HTTPException(409, "Stored audit ID or block does not match receipt")

    return record
