#!/usr/bin/env python3
"""Package the iOS core from the exact object/archive inputs of mcpp's link edge."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shlex
import subprocess
import sys


def _absolute(path: str, base: Path) -> Path:
    candidate = Path(path)
    return (candidate if candidate.is_absolute() else base / candidate).resolve()


def _query_inputs(ninja: str, build_dir: Path, target: str) -> list[str]:
    result = subprocess.run(
        [ninja, "-C", str(build_dir), "-t", "query", target],
        check=True,
        capture_output=True,
        text=True,
    )
    lines = result.stdout.splitlines()
    if not lines or lines[0].rstrip(":") != target:
        raise ValueError(f"Ninja did not query requested target {target!r}")
    inputs: list[str] = []
    in_inputs = False
    for line in lines[1:]:
        if line.startswith("  ") and not line.startswith("    "):
            in_inputs = line.strip().startswith("input:")
            continue
        if line.startswith("    ") and in_inputs:
            path = line[4:]
            if path.startswith("|| "):
                continue
            inputs.append(path.removeprefix("| "))
    return inputs


def _compile_arguments(entry: dict) -> list[str]:
    if "arguments" in entry:
        return entry["arguments"]
    if "command" in entry:
        return shlex.split(entry["command"])
    raise ValueError("compile database entry has no command")


def _entry_object(compile_db: Path, entry_source: Path) -> Path:
    try:
        entries = json.loads(compile_db.read_text())
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"cannot read compile database {compile_db}: {error}") from error
    matches = []
    for entry in entries:
        directory = Path(entry["directory"])
        if _absolute(entry["file"], directory) != entry_source:
            continue
        args = _compile_arguments(entry)
        outputs = [args[index + 1] for index, arg in enumerate(args[:-1]) if arg == "-o"]
        if len(outputs) != 1:
            raise ValueError(f"entry compile command must have one -o output: {entry_source}")
        matches.append(_absolute(outputs[0], directory))
    if len(matches) != 1:
        raise ValueError(f"expected one compile database entry for {entry_source}, got {len(matches)}")
    return matches[0]


def select_link_members(inputs: list[str], build_dir: Path, entry_object: Path) -> list[Path]:
    """Keep current direct object/archive inputs, excluding only the exact shell entry."""
    members = []
    seen = set()
    for raw in inputs:
        path = _absolute(raw, build_dir)
        if path.suffix not in (".o", ".a"):
            continue
        if path in seen:
            raise ValueError(f"Ninja link closure repeats input {path}")
        seen.add(path)
        if path == entry_object:
            continue
        members.append(path)
    if entry_object not in seen:
        raise ValueError(f"Ninja link closure does not contain the shell entry {entry_object}")
    if not members:
        raise ValueError("Ninja link closure contains no object or archive inputs")
    return members


def package_core(ninja: str, target_file: Path, entry_source: Path, link_tail: Path, output: Path) -> None:
    build_dir = target_file.parent.parent
    target = target_file.relative_to(build_dir).as_posix()
    inputs = _query_inputs(ninja, build_dir, target)
    entry_object = _entry_object(build_dir / "compile_commands.json", entry_source.resolve())
    members = select_link_members(inputs, build_dir, entry_object)
    output.mkdir(parents=True, exist_ok=True)
    archive = output / "libLychee_huxerui.a"
    options = output / "link.rsp"
    subprocess.run(["/usr/bin/libtool", "-static", "-o", str(archive), *map(str, members)], check=True)
    options.write_text(f'-force_load "{archive}"\n' + link_tail.read_text())

    # Keep HuxerUI's official resource package; only the link input collection differs.
    official_resources = target_file.parent / "huxerui-ios" / "Lychee" / "resources"
    resource_link = output / "resources"
    if resource_link.is_symlink() or resource_link.exists():
        if resource_link.is_dir() and not resource_link.is_symlink():
            raise ValueError(f"refusing to replace non-symlink resource directory {resource_link}")
        resource_link.unlink()
    resource_link.symlink_to(official_resources, target_is_directory=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", required=True, type=Path)
    parser.add_argument("--entry", required=True, type=Path)
    parser.add_argument("--ninja", required=True)
    parser.add_argument("--link-tail", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        package_core(args.ninja, args.target.resolve(), args.entry.resolve(), args.link_tail, args.output)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"error: cannot package authoritative iOS core: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
