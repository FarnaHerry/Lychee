"""Mobile emulator and simulator regressions; run with Python's unittest."""

from contextlib import ExitStack, redirect_stderr
import importlib.util
import io
import json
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


def ios_runtime(version, build, *models, available=True, platform="iOS"):
    return {
        "identifier": f"com.apple.CoreSimulator.SimRuntime.{platform}-{version.replace('.', '-')}",
        "version": version,
        "buildversion": build,
        "isAvailable": available,
        "supportedDeviceTypes": [
            {"identifier": f"com.apple.CoreSimulator.SimDeviceType.{model}"} for model in models
        ],
    }


class IOSRuntimeSelection(unittest.TestCase):
    def test_sdk_pairing_wins_over_host_order_and_unrelated_platforms(self):
        matches = {"iphoneos18.5": {"chosenRuntimeBuild": "22F77"}}
        paired = ios_runtime("18.5", "22F77", "iPad-mini", "iPhone-16")
        inventory = [
            ios_runtime("26.2", "23C54", "iPhone-17-Pro"),
            ios_runtime("18.5.2", "patch", "iPhone-16"),
            ios_runtime("18.5", "22F77", "Apple-TV", platform="tvOS"),
            paired,
        ]
        for runtimes in (inventory, reversed(inventory)):
            runtime, model = MOBILE.ios_simulator_profile("18.5", matches, runtimes)
            self.assertEqual(runtime, paired)
            self.assertEqual(model["identifier"], "com.apple.CoreSimulator.SimDeviceType.iPhone-16")

    def test_missing_preferred_image_uses_highest_available_patch_of_sdk(self):
        matches = {"iphoneos18.5": {"chosenRuntimeBuild": "absent"}}
        patch = ios_runtime("18.5.10", "patch10", "iPhone-16")
        inventory = [
            ios_runtime("18.6", "next-minor", "iPhone-16"),
            ios_runtime("18.5", "absent", "iPhone-16", available=False),
            ios_runtime("18.5.11", "tablet-only", "iPad-mini"),
            patch,
            ios_runtime("18.5.9", "patch9", "iPhone-16"),
        ]
        self.assertEqual(MOBILE.ios_simulator_profile("18.5", matches, inventory)[0], patch)

    def test_unrelated_available_iphone_cannot_substitute_for_sdk(self):
        inventory = [ios_runtime("18.50", "different", "iPhone-16"), ios_runtime("26.2", "new", "iPhone-17")]
        with self.assertRaisesRegex(RuntimeError, r"No available iPhone runtime.*18\.5"):
            MOBILE.ios_simulator_profile("18.5", {}, inventory)


class IOSSmokeLifecycle(unittest.TestCase):
    identity = "org.example.lychee"
    owned = "E261F584-55BC-4E98-9452-C6A42AF44E52"
    user_device = "92EF2D06-E4FA-4BB8-8C91-9F66BF77DFC5"

    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch.object(MOBILE, "ROOT", self.root))
        stack.enter_context(patch.object(MOBILE, "run", side_effect=self.xcrun))
        stack.enter_context(patch.object(MOBILE.time, "sleep"))
        self.failures = {}
        self.commands = []
        self.env = {"DEVELOPER_DIR": "/selected/Xcode.app/Contents/Developer"}

    def xcrun(self, arguments, *, timeout, **kwargs):
        if arguments[0] == "/usr/bin/log":
            self.assertIn(self.owned, arguments[-1])
            raise OSError("host log unavailable")
        self.assertEqual(kwargs["env"], self.env)
        if arguments[1] == "--sdk":
            return subprocess.CompletedProcess(arguments, 0, stdout="18.5\n")
        command, *args = arguments[2:]
        self.commands.append((command, args))
        if command in self.failures:
            raise self.failures[command]
        runtime = ios_runtime("18.5", "22F77", "iPhone-16")
        if command == "runtime":
            output = json.dumps({"iphoneos18.5": {"chosenRuntimeBuild": "22F77"}})
        elif command == "list" and "runtimes" in args:
            output = json.dumps({"runtimes": [runtime]})
        elif command == "list":
            output = json.dumps({"devices": {runtime["identifier"]: [
                {"udid": self.user_device, "state": "Booted", "name": "iPhone 16", "isAvailable": True}
            ]}})
        elif command == "create":
            self.assertEqual(args[1:], ["com.apple.CoreSimulator.SimDeviceType.iPhone-16", runtime["identifier"]])
            output = self.owned + "\n"
        else:
            self.assertEqual(args[0], self.owned, f"{command} touched another simulator")
            if command == "launch":
                output = f"{self.identity}: 123\n"
            elif command == "spawn" and args[1] == "launchctl":
                output = f"123\t0\tUIKitApplication:{self.identity}\n"
            else:
                output = ""
        return subprocess.CompletedProcess(arguments, 0, stdout=output)

    def smoke(self, sdk="iphonesimulator18.5"):
        MOBILE.ios_smoke(self.root / "Lychee.app", self.identity, sdk, self.env)

    def test_different_build_sdk_fails_before_touching_any_device(self):
        with self.assertRaisesRegex(RuntimeError, "Bundle SDK"):
            self.smoke("iphonesimulator26.2")
        self.assertFalse(self.commands)

    def test_install_timeout_survives_unavailable_logs_and_failed_disposal(self):
        timeout = subprocess.TimeoutExpired(["simctl", "install", self.owned], 90)
        self.failures = {"install": timeout, "spawn": OSError("log unavailable"),
                         "shutdown": OSError("shutdown failed"), "delete": OSError("delete failed")}
        with self.assertRaises(subprocess.TimeoutExpired) as caught:
            self.smoke()
        self.assertIs(caught.exception, timeout)
        notes = "\n".join(timeout.__notes__)
        for cause in ("log unavailable", "shutdown failed", "delete failed"):
            self.assertIn(cause, notes)
        self.assertIn(("delete", [self.owned]), self.commands)
        self.assertFalse(any(cmd == "launch" for cmd, _ in self.commands))
        log = next(self.root.rglob("simctl.log")).read_text()
        for evidence in ("22F77", "iPhone-16", self.owned, "simctl install"):
            self.assertIn(evidence, log)

    def test_unready_registry_prevents_install_and_releases_only_created_device(self):
        failure = subprocess.CalledProcessError(1, ["simctl", "listapps"])
        self.failures["listapps"] = failure
        with self.assertRaises(subprocess.CalledProcessError) as caught:
            self.smoke()
        self.assertIs(caught.exception, failure)
        self.assertFalse(any(cmd == "install" for cmd, _ in self.commands))
        self.assertIn(("shutdown", [self.owned]), self.commands)
        self.assertIn(("delete", [self.owned]), self.commands)

    def test_failed_creation_leaves_existing_simulators_alone(self):
        self.failures["create"] = OSError("could not create simulator")
        with self.assertRaisesRegex(OSError, "could not create"):
            self.smoke()
        self.assertFalse(any(cmd in ("bootstatus", "shutdown", "delete") for cmd, _ in self.commands))

    def test_delete_failure_after_successful_smoke_is_reported(self):
        self.failures["delete"] = subprocess.TimeoutExpired(["simctl", "delete", self.owned], 60)
        with self.assertRaises(subprocess.TimeoutExpired) as caught:
            self.smoke()
        self.assertIs(caught.exception, self.failures["delete"])
        self.assertTrue(any(cmd == "io" for cmd, _ in self.commands))


if __name__ == "__main__":
    unittest.main()
