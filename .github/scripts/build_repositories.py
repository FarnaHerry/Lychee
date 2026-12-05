"""Build signed stable APT and RPM repositories from verified Release assets.

The caller must download only nondraft stable Releases and verify SHA256SUMS
before invoking this script. RPM copies are signed before metadata is generated;
the original downloaded assets are never changed. Python 3.12+, dpkg-deb,
dpkg-scanpackages, apt-ftparchive, rpm, rpm2cpio, cpio, rpmsign, createrepo_c
and gpg are required.
"""

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import shlex
import subprocess
import tarfile
import tempfile
from urllib.parse import urlsplit

from package_linux import package_versions, parse_version


ASSET = re.compile(r"Lychee-(.+)-linux-(amd64\.deb|x86_64\.rpm)\Z")
REQUIRED_FILES = (
    "/opt/lychee/Lychee",
    "/opt/lychee/bin/Lychee",
    "/opt/lychee/bin/Lychee.resources/huxerui/resources.bin",
    "/opt/lychee/lib/ld-linux-x86-64.so.2",
    "/opt/lychee/lib/libc.so.6",
    "/opt/lychee/LICENSE",
    "/opt/lychee/NOTICE",
    "/opt/lychee/licenses/HuxerUI.txt",
    "/opt/lychee/mcpp-package.json",
    "/usr/bin/lychee",
    "/usr/share/applications/lychee.desktop",
    "/usr/share/icons/hicolor/scalable/apps/lychee.svg",
)


def run(argv, **kwargs):
    return subprocess.run(argv, check=True, **kwargs)


def text(argv, **kwargs):
    return run(argv, stdout=subprocess.PIPE, text=True, **kwargs).stdout


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


TEXT_FILES = (
    "/opt/lychee/mcpp-package.json", "/opt/lychee/Lychee", "/usr/bin/lychee",
    "/usr/share/applications/lychee.desktop",
)


def resolve_hashes(files, hashes):
    def resolve(name, seen):
        if name in hashes:
            return hashes[name]
        if name not in files or name in seen or not files[name][1]:
            return None
        target = os.path.normpath(str(PurePosixPath(name).parent / files[name][1]))
        checksum = resolve(target, seen | {name})
        if checksum:
            hashes[name] = checksum
        return checksum

    for name in files:
        resolve(name, set())


def check_launchers(contents, hashes, source):
    wrapper = contents["/usr/bin/lychee"].decode("utf-8")
    commands = [line for line in wrapper.splitlines() if line.startswith("exec ")]
    if commands != ['exec "/opt/lychee/Lychee" "$@"']:
        raise RuntimeError(f"Installed launcher does not resolve /opt/lychee/Lychee: {source}")
    launcher = contents["/opt/lychee/Lychee"].decode("utf-8")
    for token in ('HUXERUI_RESOURCES_DIR="$here/bin/Lychee.resources"',
                  '"$here/lib/ld-linux-x86-64.so.2"', '"$here/bin/Lychee"'):
        if token not in launcher:
            raise RuntimeError(f"Installed launcher cannot resolve its bundled runtime: {source}")
    desktop = contents["/usr/share/applications/lychee.desktop"].decode("utf-8").splitlines()
    if not {"[Desktop Entry]", "Exec=lychee", "Icon=lychee", "Terminal=false"}.issubset(desktop):
        raise RuntimeError(f"Invalid installed desktop entry: {source}")
    metadata = json.loads(contents["/opt/lychee/mcpp-package.json"])
    match = ASSET.fullmatch(source.name)
    if (not match or metadata.get("name") != "Lychee" or metadata.get("version") != match[1]
            or metadata.get("mode") != "self-contained"):
        raise RuntimeError(f"Staged package identity or runtime mode does not match {source.name}")
    for entry in metadata["files"]:
        name = "/opt/lychee/" + entry["path"]
        if entry.get("sha256") and hashes.get(name) != entry["sha256"]:
            raise RuntimeError(f"Stale or missing staged-file checksum in {source}: {entry['path']}")


