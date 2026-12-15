import sys
import unittest
from datetime import date
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from server import APP_VERSION, live_compliance_payload, live_rate_limit_payload, safe_startup_configs


class LiveQualificationTests(unittest.TestCase):
    def test_safe_startup_forces_lock_pause_prerequisites(self):
        adapter, risk = safe_startup_configs(
            {
                "live_trading_locked": False,
                "ths": {"enable_order_placement": True, "detect_process_only": False},
            },
            {"live_trading_locked": False, "max_daily_loss": 1000},
        )
        self.assertTrue(adapter["live_trading_locked"])
        self.assertFalse(adapter["ths"]["enable_order_placement"])
        self.assertTrue(adapter["ths"]["detect_process_only"])
        self.assertTrue(risk["live_trading_locked"])
        self.assertEqual(risk["max_daily_loss"], 1000)

    def test_missing_compliance_evidence_blocks(self):
        payload = live_compliance_payload({}, at=date(2026, 7, 31))
        self.assertFalse(payload["ready"])
        self.assertTrue(all(not item["ready"] for item in payload["checks"]))

    def test_complete_current_evidence_passes(self):
        payload = live_compliance_payload(
            {
                "program_trading_report": {
                    "confirmed": True,
                    "broker_name": "测试券商",
                    "confirmation_reference": "REPORT-001",
                    "confirmed_at": "2026-07-01",
                    "reported_software": "AIQuantAgent",
                    "reported_version": APP_VERSION,
                },
                "broker_agreement": {
                    "confirmed": True,
                    "confirmation_reference": "AGREEMENT-001",
                    "confirmed_at": "2026-07-01",
                },
                "system_validation": {
                    "completed": True,
                    "record_reference": "TEST-001",
                    "tested_at": "2026-07-15",
                    "valid_days": 90,
                },
                "emergency_drill": {
                    "completed": True,
                    "record_reference": "DRILL-001",
                    "tested_at": "2026-07-15",
                    "valid_days": 90,
                },
            },
            at=date(2026, 7, 31),
        )
        self.assertTrue(payload["ready"])

    def test_stale_test_or_version_mismatch_blocks(self):
        config = {
            "program_trading_report": {
                "confirmed": True,
                "broker_name": "测试券商",
                "confirmation_reference": "REPORT-001",
                "confirmed_at": "2026-01-01",
                "reported_software": "AIQuantAgent",
                "reported_version": "v0.0.0",
            },
            "broker_agreement": {
                "confirmed": True,
                "confirmation_reference": "AGREEMENT-001",
                "confirmed_at": "2026-01-01",
            },
            "system_validation": {
                "completed": True,
                "record_reference": "TEST-OLD",
                "tested_at": "2026-01-01",
                "valid_days": 90,
            },
            "emergency_drill": {
                "completed": True,
                "record_reference": "DRILL-OLD",
                "tested_at": "2026-01-01",
                "valid_days": 90,
            },
        }
        payload = live_compliance_payload(config, at=date(2026, 7, 31))
        self.assertFalse(payload["ready"])
        self.assertFalse(next(item for item in payload["checks"] if item["key"] == "program_report")["ready"])
        self.assertFalse(next(item for item in payload["checks"] if item["key"] == "system_validation")["ready"])

    def test_rate_limits_require_low_frequency_bounds(self):
        valid = live_rate_limit_payload(
            {
                "max_orders_per_second": 1,
                "max_orders_per_day": 100,
                "max_cancel_ratio_pct": 50,
                "max_consecutive_errors": 3,
            }
        )
        invalid = live_rate_limit_payload(
            {
                "max_orders_per_second": 300,
                "max_orders_per_day": 20000,
                "max_cancel_ratio_pct": 99,
                "max_consecutive_errors": 20,
            }
        )
        self.assertTrue(valid["ready"])
        self.assertFalse(invalid["ready"])


if __name__ == "__main__":
    unittest.main()
