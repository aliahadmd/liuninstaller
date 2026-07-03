#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


PACKAGE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9+.-]*(?::[A-Za-z0-9][A-Za-z0-9-]*)?$")
SYSTEM_ROOTS = (
    Path("/etc"),
    Path("/var/lib"),
    Path("/var/cache"),
    Path("/opt"),
    Path("/usr/local/share"),
)
HOME_SCOPES = {".config", ".cache", ".local", ".var"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Privileged helper for LiUninstaller")
    subparsers = parser.add_subparsers(dest="command", required=True)

    remove_parser = subparsers.add_parser("remove")
    remove_parser.add_argument("packages", nargs="+")

    purge_parser = subparsers.add_parser("purge")
    purge_parser.add_argument("packages", nargs="+")

    subparsers.add_parser("autoremove")

    delete_parser = subparsers.add_parser("delete-leftovers")
    delete_parser.add_argument("paths", nargs="+")

    args = parser.parse_args(argv)

    if os.geteuid() != 0:
        print("This helper must run as root through pkexec.", file=sys.stderr)
        return 126

    if args.command in {"remove", "purge"}:
        packages = _valid_packages(args.packages)
        return _run_apt([args.command, *packages])
    if args.command == "autoremove":
        return _run_apt(["autoremove"])
    if args.command == "delete-leftovers":
        return _delete_leftovers(args.paths)

    print(f"Unknown command: {args.command}", file=sys.stderr)
    return 2


def _valid_packages(packages: list[str]) -> list[str]:
    invalid = [package for package in packages if not PACKAGE_RE.match(package)]
    if invalid:
        raise SystemExit(f"Invalid package name: {', '.join(invalid)}")
    return packages


def _run_apt(args: list[str]) -> int:
    env = os.environ.copy()
    env["DEBIAN_FRONTEND"] = "noninteractive"
    command = ["/usr/bin/apt-get", "-y", *args]
    result = subprocess.run(command, check=False, env=env)
    return result.returncode


def _delete_leftovers(paths: list[str]) -> int:
    for raw_path in paths:
        path = Path(raw_path)
        if not _is_allowed_path(path):
            print(f"Refusing unsafe path: {path}", file=sys.stderr)
            return 1
        try:
            _delete_path(path)
        except OSError as exc:
            print(f"Failed to delete {path}: {exc}", file=sys.stderr)
            return 1
        print(f"Deleted {path}")
    return 0


def _delete_path(path: Path) -> None:
    if not path.exists() and not path.is_symlink():
        return
    if path.is_symlink() or path.is_file():
        path.unlink()
        return
    if path.is_dir():
        shutil.rmtree(path)
        return
    raise OSError(f"Unsupported file type: {path}")


def _is_allowed_path(path: Path) -> bool:
    if not path.is_absolute() or ".." in path.parts:
        return False

    if _under_system_root(path):
        return True
    return _under_home_scope(path)


def _under_system_root(path: Path) -> bool:
    resolved = _safe_resolve(path)
    for root in SYSTEM_ROOTS:
        if _is_relative_to(path, root) and path != root:
            if resolved is None:
                return True
            return _is_relative_to(resolved, root) and resolved != root
    return False


def _under_home_scope(path: Path) -> bool:
    parts = path.parts
    if len(parts) < 5 or parts[1] != "home" or parts[3] not in HOME_SCOPES:
        return False
    if parts[3] == ".local" and (len(parts) < 6 or parts[4] not in {"share", "state"}):
        return False
    if parts[3] == ".var" and (len(parts) < 6 or parts[4] != "app"):
        return False
    return True


def _safe_resolve(path: Path) -> Path | None:
    try:
        return path.resolve(strict=True)
    except OSError:
        return None


def _is_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


if __name__ == "__main__":
    raise SystemExit(main())