def check_payload(files, source):
    """Validate installed names, sizes and symlink targets, not archive labels."""
    for name, (size, target) in files.items():
        path = PurePosixPath(name)
        if not path.is_absolute() or ".." in path.parts or "\n" in name or "\t" in name:
            raise RuntimeError(f"Unsafe payload path in {source}: {name!r}")
        allowed = (name == "/opt" or name.startswith("/opt/lychee/") or name == "/opt/lychee"
                   or name in REQUIRED_FILES or name in {
                       "/usr", "/usr/bin", "/usr/share", "/usr/share/applications",
                       "/usr/share/icons", "/usr/share/icons/hicolor",
                       "/usr/share/icons/hicolor/scalable", "/usr/share/icons/hicolor/scalable/apps",
                   })
        if not allowed:
            raise RuntimeError(f"Unexpected installed path in {source}: {name}")
        if target:
            # Relative links must remain in the private payload. Absolute links
            # would bind a self-contained closure to a build/host filesystem.
            resolved = list(path.parent.parts)
            if PurePosixPath(target).is_absolute():
                raise RuntimeError(f"Absolute package symlink in {source}: {name}")
            for part in PurePosixPath(target).parts:
                if part == "..":
                    if len(resolved) <= 3:
                        raise RuntimeError(f"Escaping package symlink in {source}: {name}")
                    resolved.pop()
                elif part != ".":
                    resolved.append(part)
            if tuple(resolved[:3]) != ("/", "opt", "lychee"):
                raise RuntimeError(f"Escaping package symlink in {source}: {name}")
    def nonempty_file(name, visited):
        if name not in files or name in visited:
            return False
        size, target = files[name]
        if not target:
            return size > 0
        resolved = os.path.normpath(str(PurePosixPath(name).parent / target))
        return nonempty_file(resolved, visited | {name})

    for name in REQUIRED_FILES:
        if not nonempty_file(name, set()):
            raise RuntimeError(f"Missing, empty or dangling payload file in {source}: {name}")
    for name in TEXT_FILES:
        if files[name][1] or files[name][0] > 16 * 1024 * 1024:
            raise RuntimeError(f"Invalid or oversized package metadata in {source}: {name}")


def validate_deb(path, version):
    expected, _, _ = package_versions(version)
    fields = text(["dpkg-deb", "--show", "--showformat=${Package}\\n${Version}\\n${Architecture}\\n${Maintainer}\\n${Homepage}\\n", str(path)])
    values = fields.splitlines()
    if (len(values) != 5 or values[:3] != ["lychee", expected, "amd64"]
            or not re.fullmatch(r"[^<>\r\n]+ <[^<>\s]+@[^<>\s]+>", values[3])
            or values[4] != "https://github.com/FarnaHerry/Lychee"):
        raise RuntimeError(f"Debian metadata does not match {path.name}: {fields!r}")
    # Read the complete data archive, detecting malformed/truncated packages
    # and stale embedded hashes without extracting untrusted paths.
    process = subprocess.Popen(["dpkg-deb", "--fsys-tarfile", str(path)], stdout=subprocess.PIPE)
    files, contents, hashes = {}, {}, {}
    try:
        with tarfile.open(fileobj=process.stdout, mode="r|") as archive:
            for member in archive:
                name = "/" + member.name.removeprefix("./").lstrip("/").rstrip("/")
                if name == "/":
                    continue
                if name in files:
                    raise RuntimeError(f"Duplicate payload path in {path}: {name}")
                if not (member.isfile() or member.isdir() or member.issym()):
                    raise RuntimeError(f"Unsupported payload entry in {path}: {name}")
                files[name] = (member.size, member.linkname if member.issym() else "")
                if member.isfile():
                    stream = archive.extractfile(member)
                    if name in TEXT_FILES:
                        if member.size > 16 * 1024 * 1024:
                            raise RuntimeError(f"Oversized package metadata: {name}")
                        contents[name] = stream.read()
                        hashes[name] = hashlib.sha256(contents[name]).hexdigest()
                    else:
                        hashes[name] = hashlib.file_digest(stream, "sha256").hexdigest()
        if process.wait() != 0:
            raise RuntimeError(f"Cannot read Debian payload: {path}")
    finally:
        process.stdout.close()
        if process.poll() is None:
            process.kill()
        process.wait()
    check_payload(files, path)
    resolve_hashes(files, hashes)
    check_launchers(contents, hashes, path)


