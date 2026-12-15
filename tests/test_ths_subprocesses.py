import subprocess
import unittest
from unittest.mock import patch

from backend.adapters.ths_adapter import ThsAdapter, hidden_subprocess_flags


class ThsSubprocessTests(unittest.TestCase):
    def setUp(self):
        self.adapter = ThsAdapter({})

    @patch("backend.adapters.ths_adapter.platform.system", return_value="Windows")
    def test_windows_uses_no_window_flag(self, _mock_system):
        self.assertEqual(
            hidden_subprocess_flags(),
            getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    @patch("backend.adapters.ths_adapter.platform.system", return_value="Windows")
    @patch("backend.adapters.ths_adapter.subprocess.run")
    def test_process_scan_hides_child_console(self, mock_run, _mock_system):
        mock_run.return_value.stdout = ""

        self.adapter._windows_process_entries()

        self.assertEqual(
            mock_run.call_args.kwargs["creationflags"],
            getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    @patch("backend.adapters.ths_adapter.platform.system", return_value="Windows")
    @patch("backend.adapters.ths_adapter.subprocess.run")
    def test_window_scan_hides_powershell_console(self, mock_run, _mock_system):
        mock_run.return_value.stdout = "[]"

        self.adapter._visible_windows()

        args = mock_run.call_args.args[0]
        self.assertEqual(args[0], "powershell")
        self.assertEqual(
            mock_run.call_args.kwargs["creationflags"],
            getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )


if __name__ == "__main__":
    unittest.main()
