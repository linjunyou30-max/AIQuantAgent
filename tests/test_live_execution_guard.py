import gc
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch


BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import server


class LiveExecutionGuardTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_patch = patch.object(server, "DB_PATH", Path(self.temp_dir.name) / "guard.db")
        self.db_patch.start()
        server.init_db()
        self.dispatch_ready = False
        self.extra_blockers = []
        self.preflight_patch = patch.object(server, "live_order_preflight", side_effect=self._preflight)
        self.preflight_patch.start()
        payload = {
            "code": "513880",
            "name": "日经ETF",
            "direction": "买入",
            "quantity": 100,
            "price": 2.02,
            "risk_result": "通过",
        }
        with server.connect_db() as conn:
            cursor = conn.execute(
                "insert into orders(code,payload,status,created_at) values(?,?,?,?)",
                ("513880", server.json.dumps(payload, ensure_ascii=False), "待审批", datetime.now().isoformat(timespec="seconds")),
            )
            self.order_id = int(cursor.lastrowid)
        self.session = server.start_live_shadow_session(self.order_id)

    def tearDown(self):
        self.preflight_patch.stop()
        self.db_patch.stop()
        self.session = None
        gc.collect()
        self.temp_dir.cleanup()

    def _preflight(self, order_id, dashboard=None):
        blockers = [] if self.dispatch_ready else [
            {"key": "execution_channel", "name": "真实下单通道", "status": "block", "required": True},
            {"key": "live_lock", "name": "实盘总锁", "status": "block", "required": True},
        ]
        blockers.extend(self.extra_blockers)
        order = {
            "id": order_id,
            "status": "待审批",
            "code": "513880",
            "name": "日经ETF",
            "direction": "买入",
            "quantity": 100,
            "price": 2.02,
            "gross_amount": 202.0,
        }
        return {"blockers": blockers, "preview": {"order": order}, "score": 90}

    def _arm(self):
        challenge = server.create_live_authorization_challenge(self.order_id, self.session["id"])
        result = server.confirm_live_authorization(
            challenge["authorization"]["id"],
            challenge["confirmation_text"],
        )
        return result

    def test_challenge_requires_all_non_driver_checks(self):
        self.extra_blockers = [{"key": "account_fields", "name": "资金字段", "status": "block", "required": True}]
        with self.assertRaisesRegex(ValueError, "资金字段"):
            server.create_live_authorization_challenge(self.order_id, self.session["id"])

    def test_confirmation_is_exact_and_token_is_hash_only(self):
        challenge = server.create_live_authorization_challenge(self.order_id, self.session["id"])
        with self.assertRaisesRegex(ValueError, "确认文本不匹配"):
            server.confirm_live_authorization(challenge["authorization"]["id"], "确认")
        armed = server.confirm_live_authorization(
            challenge["authorization"]["id"], challenge["confirmation_text"]
        )
        with server.connect_db() as conn:
            row = conn.execute(
                "select token_hash,state from live_execution_authorizations where id=?",
                (challenge["authorization"]["id"],),
            ).fetchone()
        self.assertEqual(row["state"], "armed")
        self.assertNotEqual(row["token_hash"], armed["token"])
        self.assertEqual(len(row["token_hash"]), 64)

    def test_token_is_consumed_before_driver_safe_rejection(self):
        armed = self._arm()
        self.dispatch_ready = True
        result = server.execute_live_authorized_request(armed["authorization"]["id"], armed["token"])
        self.assertFalse(result["ok"])
        self.assertEqual(result["state"], "driver_unavailable")
        self.assertFalse(result["execution_attempted"])
        with server.connect_db() as conn:
            consumed = conn.execute(
                "select state,token_hash from live_execution_authorizations where id=?",
                (armed["authorization"]["id"],),
            ).fetchone()
        self.assertEqual(consumed["state"], "consumed")
        self.assertIsNone(consumed["token_hash"])
        with self.assertRaisesRegex(ValueError, "已使用"):
            server.execute_live_authorized_request(armed["authorization"]["id"], armed["token"])

    def test_pause_or_restart_can_revoke_armed_tokens(self):
        armed = self._arm()
        revoked = server.revoke_live_authorizations("测试暂停")
        self.assertEqual(revoked, 1)
        with self.assertRaisesRegex(ValueError, "已撤销"):
            server.execute_live_authorized_request(armed["authorization"]["id"], armed["token"])

    def test_error_fuse_blocks_submit_but_not_cancel(self):
        now = datetime(2026, 7, 31, 10, 0, 0)
        attempts = [
            {
                "fingerprint": "abc",
                "action": "submit",
                "outcome": "driver_error",
                "created_at": (now - timedelta(seconds=index + 1)).isoformat(timespec="seconds"),
            }
            for index in range(3)
        ]
        risk = {
            "max_orders_per_second": 1,
            "max_orders_per_day": 100,
            "max_cancel_ratio_pct": 50,
            "max_consecutive_errors": 3,
            "duplicate_order_seconds": 30,
        }
        submit = server.live_execution_rate_decision(attempts, risk, action="submit", fingerprint="abc", at=now)
        cancel = server.live_execution_rate_decision(attempts, risk, action="cancel", fingerprint="cancel-1", at=now)
        self.assertTrue(submit["fused"])
        self.assertFalse(submit["allowed"])
        self.assertTrue(cancel["allowed"])

    def test_duplicate_and_per_second_limit_are_enforced(self):
        now = datetime(2026, 7, 31, 10, 0, 0)
        attempts = [
            {
                "fingerprint": "same-order",
                "action": "submit",
                "outcome": "driver_dispatched",
                "created_at": (now - timedelta(milliseconds=200)).isoformat(timespec="milliseconds"),
            }
        ]
        decision = server.live_execution_rate_decision(
            attempts,
            {
                "max_orders_per_second": 1,
                "max_orders_per_day": 100,
                "max_cancel_ratio_pct": 50,
                "max_consecutive_errors": 3,
                "duplicate_order_seconds": 30,
            },
            action="submit",
            fingerprint="same-order",
            at=now,
        )
        self.assertFalse(decision["allowed"])
        self.assertTrue(any("每秒" in item for item in decision["blockers"]))
        self.assertTrue(any("重复" in item for item in decision["blockers"]))

    def test_invalid_rate_configuration_fails_closed(self):
        decision = server.live_execution_rate_decision(
            [],
            {
                "max_orders_per_second": "invalid",
                "max_orders_per_day": None,
                "max_cancel_ratio_pct": "invalid",
                "max_consecutive_errors": 0,
            },
            action="submit",
            fingerprint="order",
        )
        self.assertFalse(decision["allowed"])
        self.assertTrue(any("参数无效" in item for item in decision["blockers"]))


if __name__ == "__main__":
    unittest.main()
