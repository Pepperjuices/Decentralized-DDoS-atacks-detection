
import unittest
import json
import tempfile

from pathlib import Path
from datetime import datetime, timedelta
from ai.analyzer import analyze_log


LOG_DIR = Path(__file__).resolve().parents[1] / "test_logs"


class TestAnalyzer(unittest.TestCase):

    def test_request_count(self):

        expected = {
            "normal.log": 592,
            "attack.log": 6064,
            "mixed.log": 1476
        }

        for filename, count in expected.items():

            with self.subTest(filename=filename):

                report = analyze_log(
                    LOG_DIR / filename
                )

                self.assertEqual(
                    report["total_requests"], count
                )


    def test_model_version(self):

        report = analyze_log(LOG_DIR / "mixed.log")

        self.assertEqual(
            report["model"],
            "isolation_forest_v3_high_sensitivity"
        )


    def test_json_serialization(self):

        report = analyze_log(LOG_DIR / "mixed.log")

        json.dumps(report, allow_nan=False)


    def test_report_structure(self):

        report = analyze_log(LOG_DIR / "mixed.log")

        self.assertEqual(
            set(report),
            {
                "model",
                "total_requests",
                "suspicious",
                "anomalies"
            }
        )

        self.assertIsInstance(report["anomalies"], list)

        self.assertEqual(
            report["suspicious"],
            bool(report["anomalies"])
        )


    def test_detection_modes(self):

        for mode in ["standard", "high_sensitivity"]:

            report = analyze_log(
                LOG_DIR / "mixed.log",
                mode=mode
            )

            self.assertEqual(
                report["model"],
                f"isolation_forest_v3_{mode}"
            )


    def test_sensitivity(self):

        standard = analyze_log(
            LOG_DIR / "mixed.log",
            mode="standard"
        )

        sensitive = analyze_log(
            LOG_DIR / "mixed.log",
            mode="high_sensitivity"
        )

        standard_windows = {
            (a["start"], a["end"])
            for a in standard["anomalies"]
        }

        sensitive_windows = {
            (a["start"], a["end"])
            for a in sensitive["anomalies"]
        }

        self.assertTrue(
            standard_windows.issubset(
                sensitive_windows
            )
        )


    def test_anomaly_intervals(self):

        report = analyze_log(LOG_DIR / "mixed.log")

        for anomaly in report["anomalies"]:

            start = datetime.fromisoformat(
                anomaly["start"]
            )

            end = datetime.fromisoformat(
                anomaly["end"]
            )

            self.assertEqual(
                end - start,
                timedelta(seconds=10)
            )

            self.assertGreater(
                anomaly["request_count"], 0
            )


    def test_reproducibility(self):

        path = LOG_DIR / "mixed.log"

        self.assertEqual(
            analyze_log(path),
            analyze_log(path)
        )


    def test_file_integrity(self):

        path = LOG_DIR / "mixed.log"

        before = path.read_bytes()

        analyze_log(path)

        self.assertEqual(
            before,
            path.read_bytes()
        )


    def test_empty_file(self):

        with tempfile.TemporaryDirectory() as directory:

            path = Path(directory) / "empty.log"
            path.touch()

            with self.assertRaises(ValueError):
                analyze_log(path)


    def test_invalid_file(self):

        with tempfile.TemporaryDirectory() as directory:

            path = Path(directory) / "invalid.log"

            path.write_text("Invalid Nginx log")

            with self.assertRaises(ValueError):
                analyze_log(path)


    def test_missing_file(self):

        with tempfile.TemporaryDirectory() as directory:

            path = Path(directory) / "missing.log"

            with self.assertRaises(FileNotFoundError):
                analyze_log(path)


    def test_unknown_mode(self):

        with self.assertRaises(ValueError):

            analyze_log(
                LOG_DIR / "mixed.log",
                mode="unknown"
            )


if __name__ == "__main__":
    unittest.main()
