"""Distribution boundary regressions; run with Python's unittest, not mcpp."""

import hashlib
import importlib.util
import json
from pathlib import Path
import os
import plistlib
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / ".github/scripts/build_pages.py"
SPEC = importlib.util.spec_from_file_location("build_pages", SCRIPT)
PAGES = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PAGES)
sys.path.insert(0, str(SCRIPT.parent))
import build_repositories as REPOSITORIES
import package_linux as LINUX
import package_mobile as MOBILE
import package_desktop as DESKTOP


def release(tag, *, draft=False, prerelease=False, assets=()):
    return {"tag_name": tag, "draft": draft, "prerelease": prerelease,
            "assets": [{"name": name} for name in assets]}


class DistributionBoundaries(unittest.TestCase):
    def test_stable_repository_excludes_drafts_and_prereleases_and_sorts_versions(self):
        entries = [release("v1.9.0"), release("v1.10.0"), release("v2.0.0", draft=True),
                   release("v3.0.0", prerelease=True), release("v4.0.0-rc.1"), release("v01.0.0")]
        self.assertEqual([item["tag_name"] for item in PAGES.stable_releases(entries)], ["v1.10.0", "v1.9.0"])

    def test_duplicate_stable_versions_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Duplicate stable release"):
            PAGES.stable_releases([release("v1.0.0"), release("v1.0.0")])

    def test_checksums_reject_traversal_duplicates_empty_and_malformed_entries(self):
        digest = "a" * 64
        for text in ("", f"{digest}  ../package.deb\n", f"{digest}  /package.deb\n",
                     f"{digest}  package.deb\n{digest}  package.deb\n", "broken checksum\n"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                PAGES.parse_checksums(text)
        self.assertEqual(PAGES.parse_checksums(f"{digest}  Lychee-1.0.0-linux-amd64.deb\n"),
                         {"Lychee-1.0.0-linux-amd64.deb": digest})

    def test_tampered_empty_and_symlinked_packages_cannot_be_published(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            package = root / "package.deb"
            original = b"original released package"
            package.write_bytes(original)
            digest = hashlib.sha256(original).hexdigest()
            package.write_bytes(b"modified release asset")
            with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                PAGES.verify_package(package, digest)
            package.write_bytes(b"")
            with self.assertRaisesRegex(ValueError, "Missing, empty or symlinked"):
                PAGES.verify_package(package, digest)
            package.write_bytes(original)
            link = root / "link.deb"
            link.symlink_to(package)
            with self.assertRaisesRegex(ValueError, "symlinked"):
                PAGES.verify_package(link, digest)

    def test_incomplete_native_release_is_rejected_before_download(self):
        with tempfile.TemporaryDirectory() as temporary:
            entries = [release("v1.0.0", assets=["Lychee-1.0.0-linux-amd64.deb", "SHA256SUMS"])]
            with self.assertRaisesRegex(ValueError, "Incomplete deb/rpm release"):
                PAGES.collect_releases("owner/repository", entries, Path(temporary))

    def test_native_release_without_checksums_is_rejected_before_download(self):
        with tempfile.TemporaryDirectory() as temporary:
            entries = [release("v1.0.0", assets=["Lychee-1.0.0-linux-amd64.deb", "Lychee-1.0.0-linux-x86_64.rpm"])]
            with self.assertRaisesRegex(ValueError, "Missing SHA256SUMS"):
                PAGES.collect_releases("owner/repository", entries, Path(temporary))


class NativePackageBoundaries(unittest.TestCase):
    def test_prereleases_sort_before_final_native_versions(self):
        self.assertEqual(LINUX.package_versions("1.2.3-rc.1"), ("1.2.3~rc.1-1", "1.2.3~rc.1", "1"))
        self.assertEqual(LINUX.package_versions("1.2.3"), ("1.2.3-1", "1.2.3", "1"))
        with self.assertRaisesRegex(RuntimeError, "Invalid manifest SemVer"):
            LINUX.package_versions("1.2.3-01")

    def test_unstable_asset_cannot_enter_stable_repository(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "Lychee-1.2.3-rc.1-linux-amd64.deb").write_bytes(b"untrusted asset")
            with self.assertRaisesRegex(RuntimeError, "Prerelease cannot enter"):
                REPOSITORIES.collect_assets(root)

    def test_escaping_dangling_and_external_payload_paths_are_rejected(self):
        for change, message in (
            ({"/opt/lychee/lib/libc.so.6": (0, "../../../../etc/shadow")}, "Escaping package symlink"),
            ({"/opt/lychee/lib/libc.so.6": (0, "missing.so")}, "dangling payload file"),
            ({"/usr/local/bin/lychee": (4, "")}, "Unexpected installed path"),
        ):
            with self.subTest(change=change):
                files = {name: (1, "") for name in REPOSITORIES.REQUIRED_FILES}
                files.update(change)
                with self.assertRaisesRegex(RuntimeError, message):
                    REPOSITORIES.check_payload(files, "test package")

    def test_android_release_missing_keys_fails_before_sdk_discovery(self):
        environment = {name: value for name, value in os.environ.items() if name not in MOBILE.SIGNING}
        environment.pop("ANDROID_HOME", None)
        result = subprocess.run([sys.executable, str(SCRIPT.with_name("package_mobile.py")), "android", "--release"],
                                env=environment, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Android release requires signing secrets", result.stderr)
        self.assertNotIn("KeyError", result.stderr)

    def test_ios_simulator_cannot_be_published_as_device_binary(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "Lychee"
            header = struct.pack("<8I", 0xFEEDFACF, 0x100000C, 0, 2, 1, 24, 0, 0)
            path.write_bytes(header + struct.pack("<6I", 0x32, 24, 7, 0, 0, 0))
            with self.assertRaisesRegex(RuntimeError, "wrong Apple platform"):
                MOBILE.verify_macho(path, platform=2)


class DesktopPackageBoundaries(unittest.TestCase):
    def test_macos_bundle_preserves_contents_from_the_reported_image_path(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            work = root / "work"
            work.mkdir()
            payload = root / "payload"
            payload.mkdir()
            image = root / "build output" / "Lychee.dmg"
            image.parent.mkdir()
            image.write_bytes(b"disk image fixture")
            contents = {
                "Contents/MacOS/Lychee": b"application executable",
                "Contents/Info.plist": plistlib.dumps({
                    "CFBundleExecutable": "Lychee",
                    "CFBundleIdentifier": "io.github.farnaherry.lychee",
                }),
                "Contents/Resources/AppIcon.icns": b"application icon",
                "Contents/Resources/HuxerUI/huxerui/resources.bin": b"compiled application resources",
            }

            def run(command, **kwargs):
                if command[0] == "mcpp":
                    return subprocess.CompletedProcess(command, 0, stdout=json.dumps({
                        "data": {"artifacts": [{"path": str(image)}]},
                    }))
                if command[:2] == ["hdiutil", "attach"]:
                    self.assertEqual(Path(command[-1]), image)
                    mount = Path(command[command.index("-mountpoint") + 1])
                    for relative, data in contents.items():
                        destination = mount / "Lychee.app" / relative
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        destination.write_bytes(data)
                return subprocess.CompletedProcess(command, 0)

            with patch.object(DESKTOP.subprocess, "run", side_effect=run):
                DESKTOP.macos_bundle(work, payload, "release")
            for relative, data in contents.items():
                self.assertEqual((payload / "Lychee.app" / relative).read_bytes(), data)

    def test_macos_package_requires_one_reported_image(self):
        for artifacts in ([], [{"path": "first.dmg"}, {"path": "second.dmg"}]):
            with self.subTest(artifacts=artifacts), tempfile.TemporaryDirectory() as temporary:
                result = subprocess.CompletedProcess([], 0, stdout=json.dumps({
                    "data": {"artifacts": artifacts},
                }))
                with patch.object(DESKTOP.subprocess, "run", return_value=result):
                    with self.assertRaisesRegex(RuntimeError, "Expected one macOS disk image"):
                        DESKTOP.macos_bundle(Path(temporary), Path(temporary) / "payload", "release")


if __name__ == "__main__":
    unittest.main()
