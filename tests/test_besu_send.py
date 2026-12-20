"""Offline sequencing tests for the existing blockchain.py transaction sender."""
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch


class FakeWeb3:
    @staticmethod
    def keccak(raw):
        assert raw == b"signed"
        return b"x" * 32

    @staticmethod
    def to_hex(data):
        return "0x" + bytes(data).hex()


class TestSend(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "blockchain-mvp" / "blockchain.py"
        spec = importlib.util.spec_from_file_location("_test_blockchain", path)
        self.module = importlib.util.module_from_spec(spec)
        # Import no actual Web3 dependency, access no .env or real network.
        with patch.dict(sys.modules, {
            "web3": types.SimpleNamespace(Web3=FakeWeb3),
            "web3.exceptions": types.SimpleNamespace(TransactionNotFound=LookupError),
            "web3.middleware": types.SimpleNamespace(ExtraDataToPOAMiddleware=object),
            "dotenv": types.SimpleNamespace(load_dotenv=lambda *a: None),
        }):
            spec.loader.exec_module(self.module)
        self.events = []
        self.receipt = types.SimpleNamespace(status=1)
        self.w3 = types.SimpleNamespace(eth=types.SimpleNamespace(
            get_transaction_count=lambda *args: 0,
            chain_id=1337,
            gas_price=0,
            send_raw_transaction=self.submit,
            wait_for_transaction_receipt=self.wait,
        ))
        self.account = types.SimpleNamespace(
            address="0x" + "1" * 40,
            sign_transaction=lambda _: types.SimpleNamespace(raw_transaction=b"signed")
        )

    def submit(self, raw):
        self.events.append("submit")
        return b"x" * 32

    def wait(self, tx, timeout):
        self.events.append("wait")
        return self.receipt

    def prepare(self, tx):
        self.assertEqual(tx, "0x" + "78" * 32)
        self.events.append("persist")

    def test_persist_before_submit(self):
        self.module.send(self.w3, self.account, on_prepared=self.prepare)
        self.assertEqual(self.events, ["persist", "submit", "wait"])

    def test_disk_failure_prevents_send(self):
        def fail(_):
            raise OSError("disk")
        with self.assertRaises(OSError):
            self.module.send(self.w3, self.account, on_prepared=fail)
        self.assertEqual(self.events, [])

    def test_submission_timeout_preserves_hash(self):
        def fail(_):
            self.events.append("submit")
            raise TimeoutError()
        self.w3.eth.send_raw_transaction = fail
        with self.assertRaises(self.module.BlockchainError) as cm:
            self.module.send(self.w3, self.account, on_prepared=self.prepare)
        self.assertEqual(cm.exception.status, "pending")
        self.assertEqual(cm.exception.transaction_hash, "0x" + "78" * 32)
        self.assertEqual(self.events, ["persist", "submit"])

    def test_reverted_not_confirmed(self):
        self.receipt.status = 0
        with self.assertRaises(self.module.BlockchainError) as cm:
            self.module.send(self.w3, self.account, on_prepared=self.prepare)
        self.assertEqual(cm.exception.status, "failed")


if __name__ == "__main__":
    unittest.main()
