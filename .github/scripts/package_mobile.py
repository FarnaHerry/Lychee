"""Build official HuxerUI mobile shells and validate their actual packages.

Android CI uses debug signing. --release requires all four ANDROID_* signing
secrets and never falls back to a development key. iOS --release produces a
real device archive wrapped as an UNSIGNED IPA: it cannot install on a stock
iPhone/iPad without suitable Apple signing and provisioning. No store upload.
"""

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import tomllib
import zipfile


ROOT = Path(__file__).resolve().parents[2]
LEGAL = ("LICENSE", "NOTICE", "licenses/HuxerUI.txt")
SIGNING = (
    "ANDROID_KEYSTORE_BASE64", "ANDROID_KEYSTORE_PASSWORD",
    "ANDROID_KEY_ALIAS", "ANDROID_KEY_PASSWORD",
)


def run(arguments, **kwargs):
    return subprocess.run([str(arg) for arg in arguments], check=True, cwd=ROOT, **kwargs)


def capture(arguments, **kwargs):
    return run(arguments, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kwargs).stdout


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def manifest():
    with (ROOT / "mcpp.toml").open("rb") as stream:
        data = tomllib.load(stream)
    version = data["package"]["version"]
    match = re.fullmatch(
        r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
        r"(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?", version,
    )
    require(match is not None, "Invalid manifest SemVer")
    parts = tuple(int(part) for part in match.groups())
    code = parts[0] * 1_000_000 + parts[1] * 1000 + parts[2]
    require(parts[1] <= 999 and parts[2] <= 999 and 0 < code <= 2_100_000_000,
            "Manifest version cannot be represented as an Android versionCode")
    identity = data["package"]["metadata"]["huxerui"]["id"]
    return version, ".".join(match.groups()), code, identity


def check_tools():
    require(capture(["mcpp", "--version"], text=True).strip() == "mcpp 2026.11.27.1",
            "Mobile builds require mcpp 2026.11.27.1")
    require(capture(["huxerui", "--version"], text=True).strip() == "huxerui 0.5.5",
            "Mobile shells require the selected HuxerUI 0.5.5 CLI")


def check_legal(read_file, prefix):
    for name in LEGAL:
        require(read_file(prefix + name) == (ROOT / name).read_bytes(),
                f"Missing or changed mobile legal asset: {name}")


def android_tools():
    sdk = Path(os.environ["ANDROID_HOME"])
    # Match the selected 0.5.5 CLI's SDK build-tools requirement.
    tools = sdk / "build-tools" / "35.0.0"
    for name in ("aapt2", "apksigner", "zipalign"):
        require((tools / name).is_file(), f"Android SDK Build Tools 35.0.0 missing {name}")
    return sdk, tools


def signing_certificate(environment):
    # Tool diagnostics are intentionally not echoed: aliases/passwords are secrets.
    try:
        certificate = capture([
            "keytool", "-exportcert", "-keystore", environment["ANDROID_KEYSTORE_PATH"],
            "-alias", environment["ANDROID_KEY_ALIAS"],
            "-storepass:env", "ANDROID_KEYSTORE_PASSWORD",
        ], env=environment)
    except subprocess.CalledProcessError:
        raise RuntimeError("Cannot read the Android release certificate from the supplied keystore") from None
    return hashlib.sha256(certificate).hexdigest()


