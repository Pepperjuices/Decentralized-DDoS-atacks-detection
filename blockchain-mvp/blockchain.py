import json
import os
import re
from pathlib import Path
from threading import Lock
from urllib.parse import urlparse

from dotenv import load_dotenv
from web3 import Web3
from web3.exceptions import TransactionNotFound
from web3.middleware import ExtraDataToPOAMiddleware

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
_SEND_LOCK = Lock()


class BlockchainError(RuntimeError):
    def __init__(self, message, *, status="failed", transaction_hash=None):
        super().__init__(message)
        self.status = status
        self.transaction_hash = transaction_hash


def connect(url=None):
    url = url or os.getenv("BESU_RPC_URL", "http://127.0.0.1:8545")
    parsed = urlparse(url)
    if (
        parsed.scheme != "http"
        or parsed.hostname not in ("127.0.0.1", "localhost", "::1")
        or parsed.username or parsed.password
    ):
        raise BlockchainError("Only local HTTP RPC is supported")
    w3 = Web3(Web3.HTTPProvider(url, request_kwargs={"timeout": 5}))
    w3.middleware_onion.inject(ExtraDataToPOAMiddleware, layer=0)
    if not w3.is_connected():
        raise BlockchainError("Besu RPC unavailable")
    return w3


def signer(w3):
    key = os.getenv("BESU_PRIVATE_KEY")
    if not key:
        raise BlockchainError("Set BESU_PRIVATE_KEY in .env")
    return w3.eth.account.from_key(key)


def send(w3, account, action=None, *, on_prepared=None):
    # A single backend process serializes signing/submission for its account.
    with _SEND_LOCK:
        params = {
            "from": account.address,
            "nonce": w3.eth.get_transaction_count(account.address, "pending"),
            "chainId": w3.eth.chain_id,
            "gasPrice": w3.eth.gas_price,
        }
        tx = (
            dict(params, to=account.address, value=0, gas=21000)
            if action is None else action.build_transaction(params)
        )
        signed = account.sign_transaction(tx)
        # Calculate the transaction ID before the possibly ambiguous RPC call.
        tx_hash = Web3.to_hex(Web3.keccak(signed.raw_transaction))
        # If persisting the ID fails, do NOT submit the transaction.
        if on_prepared is not None:
            on_prepared(tx_hash)
        try:
            returned = w3.eth.send_raw_transaction(signed.raw_transaction)
            if Web3.to_hex(returned).lower() != tx_hash.lower():
                raise RuntimeError("Unexpected transaction hash")
            receipt = w3.eth.wait_for_transaction_receipt(returned, timeout=90)
        except Exception as exc:
            raise BlockchainError(
                f"Transaction {tx_hash}: confirmation uncertain; do not retry blindly",
                status="pending", transaction_hash=tx_hash
            ) from exc
        if receipt.status != 1:
            raise BlockchainError(
                f"Transaction reverted: {tx_hash}", transaction_hash=tx_hash
            )
        return receipt


def normalize_hash(value):
    if isinstance(value, str):
        value = value.removeprefix("0x")
        if not re.fullmatch(r"[0-9a-fA-F]{64}", value):
            raise ValueError("Expected 64 hexadecimal characters")
        value = bytes.fromhex(value)
    if not isinstance(value, bytes) or len(value) != 32:
        raise ValueError("Expected exactly 32 bytes")
    return value


def contract(w3):
    config = json.loads((ROOT / "deployment.json").read_text())
    if (config["chain_id"] != w3.eth.chain_id
            or config["genesis_hash"] != Web3.to_hex(w3.eth.get_block(0).hash)):
        raise BlockchainError("Deployment belongs to another network")
    address = Web3.to_checksum_address(config["address"])
    if not w3.eth.get_code(address):
        raise BlockchainError("Contract not found; check deployment and volumes")
    return w3.eth.contract(address=address, abi=config["abi"])


def network_identity(w3, c):
    return {
        "chain_id": int(w3.eth.chain_id),
        "genesis_hash": Web3.to_hex(w3.eth.get_block(0).hash).lower(),
        "contract_address": c.address.lower(),
    }