def validate_rpm(path, version):
    _, expected_version, expected_release = package_versions(version)
    fields = text(["rpm", "-qp", "--nosignature", "--queryformat",
                   "%{NAME}\\n%{VERSION}\\n%{RELEASE}\\n%{ARCH}\\n%{EPOCHNUM}\\n%{LICENSE}\\n%{URL}\\n%{PACKAGER}\\n", str(path)])
    values = fields.splitlines()
    if (len(values) != 8 or values[:5] != ["lychee", expected_version, expected_release, "x86_64", "0"]
            or values[5:7] != ["Apache-2.0", "https://github.com/FarnaHerry/Lychee"]
            or not re.fullmatch(r"[^<>\r\n]+ <[^<>\s]+@[^<>\s]+>", values[7])):
        raise RuntimeError(f"RPM metadata does not match {path.name}: {fields!r}")
    run(["rpm", "--checksig", "--nosignature", str(path)], stdout=subprocess.PIPE)
    algorithm = text(["rpm", "-qp", "--nosignature", "--queryformat", "%{FILEDIGESTALGO}", str(path)])
    if algorithm != "8":
        raise RuntimeError(f"RPM payload must use SHA256 file digests: {path}")
    listing = text(["rpm", "-qp", "--nosignature", "--queryformat",
                    "[%{FILENAMES}\\t%{FILESIZES}\\t%{FILELINKTOS}\\t%{FILEDIGESTS}\\n]", str(path)])
    files, hashes = {}, {}
    for line in listing.splitlines():
        name, size, target, checksum = line.split("\t")
        if name in files:
            raise RuntimeError(f"Duplicate RPM payload path in {path}: {name}")
        files[name] = (int(size), target)
        if checksum:
            hashes[name] = checksum
    check_payload(files, path)
    resolve_hashes(files, hashes)
    # Extract only four bounded metadata files, not the runtime closure. Both
    # tools are real RPM/GNU payload readers and must successfully finish.
    with tempfile.TemporaryDirectory(prefix="lychee-rpm-metadata-") as temporary:
        process = subprocess.Popen(["rpm2cpio", str(path)], stdout=subprocess.PIPE)
        try:
            patterns = [prefix + name.lstrip("/") for name in TEXT_FILES for prefix in ("", "./", "/")]
            run(["cpio", "--extract", "--quiet", "--make-directories", "--no-absolute-filenames",
                 "--no-preserve-owner", *patterns], stdin=process.stdout, cwd=temporary)
            process.stdout.close()
            if process.wait() != 0:
                raise RuntimeError(f"Cannot read RPM payload: {path}")
        finally:
            process.stdout.close()
            if process.poll() is None:
                process.kill()
            process.wait()
        contents = {name: (Path(temporary) / name.lstrip("/")).read_bytes() for name in TEXT_FILES}
        check_launchers(contents, hashes, path)