def verify_apk(apk, abi, version, code, identity, tools, certificate=None):
    with zipfile.ZipFile(apk) as archive:
        names = set(archive.namelist())
        for name in ("AndroidManifest.xml", "classes.dex", "assets/huxerui/resources.bin"):
            require(name in names and archive.getinfo(name).file_size > 0,
                    f"APK is missing {name}")
        libraries = [name for name in names if name.startswith("lib/") and name.endswith(".so")]
        require({name.split("/")[1] for name in libraries} == {abi}, "APK has incorrect native ABIs")
        require(f"lib/{abi}/libLychee.so" in names, "APK has no Lychee native application")
        for name in libraries:
            with archive.open(name) as stream:
                header = stream.read(20)
            require(header[:6] == b"\x7fELF\x02\x01", f"APK library is not little-endian ELF64: {name}")
            require(struct.unpack_from("<H", header, 18)[0] == (183 if abi == "arm64-v8a" else 62),
                    f"APK library has the wrong machine architecture: {name}")
        check_legal(archive.read, "assets/Legal/")
    badging = capture([tools / "aapt2", "dump", "badging", apk], text=True)
    require(f"package: name='{identity}' versionCode='{code}' versionName='{version}'" in badging,
            "APK package ID or manifest version is incorrect")
    require(f"launchable-activity: name='{identity}.MainActivity'" in badging,
            "APK has no expected launchable activity")
    require("minSdkVersion:'23'" in badging and "targetSdkVersion:'36'" in badging,
            f"APK SDK levels differ from the selected HuxerUI shell:\n{badging}")
    run([tools / "zipalign", "-c", "-P", "16", "4", apk])
    signature = capture([tools / "apksigner", "verify", "--verbose", "--print-certs", apk], text=True)
    if certificate is not None:
        digests = re.findall(r"^Signer #[0-9]+ certificate SHA-256 digest: ([0-9a-fA-F]+)$",
                             signature, re.MULTILINE)
        require([digest.lower() for digest in digests] == [certificate],
                "APK signature does not match the stable release keystore")
        require("androiddebugkey" not in signature.lower() and "CN=Android Debug" not in signature,
                "Refusing a release signed with an Android development certificate")
        require("application-debuggable" not in badging, "Release APK is debuggable")
    print(f"Verified Android {abi} package identity, resources, legal assets and signature")


def android(args, version, code, identity):
    require(not args.release or args.abi == "arm64-v8a", "Only arm64 is a public Android release")
    sdk, tools = android_tools()
    config = "release" if args.release else "debug"
    # Never pass protected release credentials to a debug build or its Gradle daemon.
    environment = {key: value for key, value in os.environ.items()
                   if key not in SIGNING and key != "ANDROID_KEYSTORE_PATH"}
    # The official wrapper otherwise retains signing credentials in a long-lived daemon.
    environment["GRADLE_OPTS"] = (environment.get("GRADLE_OPTS", "") + " -Dorg.gradle.daemon=false").strip()
    with tempfile.TemporaryDirectory(prefix="lychee-android-signing-") as temporary:
        certificate = None
        if args.release:
            missing = [name for name in SIGNING if not os.environ.get(name)]
            require(not missing, "Android release requires signing secrets: " + ", ".join(missing))
            try:
                key = base64.b64decode("".join(os.environ[SIGNING[0]].split()), validate=True)
            except ValueError:
                raise RuntimeError("ANDROID_KEYSTORE_BASE64 is not valid base64") from None
            require(bool(key), "Android release keystore is empty")
            keystore = Path(temporary) / "release.keystore"
            keystore.write_bytes(key)
            keystore.chmod(0o600)
            environment.update({name: os.environ[name] for name in SIGNING[1:]})
            environment["ANDROID_KEYSTORE_PATH"] = str(keystore)
            certificate = signing_certificate(environment)
        # Use 0.5.5's Gradle shell. dist-apk's private-keystore option names an
        # xpkg, not a secret file; the shell supports our stable CI keystore.
        run(["huxerui", "build", "android", "--build-system", "mcpp",
             "--config", config, "--abi", args.abi], env=environment)
        output_dir = ROOT / "platform/android/app/build/outputs/apk" / config
        metadata = json.loads((output_dir / "output-metadata.json").read_text(encoding="utf-8"))
        require(metadata["applicationId"] == identity and len(metadata["elements"]) == 1,
                "Gradle did not produce exactly one expected application APK")
        apk = output_dir / metadata["elements"][0]["outputFile"]
        require(apk.resolve().is_relative_to(output_dir.resolve()), "APK metadata escapes its output directory")
        verify_apk(apk, args.abi, version, code, identity, tools, certificate)
        slug = "arm64" if args.abi == "arm64-v8a" else "x86_64"
        destination = ROOT / "dist" if args.release else ROOT / ".huxerui/mobile-ci"
        destination.mkdir(parents=True, exist_ok=True)
        output = destination / f"Lychee-{version}-android-{slug}{'' if args.release else '-debug'}.apk"
        shutil.copy2(apk, output)
    if args.smoke:
        require(args.abi == "x86_64" and not args.release, "Emulator smoke requires the x86_64 debug APK")
        android_smoke(sdk, output, identity)
    print(output.relative_to(ROOT))


