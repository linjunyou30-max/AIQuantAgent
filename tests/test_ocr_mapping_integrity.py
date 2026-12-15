import gc
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import server


def scan_fixture(*, width=1118, height=637, title="网上股票交易系统5.0", class_name="Afx:******"):
    return {
        "updated_at": "2026-08-07 10:00:00",
        "screenshot": {
            "url": "/data/ocr_captures/window.png",
            "latest_url": "/data/ocr_captures/latest_window.png",
            "width": width,
            "height": height,
        },
        "window": {
            "backend": "win32",
            "pid": 12345,
            "title": title,
            "class_name": class_name,
            "rectangle": {"left": 100, "top": 70, "right": 100 + width, "bottom": 70 + height},
        },
    }


class OcrMappingIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.mapping_path = Path(self.temp_dir.name) / "mapping.json"
        self.path_patch = patch.object(server, "OCR_COORDINATE_MAP_PATH", self.mapping_path)
        self.path_patch.start()
        self.scan = scan_fixture()
        self.scan_patch = patch.object(server, "adapter_ocr_scan_payload", side_effect=lambda scan_now=False: self.scan)
        self.scan_patch.start()

    def tearDown(self):
        self.scan_patch.stop()
        self.path_patch.stop()
        gc.collect()
        self.temp_dir.cleanup()

    def test_environment_ignores_pid_position_and_capture_time(self):
        first = server.ocr_mapping_environment(scan_fixture())
        changed_runtime = scan_fixture()
        changed_runtime["updated_at"] = "2026-08-07 10:01:00"
        changed_runtime["window"]["pid"] = 99999
        changed_runtime["window"]["rectangle"] = {"left": 500, "top": 300, "right": 1618, "bottom": 937}
        second = server.ocr_mapping_environment(changed_runtime)
        self.assertTrue(first["ready"])
        self.assertEqual(first["fingerprint"], second["fingerprint"])

    def test_environment_changes_with_window_size_or_identity(self):
        baseline = server.ocr_mapping_environment(scan_fixture())
        resized = server.ocr_mapping_environment(scan_fixture(width=1200))
        renamed = server.ocr_mapping_environment(scan_fixture(title="另一交易窗口"))
        self.assertNotEqual(baseline["fingerprint"], resized["fingerprint"])
        self.assertNotEqual(baseline["fingerprint"], renamed["fingerprint"])

    def test_saved_point_is_bound_and_invalidated_after_resize(self):
        saved = server.save_ocr_coordinate_mapping(
            {"action": "set", "target": "buy_tab", "x_ratio": 0.1, "y_ratio": 0.2}
        )
        self.assertEqual(saved["targets"][0]["status"], "mapped")
        stored = json.loads(self.mapping_path.read_text(encoding="utf-8"))
        self.assertEqual(stored["schema_version"], 2)
        self.assertEqual(
            stored["points"]["buy_tab"]["environment_fingerprint"],
            saved["environment"]["fingerprint"],
        )

        self.scan = scan_fixture(width=1200)
        changed = server.ocr_coordinate_mapping_payload()
        self.assertEqual(changed["mapping_state"], "environment_changed")
        self.assertEqual(changed["mapped_required_count"], 0)
        self.assertEqual(changed["stale_required_count"], 1)
        self.assertNotIn("buy_tab", changed["points"])
        self.assertIn("buy_tab", changed["stale_points"])

    def test_legacy_unbound_point_requires_recalibration(self):
        self.mapping_path.write_text(
            json.dumps({"points": {"buy_tab": {"x_ratio": 0.1, "y_ratio": 0.2}}}),
            encoding="utf-8",
        )
        mapping = server.ocr_coordinate_mapping_payload()
        target = next(item for item in mapping["targets"] if item["key"] == "buy_tab")
        self.assertEqual(mapping["mapping_state"], "environment_changed")
        self.assertFalse(target["mapped"])
        self.assertTrue(target["stale"])
        self.assertEqual(target["stale_point"]["environment_status"], "unbound")

    def test_complete_requires_all_points_in_current_environment(self):
        for target in server.OCR_COORDINATE_TARGETS:
            server.save_ocr_coordinate_mapping(
                {"action": "set", "target": target["key"], "x_ratio": 0.25, "y_ratio": 0.75}
            )
        mapping = server.ocr_coordinate_mapping_payload()
        self.assertTrue(mapping["complete"])
        self.assertEqual(mapping["mapping_state"], "complete")
        self.assertEqual(mapping["mapped_required_count"], mapping["required_count"])
        self.assertEqual(mapping["stale_count"], 0)


if __name__ == "__main__":
    unittest.main()