def collect_assets(root):
    assets = []
    identities = {}
    filenames = {}
    for path in sorted(root.rglob("*")):
        if path.suffix.lower() not in {".deb", ".rpm"}:
            continue
        if path.is_symlink() or not path.is_file() or path.stat().st_size == 0:
            raise RuntimeError(f"Not a nonempty regular package: {path}")
        match = ASSET.fullmatch(path.name)
        if not match:
            raise RuntimeError(f"Unsafe or unexpected Release package filename: {path.name!r}")
        version = match[1]
        _, prerelease, _ = parse_version(version)
        if prerelease:
            raise RuntimeError(f"Prerelease cannot enter the stable repositories: {path.name}")
        kind = path.suffix[1:]
        versions = package_versions(version)
        identity = (kind, versions[0] if kind == "deb" else versions[1:])
        checksum = digest(path)
        previous = identities.get(identity)
        if previous is not None:
            if previous != (path.name, checksum):
                raise RuntimeError(f"Conflicting package identity: {path.name}")
            continue
        if path.name in filenames and filenames[path.name] != checksum:
            raise RuntimeError(f"Release asset changed content: {path.name}")
        (validate_deb if kind == "deb" else validate_rpm)(path, version)
        identities[identity] = (path.name, checksum)
        filenames[path.name] = checksum
        assets.append((path, kind))
    return assets


def gpg_sign(source, destination, fingerprint, clear=False):
    command = ["gpg", "--batch", "--yes", "--pinentry-mode", "loopback", "--passphrase-fd", "0",
               "--local-user", fingerprint, "--digest-algo", "SHA256", "--armor",
               "--output", str(destination), "--clearsign" if clear else "--detach-sign", str(source)]
    run(command, input=os.environ.get("REPOSITORY_GPG_PASSPHRASE", "").encode() + b"\n")


def build_apt(root, fingerprint):
    pool = root / "pool/main/l/lychee"
    pool.mkdir(parents=True, exist_ok=True)
    binary = root / "dists/stable/main/binary-amd64"
    binary.mkdir(parents=True)
    # --arch filters *_amd64.deb names, not control metadata; Release assets
    # deliberately use the Lychee-<version>-linux-amd64.deb contract instead.
    packages = run(["dpkg-scanpackages", "--multiversion", "pool", "/dev/null"],
                   cwd=root, stdout=subprocess.PIPE).stdout
    (binary / "Packages").write_bytes(packages)
    (binary / "Packages.gz").write_bytes(gzip.compress(packages, mtime=0))
    suite = root / "dists/stable"
    release = run([
        "apt-ftparchive", "-o", "APT::FTPArchive::Release::Origin=Lychee",
        "-o", "APT::FTPArchive::Release::Label=Lychee",
        "-o", "APT::FTPArchive::Release::Suite=stable",
        "-o", "APT::FTPArchive::Release::Codename=stable",
        "-o", "APT::FTPArchive::Release::Architectures=amd64",
        "-o", "APT::FTPArchive::Release::Components=main",
        "-o", "APT::FTPArchive::Release::Description=Lychee stable packages",
        "release", ".",
    ], cwd=suite, stdout=subprocess.PIPE).stdout
    (suite / "Release").write_bytes(release)
    gpg_sign(suite / "Release", suite / "InRelease", fingerprint, clear=True)
    gpg_sign(suite / "Release", suite / "Release.gpg", fingerprint)