def android_run(emulator, arguments, *, timeout=30, check=True, **kwargs):
    """Bound adb commands while also watching the emulator they depend on."""
    arguments = [str(arg) for arg in arguments]
    process = subprocess.Popen(arguments, cwd=ROOT, **kwargs)
    deadline = time.monotonic() + timeout
    try:
        while True:
            status = emulator.poll()
            require(status is None,
                    f"Android emulator exited with status {status}; see .huxerui/mobile-smoke/android/emulator.log")
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(arguments, timeout)
            try:
                stdout, stderr = process.communicate(timeout=min(1, remaining))
            except subprocess.TimeoutExpired:
                continue
            result = subprocess.CompletedProcess(arguments, process.returncode, stdout, stderr)
            if check:
                result.check_returncode()
            return result
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=15)


def android_smoke(sdk, apk, identity):
    diagnostics = ROOT / ".huxerui/mobile-smoke/android"
    diagnostics.mkdir(parents=True, exist_ok=True)
    adb = [sdk / "platform-tools/adb", "-s", "emulator-5554"]
    with (diagnostics / "emulator.log").open("wb") as log:
        emulator = subprocess.Popen([
            str(sdk / "emulator/emulator"), "-avd", "lychee-ci", "-port", "5554",
            "-no-window", "-no-audio", "-no-snapshot", "-no-boot-anim",
            "-gpu", "swiftshader_indirect", "-accel", "on",
        ], stdout=log, stderr=subprocess.STDOUT)
        def device(*arguments, **kwargs):
            return android_run(emulator, [*adb, *arguments], **kwargs)

        def device_output(*arguments):
            return device(*arguments, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True).stdout

        try:
            device("wait-for-device", timeout=180)
            deadline = time.monotonic() + 180
            while time.monotonic() < deadline:
                booted = device("shell", "getprop", "sys.boot_completed", check=False,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=15)
                if booted.returncode == 0 and booted.stdout.strip() == "1":
                    break
                time.sleep(2)
            else:
                raise RuntimeError("Android emulator did not finish booting")
            device("shell", "input", "keyevent", "82")
            device("install", "-r", apk, timeout=90)
            device("logcat", "-c")
            launch = device_output("shell", "am", "start", "-W", "-n", f"{identity}/.MainActivity")
            require("Status: ok" in launch and "Error:" not in launch, "Android app launch failed")
            pid = device_output("shell", "pidof", identity).strip()
            require(pid.isdigit(), "Android application did not start a process")
            try:
                status = emulator.wait(timeout=10)
            except subprocess.TimeoutExpired:
                pass
            else:
                raise RuntimeError(f"Android emulator exited with status {status} during smoke")
            require(device_output("shell", "pidof", identity).strip() == pid,
                    "Android application exited or restarted during smoke")
            activity = device_output("shell", "dumpsys", "activity", "activities")
            require(any(identity in line and ("mResumedActivity" in line or "topResumedActivity" in line)
                        for line in activity.splitlines()), "Lychee is not the resumed Android activity")
            with (diagnostics / "launch.png").open("wb") as image:
                device("exec-out", "screencap", "-p", stdout=image)
            print("Installed and launched Lychee on the x86_64 Android emulator")
        finally:
            failure = sys.exception()
            try:
                if emulator.poll() is None:
                    logs = subprocess.run([str(arg) for arg in [*adb, "logcat", "-d"]],
                                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=15)
                    (diagnostics / "logcat.txt").write_bytes(logs.stdout)
                    if logs.returncode:
                        print(f"Android logcat diagnostics exited with status {logs.returncode}", file=sys.stderr)
                else:
                    (diagnostics / "logcat.txt").write_text("Emulator exited; logcat is unavailable.\n", encoding="utf-8")
            except (OSError, subprocess.TimeoutExpired) as error:
                print(f"Could not collect Android logcat diagnostics: {error}", file=sys.stderr)
                if failure is not None:
                    failure.add_note(f"Android logcat diagnostics failed: {error}")
            finally:
                try:
                    if emulator.poll() is None:
                        emulator.terminate()
                        try:
                            emulator.wait(timeout=15)
                        except subprocess.TimeoutExpired:
                            emulator.kill()
                            emulator.wait(timeout=15)
                except (OSError, subprocess.TimeoutExpired) as error:
                    if failure is None:
                        raise
                    failure.add_note(f"Android emulator cleanup failed: {error}")
                    print(f"Could not stop Android emulator: {error}", file=sys.stderr)


