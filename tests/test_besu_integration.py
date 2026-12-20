"""Backend integration tests with an isolated fake RPC client, not real Besu."""
import importlib
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient
from server import besu_client


class RPCError(RuntimeError):
    def __init__(self, status="failed", transaction_hash=None):
        self.status = status
        self.transaction_hash = transaction_hash


class FakeBesu:
    identity = {
        "chain_id": 1337,
        "genesis_hash": "0x" + "1" * 64,
        "contract_address": "0x" + "2" * 40,
    }
    tx = "0x" + "3" * 64

    def __init__(self):
        self.record = None
        self.mode = "ok"
        self.submissions = 0

    def register_audit(self, f, r, *, on_prepared):
        if self.mode == "down":
            raise RPCError()
        on_prepared(self.tx, self.identity)
        self.submissions += 1
        self.record = {
            "audit_id": 1,
            "transaction_hash": self.tx,
            "block_number": 9,
            "audit_network": dict(self.identity),
            "file_hash": f,
            "report_hash": r,
        }
        if self.mode == "pending":
            raise RPCError("pending", self.tx)
        return {
            k: self.record[k] for k in (
                "audit_id", "transaction_hash", "block_number", "audit_network"
            )
        }

    def get_confirmed_audit(self, tx):
        if self.mode == "down":
            raise RPCError()
        if self.mode == "pending":
            raise RPCError("pending", tx)
        assert tx == self.tx
        return dict(self.record)


class TestBesuIntegration(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"AI_MODE": "mock", "BLOCKCHAIN_MODE": "real"})
        env.start()
        self.addCleanup(env.stop)
        from server import main
        self.main = importlib.reload(main)
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for name in ("UPLOAD_DIR", "REPORT_DIR", "METADATA_DIR"):
            path = Path(temp.name) / name
            path.mkdir()
            p = patch.object(main, name, path)
            p.start()
            self.addCleanup(p.stop)
        self.besu = FakeBesu()
        p = patch.object(besu_client, "client", return_value=self.besu)
        p.start()
        self.addCleanup(p.stop)
        self.http = self.enterContext(TestClient(main.app))

    def upload(self, expected_status=201):
        response = self.http.post(
            "/api/upload", files={"file": ("sample.log", b"test log\n")}
        )
        self.assertEqual(response.status_code, expected_status, response.text)
        return response.json()

    def verify(self, file_id, status=200):
        response = self.http.get(f"/api/verify/{file_id}")
        self.assertEqual(response.status_code, status, response.text)
        return response.json()

    def test_confirmed(self):
        data = self.upload()
        self.assertEqual(data["audit_status"], "confirmed")
        self.assertEqual(data["audit_id"], 1)
        self.assertEqual(data["transaction_hash"], self.besu.tx)
        result = self.verify(data["file_id"])
        self.assertEqual(result["verification_source"], "besu_registry")
        self.assertTrue(result["blockchain_verified"])
        self.assertTrue(result["overall_integrity"])
        self.assertEqual(self.besu.submissions, 1)
        self.assertEqual(self.http.get("/api/info").json()["blockchain_mode"], "real")

    def test_tampered_log(self):
        data = self.upload()
        path = self.main.UPLOAD_DIR / f"{data['file_id']}.log"
        path.write_bytes(b"changed")
        result = self.verify(data["file_id"])
        self.assertFalse(result["file_integrity"])
        self.assertFalse(result["blockchain_verified"])

    def test_tampered_report(self):
        data = self.upload()
        path = self.main.REPORT_DIR / f"{data['file_id']}.json"
        path.write_bytes(path.read_bytes() + b"\n")
        result = self.verify(data["file_id"])
        self.assertFalse(result["report_integrity"])
        self.assertFalse(result["blockchain_verified"])

    def test_tampered_local_reference(self):
        data = self.upload()
        path = self.main.METADATA_DIR / f"{data['file_id']}.json"
        meta = json.loads(path.read_text())
        meta["file_sha256"] = "0" * 64
        path.write_text(json.dumps(meta))
        self.assertFalse(self.http.get(
            f"/api/verify-local/{data['file_id']}"
        ).json()["overall_integrity"])
        self.assertTrue(self.verify(data["file_id"])["blockchain_verified"])

    def test_mismatching_audit_id(self):
        data = self.upload()
        path = self.main.METADATA_DIR / f"{data['file_id']}.json"
        meta = json.loads(path.read_text())
        meta["audit_id"] = 2
        path.write_text(json.dumps(meta))
        self.verify(data["file_id"], 409)

    def test_network_mismatch(self):
        data = self.upload()
        self.besu.record["audit_network"] = {**self.besu.identity, "chain_id": 123}
        self.verify(data["file_id"], 409)

    def test_unavailable_then_read_failure(self):
        self.besu.mode = "down"
        data = self.upload()
        self.assertEqual(data["audit_status"], "failed")
        self.assertEqual(self.besu.submissions, 0)
        self.assertTrue(self.http.get(
            f"/api/verify-local/{data['file_id']}"
        ).json()["overall_integrity"])
        self.verify(data["file_id"], 409)
        self.besu.mode = "ok"
        data = self.upload()
        self.besu.mode = "down"
        self.verify(data["file_id"], 503)

    def test_pending_recovers_by_read_only(self):
        self.besu.mode = "pending"
        data = self.upload()
        self.assertEqual(data["audit_status"], "pending")
        self.assertEqual(data["transaction_hash"], self.besu.tx)
        self.verify(data["file_id"], 409)
        self.besu.mode = "ok"
        self.assertTrue(self.verify(data["file_id"])["blockchain_verified"])
        self.assertEqual(self.besu.submissions, 1)

    def test_prepared_write_fails_no_submission(self):
        with patch.object(self.main, "write_json_atomic", side_effect=OSError("test")):
            data = self.upload(500)
        file_id = data["detail"]["file_id"]
        self.assertEqual(self.besu.submissions, 0)
        self.assertTrue(self.http.get(f"/api/verify-local/{file_id}").json()["overall_integrity"])
        self.verify(file_id, 409)

    def test_final_write_fails_retains_transaction(self):
        real_write = self.main.write_json_atomic
        calls = 0

        def write(path, data):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("test")
            real_write(path, data)

        with patch.object(self.main, "write_json_atomic", side_effect=write):
            response = self.upload(500)
        file_id = response["detail"]["file_id"]
        meta = self.http.get(f"/api/metadata/{file_id}").json()
        self.assertEqual(meta["audit_status"], "pending")
        self.assertEqual(meta["transaction_hash"], self.besu.tx)
        self.assertTrue(self.verify(file_id)["blockchain_verified"])
        self.assertEqual(self.besu.submissions, 1)


if __name__ == "__main__":
    unittest.main()
