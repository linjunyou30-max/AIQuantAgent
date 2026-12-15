import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from server import API_MAX_BODY_BYTES, api_request_rejection, trusted_local_origin


class ApiSecurityTests(unittest.TestCase):
    def test_local_same_origin_is_trusted(self):
        self.assertTrue(trusted_local_origin("http://127.0.0.1:8765", 8765))
        self.assertTrue(trusted_local_origin("http://localhost:8765", 8765))
        self.assertTrue(trusted_local_origin("http://[::1]:8765", 8765))

    def test_wrong_host_or_port_is_rejected(self):
        self.assertFalse(trusted_local_origin("https://example.com", 8765))
        self.assertFalse(trusted_local_origin("http://127.0.0.1:9999", 8765))
        self.assertFalse(trusted_local_origin("null", 8765))

    def test_cross_site_browser_request_is_rejected(self):
        rejection = api_request_rejection(
            method="POST",
            origin="https://example.com",
            fetch_site="cross-site",
            content_type="application/json",
            content_length="2",
            port=8765,
        )
        self.assertEqual(rejection[0], 403)

    def test_local_script_without_origin_is_allowed(self):
        rejection = api_request_rejection(
            method="POST",
            origin=None,
            fetch_site=None,
            content_type="application/json; charset=utf-8",
            content_length="2",
            port=8765,
        )
        self.assertIsNone(rejection)

    def test_non_json_body_is_rejected(self):
        rejection = api_request_rejection(
            method="POST",
            origin="http://127.0.0.1:8765",
            fetch_site="same-origin",
            content_type="application/x-www-form-urlencoded",
            content_length="8",
            port=8765,
        )
        self.assertEqual(rejection[0], 415)

    def test_oversized_body_is_rejected(self):
        rejection = api_request_rejection(
            method="POST",
            origin=None,
            fetch_site=None,
            content_type="application/json",
            content_length=str(API_MAX_BODY_BYTES + 1),
            port=8765,
        )
        self.assertEqual(rejection[0], 413)

    def test_empty_post_body_remains_compatible(self):
        rejection = api_request_rejection(
            method="POST",
            origin="http://localhost:8765",
            fetch_site="same-origin",
            content_type=None,
            content_length=None,
            port=8765,
        )
        self.assertIsNone(rejection)


if __name__ == "__main__":
    unittest.main()