def verify_macho(path, platform):
    with path.open("rb") as stream:
        header = stream.read(32)
        require(len(header) == 32 and struct.unpack_from("<I", header)[0] == 0xFEEDFACF,
                f"Expected a thin little-endian Mach-O64 executable: {path}")
        require(struct.unpack_from("<I", header, 4)[0] == 0x100000C,
                "iOS application is not arm64")
        require(struct.unpack_from("<I", header, 12)[0] == 2, "iOS application is not executable")
        found = False
        for _ in range(struct.unpack_from("<I", header, 16)[0]):
            offset = stream.tell()
            command, size = struct.unpack("<II", stream.read(8))
            require(size >= 8, "Malformed Mach-O load command")
            if command == 0x32:  # LC_BUILD_VERSION: device and simulator must not be confused.
                require(struct.unpack("<I", stream.read(4))[0] == platform,
                        "iOS executable targets the wrong Apple platform")
                found = True
            stream.seek(offset + size)
        require(found, "iOS executable is missing LC_BUILD_VERSION")


def verify_ios_bundle(app, core_version, code, identity, simulator):
    with (app / "Info.plist").open("rb") as stream:
        info = plistlib.load(stream)
    require(info["CFBundleIdentifier"] == identity, "iOS bundle ID is incorrect")
    require(info["CFBundleShortVersionString"] == core_version and info["CFBundleVersion"] == str(code),
            "iOS bundle version differs from the manifest")
    require(info["CFBundleSupportedPlatforms"] == ["iPhoneSimulator" if simulator else "iPhoneOS"],
            "iOS bundle targets the wrong platform")
    require(info["MinimumOSVersion"] == "15.0", "iOS deployment minimum is incorrect")
    require(set(info["UIDeviceFamily"]) == {1, 2}, "iOS bundle must support iPhone and iPad")
    executable = app / info["CFBundleExecutable"]
    require(executable.resolve().is_relative_to(app.resolve()), "iOS executable escapes the bundle")
    verify_macho(executable, 7 if simulator else 2)
    for name in ("HuxerUI/huxerui/resources.bin", "Assets.car"):
        require((app / name).is_file() and (app / name).stat().st_size > 0, f"iOS bundle is missing {name}")
    require(any(app.rglob("LaunchScreen.storyboardc")), "iOS bundle has no compiled launch screen")
    check_legal(lambda name: (app / name).read_bytes(), "Legal/")
    for path in app.rglob("*"):
        require(not path.is_symlink() or path.resolve().is_relative_to(app.resolve()),
                "iOS bundle contains an escaping symlink")
    if not simulator:
        require(not (app / "embedded.mobileprovision").exists() and not (app / "_CodeSignature").exists(),
                "Unsigned iOS release unexpectedly contains provisioning or a bundle signature")
    return info


def ios_simulator_profile(sdk_version, matches, runtimes):
    # CoreSimulator lists runtimes from every installed Xcode. Its SDK match
    # records use the device SDK name, even for a simulator build.
    sdk_match = matches.get(f"iphoneos{sdk_version}", {})
    preferred_build = sdk_match.get("chosenRuntimeBuild")
    sdk_release = tuple(map(int, sdk_version.split(".")[:2]))
    candidates = []
    for runtime in runtimes:
        if not runtime["isAvailable"] or not runtime["identifier"].startswith("com.apple.CoreSimulator.SimRuntime.iOS-"):
            continue
        preferred = runtime["buildversion"] == preferred_build
        version = tuple(map(int, runtime["version"].split(".")))
        # A patched runtime can supersede the SDK's preferred disk image.
        if not preferred and version[:2] != sdk_release:
            continue
        for device in runtime["supportedDeviceTypes"]:
            if device["identifier"].startswith("com.apple.CoreSimulator.SimDeviceType.iPhone-"):
                candidates.append(((preferred, version), runtime, device))
                break
    require(candidates, f"No available iPhone runtime for iOS Simulator SDK {sdk_version} "
                        f"(Xcode runtime build: {preferred_build})")
    _, runtime, device = max(candidates, key=lambda candidate: candidate[0])
    return runtime, device


