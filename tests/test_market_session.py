import sys
import unittest
from datetime import datetime
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from server import market_session_payload, trading_day_payload


class TradingCalendarTests(unittest.TestCase):
    def test_official_weekday_holiday_is_closed(self):
        session = market_session_payload(datetime(2026, 1, 2, 10, 0))
        self.assertFalse(session["is_open"])
        self.assertEqual(session["trading_day"]["state"], "holiday_closed")
        self.assertEqual(session["trading_day"]["holiday_name"], "元旦")

    def test_first_day_after_spring_festival_is_open(self):
        session = market_session_payload(datetime(2026, 2, 24, 10, 0))
        self.assertTrue(session["is_open"])
        self.assertEqual(session["trading_day"]["state"], "trading_day")

    def test_weekend_is_closed(self):
        session = market_session_payload(datetime(2026, 7, 25, 10, 0))
        self.assertFalse(session["is_open"])
        self.assertEqual(session["trading_day"]["state"], "weekend_closed")

    def test_unknown_year_fails_closed(self):
        session = market_session_payload(datetime(2027, 7, 30, 10, 0))
        self.assertFalse(session["is_open"])
        self.assertEqual(session["trading_day"]["state"], "calendar_missing")

    def test_session_boundaries(self):
        cases = [
            (datetime(2026, 7, 30, 9, 24), False),
            (datetime(2026, 7, 30, 9, 25), True),
            (datetime(2026, 7, 30, 11, 30), True),
            (datetime(2026, 7, 30, 11, 31), False),
            (datetime(2026, 7, 30, 13, 0), True),
            (datetime(2026, 7, 30, 15, 0), True),
            (datetime(2026, 7, 30, 15, 1), False),
        ]
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(market_session_payload(value)["is_open"], expected)

    def test_calendar_payload_exposes_sources(self):
        payload = trading_day_payload(datetime(2026, 7, 30))
        self.assertEqual(payload["state"], "trading_day")
        self.assertEqual(payload["verified_at"], "2026-07-30")
        self.assertEqual(len(payload["source_urls"]), 2)

    def test_malformed_calendar_fails_closed(self):
        payload = trading_day_payload(datetime(2026, 7, 30), calendar_config=[])
        self.assertFalse(payload["is_trading_day"])
        self.assertEqual(payload["state"], "calendar_invalid")

    def test_unverified_calendar_fails_closed(self):
        payload = trading_day_payload(
            datetime(2026, 7, 30),
            calendar_config={
                "years": {
                    "2026": {
                        "verified_at": "",
                        "sources": [],
                        "closed_ranges": [],
                        "closed_dates": [],
                    }
                }
            },
        )
        self.assertFalse(payload["is_trading_day"])
        self.assertEqual(payload["state"], "calendar_invalid")


if __name__ == "__main__":
    unittest.main()