def build_rpm(root, fingerprint, public_key, base_url, work):
    architecture = root / "x86_64"
    architecture.mkdir(parents=True, exist_ok=True)
    # The passphrase never appears in argv or logs. Use the installed rpm's
    # own signing macro, extending its GPG arguments (compatible with rpm 4/6).
    passphrase = work / "passphrase"
    fd = os.open(passphrase, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(os.environ.get("REPOSITORY_GPG_PASSPHRASE", "") + "\n")
    database = work / "rpmdb"
    database.mkdir()
    run(["rpm", "--dbpath", str(database), "--import", str(public_key)])
    for path in sorted(architecture.glob("*.rpm")):
        command = ["rpmsign", "--define", f"_gpg_name {fingerprint}",
                   "--define", f"_openpgp_sign_id {fingerprint}",
                   "--define", "_gpg_digest_algo sha256", "--define", "_openpgp_sign gpg",
                   "--define", f"_gpg_sign_cmd_extra_args --batch --pinentry-mode loopback --passphrase-file {shlex.quote(str(passphrase))}"]
        if os.environ.get("GNUPGHOME"):
            command += ["--define", f"_gpg_path {os.environ['GNUPGHOME']}"]
        run(command + ["--resign", str(path)])
        report = text(["rpm", "--dbpath", str(database), "--checksig", "--verbose", str(path)])
        if not re.search(r"(?im)^.*signature.*: OK\s*$", report):
            raise RuntimeError(f"RPM signature was not verified: {path.name}\n{report}")
    run(["createrepo_c", "--checksum", "sha256", "--general-compress-type", "gz", str(architecture)])
    metadata = architecture / "repodata/repomd.xml"
    gpg_sign(metadata, metadata.with_suffix(".xml.asc"), fingerprint)
    (root / "lychee.repo").write_text(
        "[lychee]\nname=Lychee stable\n"
        f"baseurl={base_url}/rpm/x86_64/\n"
        "enabled=1\ngpgcheck=1\nrepo_gpgcheck=1\n"
        f"gpgkey={base_url}/rpm/lychee.asc\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Recursively scanned, checksum-verified stable Release downloads")
    parser.add_argument("--output", type=Path, required=True, help="Site root; replaces only apt/ and rpm/ after successful generation")
    parser.add_argument("--base-url", required=True, help="Public HTTPS Pages site URL, including its project path")
    args = parser.parse_args()
    fingerprint = os.environ.get("REPOSITORY_GPG_FINGERPRINT", "").upper()
    if not re.fullmatch(r"[0-9A-F]{40}", fingerprint):
        raise RuntimeError("REPOSITORY_GPG_FINGERPRINT must identify the imported signing key by its full fingerprint")
    if "\n" in os.environ.get("REPOSITORY_GPG_PASSPHRASE", "") or "\r" in os.environ.get("REPOSITORY_GPG_PASSPHRASE", ""):
        raise RuntimeError("Repository signing passphrase must be a single line")
    base_url = args.base_url.rstrip("/")
    url = urlsplit(base_url)
    if (url.scheme != "https" or not url.netloc or url.username or url.password or url.query or url.fragment
            or any(character.isspace() for character in base_url) or "$" in base_url):
        raise RuntimeError("--base-url must be an HTTPS site URL without credentials, query, fragment or whitespace")
    source = args.input.resolve(strict=True)
    output = args.output.resolve()
    if not source.is_dir() or source == output or source.is_relative_to(output) or output.is_relative_to(source):
        raise RuntimeError("Input and site output must be separate, non-overlapping directories")
    assets = collect_assets(source)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="lychee-repositories-", dir=output.parent) as temporary:
        work = Path(temporary)
        site = work / "site"
        apt = site / "apt"
        rpm = site / "rpm"
        (apt / "pool/main/l/lychee").mkdir(parents=True)
        (rpm / "x86_64").mkdir(parents=True)
        public_key = run(["gpg", "--batch", "--armor", "--export", fingerprint], stdout=subprocess.PIPE).stdout
        if not public_key:
            raise RuntimeError("Signing public key is not available in the GPG keyring")
        (apt / "lychee.asc").write_bytes(public_key)
        (rpm / "lychee.asc").write_bytes(public_key)
        for path, kind in assets:
            destination = apt / "pool/main/l/lychee" if kind == "deb" else rpm / "x86_64"
            shutil.copyfile(path, destination / path.name)
        build_apt(apt, fingerprint)
        build_rpm(rpm, fingerprint, rpm / "lychee.asc", base_url, work)
        output.mkdir(parents=True, exist_ok=True)
        for name in ("apt", "rpm"):
            destination = output / name
            if destination.is_symlink() or (destination.exists() and not destination.is_dir()):
                raise RuntimeError(f"Refusing to replace non-directory site entry: {destination}")
        for name in ("apt", "rpm"):
            destination = output / name
            if destination.exists():
                shutil.rmtree(destination)
            shutil.move(site / name, destination)
    print(f"Published {len(assets)} validated native packages under {output / 'apt'} and {output / 'rpm'}")


if __name__ == "__main__":
    main()