def ios_smoke(app, identity, sdk_name, env):
    diagnostics = ROOT / ".huxerui/mobile-smoke/ios"
    diagnostics.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="run-", dir=diagnostics))
    with (directory / "simctl.log").open("w", encoding="utf-8") as log:
        print(f"DEVELOPER_DIR={env['DEVELOPER_DIR']}", file=log, flush=True)

        def simctl(*args, timeout=90, stdout=log):
            print("$ xcrun simctl", *args, file=log, flush=True)
            return run(["xcrun", "simctl", *args], stdout=stdout, stderr=log,
                       text=True, timeout=timeout, env=env).stdout

        sdk = run(["xcrun", "--sdk", "iphonesimulator", "--show-sdk-version"],
                  stdout=subprocess.PIPE, stderr=log, text=True, timeout=30, env=env).stdout.strip()
        require(sdk_name == f"iphonesimulator{sdk}", f"Bundle SDK {sdk_name} differs from selected Xcode SDK {sdk}")
        matches = json.loads(simctl("runtime", "match", "list", "-j", stdout=subprocess.PIPE))
        runtimes = json.loads(simctl("list", "runtimes", "-j", stdout=subprocess.PIPE))["runtimes"]
        runtime, device = ios_simulator_profile(sdk, matches, runtimes)
        selection = f"{sdk_name}: {runtime['identifier']} ({runtime['buildversion']}), {device['identifier']}"
        print(selection, flush=True)
        print(selection, file=log, flush=True)
        udid = simctl("create", f"Lychee-{directory.name}", device["identifier"], runtime["identifier"],
                      stdout=subprocess.PIPE).strip()
        failure = None
        try:
            simctl("bootstatus", udid, "-b", timeout=180)
            # Exercise the app registry before submitting Lychee to the installer.
            simctl("listapps", udid, stdout=subprocess.DEVNULL)
            simctl("install", udid, app, timeout=90)
            launch = simctl("launch", udid, identity, stdout=subprocess.PIPE)
            (directory / "launch.txt").write_text(launch, encoding="utf-8")
            match = re.search(re.escape(identity) + r": ([0-9]+)", launch)
            require(match is not None, "simctl did not report a launched Lychee process")
            time.sleep(10)
            processes = simctl("spawn", udid, "launchctl", "list", stdout=subprocess.PIPE)
            require(any(re.match(r"\s*" + match.group(1) + r"\s", line) and identity in line
                        for line in processes.splitlines()), "Lychee did not survive the iOS simulator launch")
            simctl("io", udid, "screenshot", directory / "launch.png")
        except BaseException as error:
            failure = error
            try:
                print(f"Smoke failed: {error}", file=log, flush=True)
                simctl("spawn", udid, "log", "show", "--last", "5m", "--style", "compact", "--info",
                       "--predicate", 'process IN {"installd","installcoordinationd","lsd","SpringBoard","Lychee"}',
                       timeout=30)
            except (OSError, subprocess.SubprocessError) as diagnostic_error:
                error.add_note(f"Could not collect simulator logs: {diagnostic_error}")
                # Guest logging also needs a responsive simulator. The host service
                # can still report why this device never reached that point.
                try:
                    run(["/usr/bin/log", "show", "--last", "5m", "--style", "compact", "--info",
                         "--predicate", f'process == "CoreSimulatorService" AND eventMessage CONTAINS[c] "{udid}"'],
                        stdout=log, stderr=log, timeout=30)
                except (OSError, subprocess.SubprocessError) as host_error:
                    error.add_note(f"Could not collect host simulator logs: {host_error}")
            raise
        finally:
            # Always attempt deletion, even if the device failed to finish booting.
            for command in ("shutdown", "delete"):
                try:
                    run(["xcrun", "simctl", command, udid], stdout=log, stderr=log, timeout=60, env=env)
                except (OSError, subprocess.SubprocessError) as cleanup_error:
                    if failure is not None:
                        failure.add_note(f"Could not {command} simulator {udid}: {cleanup_error}")
                    elif command == "delete":
                        raise
                    else:
                        print(f"Could not shut down simulator {udid}: {cleanup_error}", file=sys.stderr)
    print("Installed and launched Lychee on the arm64 iOS simulator")