def _confirmed_record(w3, c, receipt, identity):
    # A receipt is not enough on its own: ensure the target, event and
    # actual immutable registry entry agree.
    if receipt.status != 1 or str(receipt.to).lower() != c.address.lower():
        raise BlockchainError("Transaction reverted or targets another contract")
    events = [
        e for e in c.events.AuditRegistered().process_receipt(receipt)
        if e["address"].lower() == c.address.lower()
    ]
    if len(events) != 1:
        raise BlockchainError("Expected one AuditRegistered event")
    args = events[0]["args"]
    audit_id = int(args["auditId"])
    f, r = c.functions.getAudit(audit_id).call()
    if bytes(f) != bytes(args["fileHash"]) or bytes(r) != bytes(args["reportHash"]):
        raise BlockchainError("Audit event and registry differ")
    return {
        "audit_id": audit_id,
        "transaction_hash": Web3.to_hex(receipt.transactionHash).lower(),
        "block_number": int(receipt.blockNumber),
        "audit_network": identity,
        "file_hash": bytes(f).hex(),
        "report_hash": bytes(r).hex(),
    }


def register_audit(file_hash, report_hash, *, on_prepared=None):
    f, r = normalize_hash(file_hash), normalize_hash(report_hash)
    tx_hash = None
    prepared = False
    try:
        w3 = connect()
        c = contract(w3)
        identity = network_identity(w3, c)

        def remember(value):
            nonlocal tx_hash, prepared
            if on_prepared is not None:
                on_prepared(value, identity)
            tx_hash, prepared = value, True

        receipt = send(
            w3, signer(w3), c.functions.registerAudit(f, r),
            on_prepared=remember
        )
        record = _confirmed_record(w3, c, receipt, identity)
        if record["file_hash"] != f.hex() or record["report_hash"] != r.hex():
            raise BlockchainError("Registered hashes differ")
        return {
            k: record[k] for k in (
                "audit_id", "transaction_hash", "block_number", "audit_network"
            )
        }
    except BlockchainError as exc:
        # A known transaction revert is the only definitive post-send failure.
        if prepared and not exc.transaction_hash:
            raise BlockchainError(
                "Audit confirmation uncertain; do not retry blindly",
                status="pending", transaction_hash=tx_hash
            ) from exc
        raise
    except Exception as exc:
        raise BlockchainError(
            f"Audit registration failed ({type(exc).__name__})",
            status="pending" if prepared else "failed",
            transaction_hash=tx_hash
        ) from exc


def get_audit(audit_id):
    if type(audit_id) is not int or audit_id < 1:
        raise ValueError("Expected a positive integer audit_id")
    try:
        w3 = connect()
        f, r = contract(w3).functions.getAudit(audit_id).call()
        return {"file_hash": bytes(f).hex(), "report_hash": bytes(r).hex()}
    except BlockchainError:
        raise
    except Exception as exc:
        raise BlockchainError(f"Audit read failed ({type(exc).__name__})") from exc


def get_confirmed_audit(transaction_hash):
    """Read an existing transaction; never submit or repeat a transaction."""
    if not isinstance(transaction_hash, str) or not re.fullmatch(
        r"0x[0-9a-fA-F]{64}", transaction_hash
    ):
        raise ValueError("Invalid transaction hash")
    try:
        w3 = connect()
        c = contract(w3)
        identity = network_identity(w3, c)
        try:
            receipt = w3.eth.get_transaction_receipt(transaction_hash)
        except TransactionNotFound as exc:
            raise BlockchainError(
                "Transaction not confirmed", status="pending",
                transaction_hash=transaction_hash
            ) from exc
        if receipt.status != 1:
            raise BlockchainError("Transaction reverted", status="rejected")
        try:
            record = _confirmed_record(w3, c, receipt, identity)
        except BlockchainError as exc:
            raise BlockchainError("Invalid audit receipt", status="rejected") from exc
        if record["transaction_hash"] != transaction_hash.lower():
            raise BlockchainError("Invalid receipt transaction hash", status="rejected")
        return record
    except BlockchainError:
        raise
    except Exception as exc:
        raise BlockchainError(f"Audit read failed ({type(exc).__name__})") from exc
