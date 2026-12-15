import unittest

from backend.adapters.ths_adapter import (
    OCR_CAPTURE_HISTORY_LIMIT,
    build_ocr_capture_intent,
    merge_ocr_snapshot,
    normalize_expected_ocr_page,
    prepend_ocr_capture_attempt,
)


class OcrCaptureGuardTests(unittest.TestCase):
    def test_expected_page_validation(self):
        self.assertEqual(normalize_expected_ocr_page(" orders "), "orders")
        self.assertIsNone(normalize_expected_ocr_page(""))
        with self.assertRaises(ValueError):
            normalize_expected_ocr_page("positions")

    def test_capture_intent_reports_match_and_mismatch(self):
        matched = build_ocr_capture_intent("fills", "fills_page")
        self.assertTrue(matched["matched"])
        self.assertEqual(matched["actual_label"], "当日成交")

        mismatched = build_ocr_capture_intent("orders", "funds_page")
        self.assertFalse(mismatched["matched"])
        self.assertEqual(mismatched["expected_label"], "当日委托")
        self.assertEqual(mismatched["actual_label"], "资金股份")

    def test_mismatch_preserves_all_existing_snapshots(self):
        previous = {
            "funds": {"updated_at": "old-funds"},
            "orders": {"updated_at": "old-orders"},
        }
        merged, updated_key = merge_ocr_snapshot(
            previous,
            {"updated_at": "new-funds"},
            "funds_page",
            "orders",
        )
        self.assertEqual(merged, previous)
        self.assertIsNone(updated_key)

    def test_matching_page_updates_only_its_snapshot(self):
        previous = {
            "funds": {"updated_at": "old-funds"},
            "orders": {"updated_at": "old-orders"},
        }
        merged, updated_key = merge_ocr_snapshot(
            previous,
            {"updated_at": "new-orders"},
            "orders_page",
            "orders",
        )
        self.assertEqual(updated_key, "orders")
        self.assertEqual(merged["funds"]["updated_at"], "old-funds")
        self.assertEqual(merged["orders"]["updated_at"], "new-orders")

    def test_incomplete_matching_page_preserves_existing_snapshot(self):
        previous = {"funds": {"updated_at": "old-funds"}}
        merged, updated_key = merge_ocr_snapshot(
            previous,
            {"updated_at": "incomplete-funds"},
            "funds_page",
            "funds",
            allow_update=False,
        )
        self.assertEqual(merged, previous)
        self.assertIsNone(updated_key)

    def test_capture_history_is_newest_first_and_bounded(self):
        history = [{"status": f"old-{index}"} for index in range(OCR_CAPTURE_HISTORY_LIMIT)]
        merged = prepend_ocr_capture_attempt(history, {"status": "new"})
        self.assertEqual(len(merged), OCR_CAPTURE_HISTORY_LIMIT)
        self.assertEqual(merged[0]["status"], "new")
        self.assertEqual(merged[-1]["status"], f"old-{OCR_CAPTURE_HISTORY_LIMIT - 2}")


if __name__ == "__main__":
    unittest.main()