def ios(args, version, core_version, code, identity):
    require(os.uname().machine == "arm64", "The official mcpp iOS integration requires an Apple Silicon Mac")
    # Pin the effective developer directory for this build and all its simctl commands.
    developer_dir = os.environ.get("DEVELOPER_DIR") or capture(["xcode-select", "-p"], text=True, timeout=30).strip()
    env = dict(os.environ, DEVELOPER_DIR=developer_dir)
    # The CLI creates the framework record, Swift library integration and core
    # using the selected dependency. Version settings are the only extra input.
    settings = ROOT / ".huxerui/generated/ios/version.xcconfig"
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(f"MARKETING_VERSION = {core_version}\nCURRENT_PROJECT_VERSION = {code}\n", encoding="utf-8")
    run(["huxerui", "build", "ios", "--build-system", "mcpp", "--config", "release", "--abi", "arm64"], env=env)
    plans = list((ROOT / ".huxerui/build").glob("*/ios-simulator-arm64/release/huxerui-integration/app.json"))
    require(len(plans) == 1, "Expected exactly one official simulator integration plan")
    plan = json.loads(plans[0].read_text(encoding="utf-8"))
    require(plan["bundleIdentifier"] == identity, "Simulator integration has an incorrect bundle ID")
    app = Path(plan["bundle"])
    info = verify_ios_bundle(app, core_version, code, identity, simulator=True)
    ios_smoke(app, identity, info["DTSDKName"], env)
    if not args.release:
        return
    # HuxerUI 0.5.5's CLI selects physical-device builds only through a connected
    # device; a hosted runner has none. Archive its SAME Xcode shell for the
    # generic device destination. Its build phase still drives huxerui.rules.
    archive = ROOT / "platform/ios/archives/Lychee.xcarchive"
    require(not archive.exists(), "Refusing to overwrite an existing iOS archive")
    archive.parent.mkdir(parents=True, exist_ok=True)
    run([
        "xcodebuild", "-project", "platform/ios/lychee.xcodeproj", "-scheme", "lychee",
        "-configuration", "Release", "-destination", "generic/platform=iOS",
        "-archivePath", archive, "-derivedDataPath", ROOT / ".huxerui/mobile-device/DerivedData",
        "ARCHS=arm64", "ONLY_ACTIVE_ARCH=NO", "HUXERUI_BUILD_SYSTEM=mcpp", "HUXERUI_MCPP_PROFILE=release",
        "CODE_SIGNING_ALLOWED=NO", "CODE_SIGNING_REQUIRED=NO", "CODE_SIGN_IDENTITY=",
        "archive",
    ], env=env)
    with (archive / "Info.plist").open("rb") as stream:
        archived = plistlib.load(stream)
    require(archived["ApplicationProperties"]["ApplicationPath"] == "Applications/Lychee.app",
            "Xcode did not produce the expected device application archive")
    app = archive / "Products/Applications/Lychee.app"
    verify_ios_bundle(app, core_version, code, identity, simulator=False)
    destination = ROOT / "dist" / f"Lychee-{version}-ios-arm64-unsigned.ipa"
    destination.parent.mkdir(parents=True, exist_ok=True)
    require(not destination.exists(), "Refusing to overwrite an existing unsigned IPA")
    with tempfile.TemporaryDirectory(prefix="lychee-ios-") as temporary:
        payload = Path(temporary) / "Payload"
        payload.mkdir()
        run(["ditto", app, payload / "Lychee.app"])
        run(["ditto", "-c", "-k", "--norsrc", "--keepParent", payload, destination])
    with zipfile.ZipFile(destination) as package:
        names = set(package.namelist())
        require(all(name.startswith("Payload/") for name in names), "IPA has files outside Payload/")
        prefix = "Payload/Lychee.app/"
        require(package.read(prefix + "Info.plist") == (app / "Info.plist").read_bytes(),
                "IPA does not contain the verified device bundle")
        for path in app.rglob("*"):
            if path.is_file():
                require(prefix + path.relative_to(app).as_posix() in names, "IPA omitted a device bundle file")
        check_legal(package.read, prefix + "Legal/")
    print(f"{destination.relative_to(ROOT)} — UNSIGNED; not installable without Apple signing/provisioning")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("platform", choices=("android", "ios"))
    parser.add_argument("--release", action="store_true", help="Sign Android with stable secrets; archive iOS UNSIGNED")
    parser.add_argument("--abi", choices=("arm64-v8a", "x86_64"), default="arm64-v8a", help="Android ABI only")
    parser.add_argument("--smoke", action="store_true", help="Install/launch Android x86_64 on the lychee-ci AVD; iOS always smokes")
    args = parser.parse_args()
    version, core_version, code, identity = manifest()
    # Fail closed before SDK discovery or expensive builds when release keys are absent.
    if args.platform == "android" and args.release:
        missing = [name for name in SIGNING if not os.environ.get(name)]
        require(not missing, "Android release requires signing secrets: " + ", ".join(missing))
    check_tools()
    if args.platform == "android":
        android(args, version, code, identity)
    else:
        ios(args, version, core_version, code, identity)


if __name__ == "__main__":
    main()
