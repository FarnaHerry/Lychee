"""Android emulator failure regressions; run with Python's unittest."""

from contextlib import ExitStack, redirect_stderr
import importlib.util
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch


SCRIPT = Path(__file__).resolve().parents[1] / ".github/scripts/package_mobile.py"
SPEC = importlib.util.spec_from_file_location("package_mobile_smoke", SCRIPT)
MOBILE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOBILE)


class AndroidCommandFailures(unittest.TestCase):
    def test_emulator_exit_interrupts_pending_adb_and_reaps_it(self):
        emulator = Mock()
        emulator.poll.side_effect = [None, 1]
        adb = Mock()
        adb.communicate.side_effect = subprocess.TimeoutExpired("adb", 1)
        adb.poll.return_value = None
        with patch.object(MOBILE.subprocess, "Popen", return_value=adb) as launch, \
                patch.object(MOBILE.time, "monotonic", return_value=0):
            with self.assertRaisesRegex(RuntimeError, "exited with status 1.*emulator.log"):
                MOBILE.android_run(emulator, ["adb", "wait-for-device"], timeout=180)
        launch.assert_called_once()
        adb.communicate.assert_called_once_with(timeout=1)
        adb.kill.assert_called_once_with()
        adb.wait.assert_called_once_with(timeout=15)

    def test_live_emulator_does_not_make_adb_wait_unbounded(self):
        emulator = Mock()
        emulator.poll.return_value = None
        adb = Mock()
        adb.communicate.side_effect = subprocess.TimeoutExpired("adb", 1)
        adb.poll.return_value = None
        with patch.object(MOBILE.subprocess, "Popen", return_value=adb), \
                patch.object(MOBILE.time, "monotonic", side_effect=[0, 0, 180]):
            with self.assertRaises(subprocess.TimeoutExpired) as raised:
                MOBILE.android_run(emulator, ["adb", "wait-for-device"], timeout=180)
        self.assertEqual(raised.exception.cmd, ["adb", "wait-for-device"])
        self.assertEqual(raised.exception.timeout, 180)
        adb.kill.assert_called_once_with()
        adb.wait.assert_called_once_with(timeout=15)


class AndroidSmokeFailures(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.root = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.stack.enter_context(patch.object(MOBILE, "ROOT", self.root))
        self.errors = self.stack.enter_context(redirect_stderr(io.StringIO()))
        self.emulator = Mock()
        self.emulator.poll.return_value = None
        self.stack.enter_context(patch.object(MOBILE.subprocess, "Popen", return_value=self.emulator))
        self.device = self.stack.enter_context(patch.object(MOBILE, "android_run"))
        self.logs = self.stack.enter_context(patch.object(MOBILE.subprocess, "run"))
        self.logs.return_value = subprocess.CompletedProcess(["adb", "logcat", "-d"], 0, b"device log\n")
        self.stack.enter_context(patch.object(MOBILE.time, "sleep"))

    def smoke(self):
        MOBILE.android_smoke(self.root / "sdk", self.root / "app.apk", "org.example.lychee")

    def test_dead_emulator_skips_disconnected_logcat_and_keeps_startup_error(self):
        failure = RuntimeError("Android emulator exited with status 1")
        self.device.side_effect = failure
        self.emulator.poll.return_value = 1
        with self.assertRaises(RuntimeError) as raised:
            self.smoke()
        self.assertIs(raised.exception, failure)
        self.logs.assert_not_called()
        self.emulator.terminate.assert_not_called()
        self.assertIn("Emulator exited", (self.root / ".huxerui/mobile-smoke/android/logcat.txt").read_text())

    def test_logcat_timeout_never_replaces_device_timeout(self):
        failure = subprocess.TimeoutExpired(["adb", "wait-for-device"], 180)
        self.device.side_effect = failure
        self.logs.side_effect = subprocess.TimeoutExpired(["adb", "logcat", "-d"], 15)
        with self.assertRaises(subprocess.TimeoutExpired) as raised:
            self.smoke()
        self.assertIs(raised.exception, failure)
        self.assertTrue(any("logcat diagnostics failed" in note for note in failure.__notes__))
        self.emulator.terminate.assert_called_once_with()
        self.emulator.wait.assert_called_once_with(timeout=15)

    def test_boot_deadline_and_diagnostic_write_failure_still_reap_emulator(self):
        self.device.side_effect = [
            subprocess.CompletedProcess(["adb", "wait-for-device"], 0),
            subprocess.CompletedProcess(["adb", "shell", "getprop"], 0, "0\n"),
        ]
        self.emulator.wait.side_effect = [subprocess.TimeoutExpired("emulator", 15), -9]
        with patch.object(MOBILE.time, "monotonic", side_effect=[0, 0, 181]), \
                patch.object(Path, "write_bytes", side_effect=OSError("diagnostics disk full")):
            with self.assertRaisesRegex(RuntimeError, "did not finish booting") as raised:
                self.smoke()
        self.assertTrue(any("diagnostics disk full" in note for note in raised.exception.__notes__))
        self.emulator.terminate.assert_called_once_with()
        self.emulator.kill.assert_called_once_with()
        self.assertEqual([call.kwargs for call in self.emulator.wait.call_args_list],
                         [{"timeout": 15}, {"timeout": 15}])
        self.assertEqual(self.device.call_count, 2)

    def test_boot_probe_timeout_keeps_error_when_logcat_cannot_start(self):
        failure = subprocess.TimeoutExpired(["adb", "shell", "getprop"], 15)
        self.device.side_effect = [subprocess.CompletedProcess(["adb", "wait-for-device"], 0), failure]
        self.logs.side_effect = OSError("adb unavailable")
        with self.assertRaises(subprocess.TimeoutExpired) as raised:
            self.smoke()
        self.assertIs(raised.exception, failure)
        self.assertTrue(any("adb unavailable" in note for note in failure.__notes__))
        self.emulator.terminate.assert_called_once_with()

    def test_emulator_exit_during_stability_window_aborts_without_screenshot(self):
        self.device.side_effect = [
            subprocess.CompletedProcess(["adb", "wait-for-device"], 0),
            subprocess.CompletedProcess(["adb", "shell", "getprop"], 0, "1\n"),
            subprocess.CompletedProcess(["adb", "shell", "input"], 0),
            subprocess.CompletedProcess(["adb", "install"], 0),
            subprocess.CompletedProcess(["adb", "logcat", "-c"], 0),
            subprocess.CompletedProcess(["adb", "shell", "am"], 0, "Status: ok\n"),
            subprocess.CompletedProcess(["adb", "shell", "pidof"], 0, "123\n"),
        ]
        self.emulator.wait.return_value = 1
        with self.assertRaisesRegex(RuntimeError, "exited with status 1 during smoke"):
            self.smoke()
        self.assertFalse((self.root / ".huxerui/mobile-smoke/android/launch.png").exists())


if __name__ == "__main__":
    unittest.main()
