import unittest

from backend.adapters.ths_adapter import ThsAdapter


class ThsPositionParsingTests(unittest.TestCase):
    def setUp(self):
        self.adapter = ThsAdapter({})

    def test_real_headerless_ocr_row_parses_by_column(self):
        text = "| =: | 513880 | 日经225 800 800 800 0.00 2.4445 2.0240 -341.400 -17.200 63.20"

        positions = self.adapter._extract_positions_from_text(text)

        self.assertEqual(len(positions), 1)
        position = positions[0]
        self.assertEqual(position["code"], "513880")
        self.assertEqual(position["name"], "日经225")
        self.assertEqual(position["balance"], 800)
        self.assertEqual(position["quantity"], 800)
        self.assertEqual(position["available"], 800)
        self.assertEqual(position["frozen"], 0)
        self.assertEqual(position["cost_price"], 2.4445)
        self.assertEqual(position["last_price"], 2.024)
        self.assertEqual(position["pnl"], -341.4)
        self.assertEqual(position["pnl_ratio"], -17.2)
        self.assertEqual(position["daily_pnl"], 63.2)

    def test_inconsistent_quantity_row_is_rejected(self):
        text = "513880 日经225 800 800 900 0 2.4445 2.0240 -341.4"

        self.assertEqual(self.adapter._extract_positions_from_text(text), [])

    def test_valid_row_can_prove_position_channel_when_header_is_missed(self):
        text = "513880 日经225 800 800 800 0 2.4445 2.0240 -341.4"
        positions = self.adapter._extract_positions_from_text(text)

        checks = self.adapter._ocr_field_checks(
            {
                "updated_at": "2026-07-31 23:32:59",
                "page_detection": {"state": "funds_page"},
            },
            {"available_cash": 1488.54, "total_asset": 3107.74},
            positions,
            {"positions": text},
        )

        self.assertTrue(checks["positions_channel_ready"])
        self.assertTrue(checks["position_rows_valid"])
        self.assertFalse(checks["position_headers_ready"])


if __name__ == "__main__":
    unittest.main()
