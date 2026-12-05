"""Produce the official self-contained Lychee Debian and RPM packages.

Run from the repository root after building the release profile. mcpp 2026.11.27.1
and the selected HuxerUI distribution plugins supply nfpm and the runtime tree.
The build.mcpp packaging hook prepares that public staged tree before the
unmodified official package writer enumerates it; no finished package is patched.
"""

import argparse
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tomllib

from package_desktop import linux_runtime, refresh_metadata, require_file, verify_tree


SEMVER = re.compile(
    r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
    r"(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
    r"(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?\Z"
)


def parse_version(version):
    match = SEMVER.fullmatch(version)
    if not match or any(part.isdigit() and len(part) > 1 and part[0] == "0"
                        for part in (match[4] or "").split(".")):
        raise RuntimeError(f"Invalid manifest SemVer: {version!r}")
    return ".".join(match.group(1, 2, 3)), match[4] or "", match[5] or ""


def package_versions(version):
    """Return Debian Version, RPM Version, RPM Release (nfpm revision 1).

    Tilde makes prereleases sort below the corresponding final version. RPM
    forbids hyphens in Version, so it uses underscores there. Build metadata
    is retained; native managers may order it although SemVer ignores it.
    """
    base, prerelease, metadata = parse_version(version)
    debian = base + ("~" + prerelease if prerelease else "") + ("+" + metadata if metadata else "")
    rpm = base + ("~" + prerelease.replace("-", "_") if prerelease else "")
    rpm += "+" + metadata.replace("-", "_") if metadata else ""
    return debian + "-1", rpm, "1"


def prepare_stage(root, stage):
    """Called only by the native packaging pass, before plugin enumeration."""
    if not stage.is_dir():
        raise RuntimeError(f"mcpp did not provide a staged runtime directory: {stage}")
    verify_tree(stage)
    metadata = json.loads(require_file(stage / "mcpp-package.json").read_text(encoding="utf-8"))
    if metadata.get("mode") != "self-contained":
        raise RuntimeError("Native Linux packages require mcpp --mode self-contained")
    for relative in ("lib/ld-linux-x86-64.so.2", "lib/libc.so.6", "lib/libm.so.6"):
        require_file(stage / relative)
    if not (stage / "lib/gconv").is_dir():
        raise RuntimeError("Self-contained Linux payload is missing its glibc conversion modules")
    # Share the portable helper's bundled glibc loader/resource fixes; a
    # vendored or system-mode tree is deliberately rejected by this routine.
    launcher_path = require_file(stage / "Lychee")
    if 'export HUXERUI_RESOURCES_DIR="$here/bin/Lychee.resources"' not in launcher_path.read_text(encoding="utf-8"):
        linux_runtime(stage)
    for relative in ("LICENSE", "NOTICE", "licenses/HuxerUI.txt"):
        source = require_file(root / relative)
        destination = stage / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(source.read_bytes())
    require_file(stage / "bin/Lychee.resources/huxerui/resources.bin")
    # The official writer puts this launcher under /opt/lychee, never moves
    # bin/ away from its resources, and /usr/bin/lychee execs that launcher.
    launcher = require_file(stage / "Lychee").read_text(encoding="utf-8")
    if ('HUXERUI_RESOURCES_DIR="$here/bin/Lychee.resources"' not in launcher
            or '"$here/lib/ld-linux-x86-64.so.2"' not in launcher
            or '"$here/bin/Lychee"' not in launcher):
        raise RuntimeError("Native launcher does not resolve its bundled loader, program and resources")
    # No dependency may retain a build-host RPATH after mcpp stages it.
    for path in stage.rglob("*"):
        if not path.is_file() or path.is_symlink():
            continue
        with path.open("rb") as stream:
            if stream.read(4) != b"\x7fELF":
                continue
        dynamic = subprocess.check_output(["readelf", "--dynamic", str(path)], text=True)
        for value in re.findall(r"\((?:RPATH|RUNPATH)\).*?\[([^]]*)\]", dynamic):
            if any(entry and not entry.startswith("$ORIGIN") for entry in value.split(":")):
                raise RuntimeError(f"Non-relocatable runtime search path in {path}: {value}")
    refresh_metadata(stage)
    verify_tree(stage)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default="release", help="Existing mcpp build profile (default: release)")
    parser.add_argument("--prepare-stage", action="store_true",
                        help="Build-hook mode: prepare MCPP_PACK_STAGE_DIR before the official writer runs")
    args = parser.parse_args()
    if platform.system() != "Linux" or platform.machine() not in {"x86_64", "amd64"}:
        raise RuntimeError("Linux native packages require a Linux x86_64 build host")
    root = Path(os.environ["MCPP_MANIFEST_DIR"]) if args.prepare_stage else Path.cwd()
    manifest = tomllib.loads((root / "mcpp.toml").read_text(encoding="utf-8"))
    package = manifest["package"]
    version = package["version"]
    versions = package_versions(version)
    if args.prepare_stage:
        stage = os.environ.get("MCPP_PACK_STAGE_DIR")
        if not stage:
            raise RuntimeError("--prepare-stage is only valid inside the mcpp packaging pass")
        prepare_stage(root, Path(stage))
        return
    authors = package.get("authors", [])
    if not authors or not re.fullmatch(r"[^<>\r\n]+ <[^<>\s]+@[^<>\s]+>", authors[0]):
        raise RuntimeError("[package] authors must start with the authoritative maintainer name and email")
    require_file(root / "platform/linux/package/lychee.svg")
    dist = root / "dist"
    dist.mkdir(exist_ok=True)
    # Import here so repository validation can reuse the version functions
    # without needing any desktop build machinery or starting a package build.
    from build_repositories import validate_deb, validate_rpm

    for kind, architecture, normalized, validate in (
        ("deb", "amd64", versions[0].removesuffix("-1"), validate_deb),
        ("rpm", "x86_64", versions[1], validate_rpm),
    ):
        output = dist / f"Lychee-{version}-linux-{architecture}.{kind}"
        environment = os.environ.copy()
        environment["LYCHEE_NATIVE_PACKAGE_VERSION"] = normalized
        result = subprocess.run(
            ["mcpp", "pack", "Lychee", "--profile", args.profile, "--mode", "self-contained",
             "--pkg-format", kind, "--message-format", "json"],
            env=environment, check=True, stdout=subprocess.PIPE, text=True,
        )
        artifacts = json.loads(result.stdout)["data"]["artifacts"]
        if len(artifacts) != 1 or artifacts[0]["format"] != kind:
            raise RuntimeError(f"mcpp did not report one native {kind} package: {artifacts}")
        packed = require_file(Path(artifacts[0]["path"]))
        shutil.copy2(packed, output)
        validate(require_file(output), version)
        print(output)


if __name__ == "__main__":
    main()
