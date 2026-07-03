from __future__ import annotations

import os
import re
import shlex
import subprocess
from pathlib import Path

from .models import AppEntry, LeftoverItem


DESKTOP_DIRS = (
    Path("/usr/share/applications"),
    Path("/usr/local/share/applications"),
    Path.home() / ".local/share/applications",
)

APPLICATION_SECTIONS = {
    "admin",
    "comm",
    "database",
    "devel",
    "editors",
    "education",
    "games",
    "gnome",
    "graphics",
    "hamradio",
    "httpd",
    "interpreters",
    "kde",
    "mail",
    "math",
    "misc",
    "net",
    "news",
    "otherosfs",
    "science",
    "shells",
    "sound",
    "tasks",
    "tex",
    "text",
    "utils",
    "video",
    "web",
    "x11",
}

NOISY_ALIAS_WORDS = {
    "app",
    "apps",
    "bin",
    "cache",
    "config",
    "data",
    "debian",
    "desktop",
    "doc",
    "docs",
    "etc",
    "gnome",
    "gtk",
    "kde",
    "lib",
    "linux",
    "local",
    "package",
    "packages",
    "python",
    "qt",
    "share",
    "ubuntu",
    "usr",
    "var",
    "x11",
}

USER_LEFTOVER_ROOTS = (
    Path.home() / ".config",
    Path.home() / ".cache",
    Path.home() / ".local/share",
    Path.home() / ".local/state",
    Path.home() / ".var/app",
)

SYSTEM_LEFTOVER_ROOTS = (
    Path("/etc"),
    Path("/var/lib"),
    Path("/var/cache"),
    Path("/opt"),
    Path("/usr/local/share"),
)


def list_applications(include_system_packages: bool = False) -> list[AppEntry]:
    packages = _installed_packages()
    desktop_entries = _desktop_entries()
    gui_packages: dict[str, AppEntry] = {}

    for desktop in desktop_entries:
        package = _owning_package(desktop["path"])
        if not package or package not in packages:
            continue

        base = packages[package]
        aliases = _build_aliases(
            package=package,
            name=desktop.get("name") or base.name,
            exec_name=desktop.get("exec_name"),
            desktop_file=desktop["path"].name,
        )
        gui_packages[package] = AppEntry(
            package=package,
            name=desktop.get("name") or base.name,
            version=base.version,
            summary=base.summary,
            section=base.section,
            installed_size_kb=base.installed_size_kb,
            desktop_file=str(desktop["path"]),
            exec_name=desktop.get("exec_name"),
            icon=desktop.get("icon"),
            is_gui=True,
            aliases=aliases,
        )

    if not include_system_packages:
        return sorted(gui_packages.values(), key=lambda item: item.name.casefold())

    entries = dict(gui_packages)
    for package, entry in packages.items():
        if package in entries:
            continue
        if _looks_like_application_package(entry):
            entries[package] = entry

    return sorted(entries.values(), key=lambda item: item.name.casefold())


def scan_leftovers(entry: AppEntry) -> list[LeftoverItem]:
    items: list[LeftoverItem] = []
    seen: set[Path] = set()

    for root in USER_LEFTOVER_ROOTS:
        items.extend(_candidate_leftovers(root, entry.aliases, "User", seen))

    for root in SYSTEM_LEFTOVER_ROOTS:
        items.extend(_candidate_leftovers(root, entry.aliases, "System", seen))

    return sorted(items, key=lambda item: (item.scope, item.path.casefold()))


def _candidate_leftovers(
    root: Path, aliases: tuple[str, ...], scope: str, seen: set[Path]
) -> list[LeftoverItem]:
    results: list[LeftoverItem] = []
    for alias in aliases:
        for candidate in _alias_path_variants(root, alias):
            if candidate in seen or not candidate.exists():
                continue
            seen.add(candidate)
            results.append(
                LeftoverItem(
                    path=str(candidate),
                    kind=_path_kind(candidate),
                    scope=scope,
                    size_bytes=_path_size(candidate),
                    reason=f"Matched application name '{alias}'",
                )
            )
    return results


def _alias_path_variants(root: Path, alias: str) -> tuple[Path, ...]:
    variants = [root / alias]
    if "-" in alias:
        variants.append(root / alias.replace("-", "_"))
    if "_" in alias:
        variants.append(root / alias.replace("_", "-"))
    if root == Path.home():
        variants.append(root / f".{alias}")
    return tuple(dict.fromkeys(variants))


def _installed_packages() -> dict[str, AppEntry]:
    fmt = (
        "${binary:Package}\\t${Version}\\t${binary:Summary}\\t"
        "${Section}\\t${Installed-Size}\\t${Status}\\n"
    )
    output = _run(["dpkg-query", "-W", f"-f={fmt}"])
    packages: dict[str, AppEntry] = {}

    for line in output.splitlines():
        parts = line.split("\t")
        if len(parts) != 6:
            continue
        package, version, summary, section, installed_size, status = parts
        if status != "install ok installed":
            continue
        installed_size_kb = int(installed_size or "0") if installed_size.isdigit() else 0
        packages[package] = AppEntry(
            package=package,
            name=package,
            version=version,
            summary=summary,
            section=section,
            installed_size_kb=installed_size_kb,
            aliases=_build_aliases(package=package, name=package),
        )

    return packages


def _desktop_entries() -> list[dict[str, str | Path]]:
    entries: list[dict[str, str | Path]] = []
    for directory in DESKTOP_DIRS:
        if not directory.is_dir():
            continue
        for path in sorted(directory.glob("*.desktop")):
            parsed = _parse_desktop_file(path)
            if parsed:
                entries.append(parsed)
    return entries


def _parse_desktop_file(path: Path) -> dict[str, str | Path] | None:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None

    in_entry = False
    values: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            in_entry = line == "[Desktop Entry]"
            continue
        if not in_entry or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key] = value

    if values.get("Type") != "Application":
        return None
    if _desktop_bool(values.get("NoDisplay")) or _desktop_bool(values.get("Hidden")):
        return None

    name = values.get("Name")
    exec_line = values.get("Exec")
    if not name or not exec_line:
        return None

    return {
        "path": path,
        "name": name,
        "exec_name": _exec_name(exec_line),
        "icon": values.get("Icon", ""),
    }


def _desktop_bool(value: str | None) -> bool:
    return bool(value and value.casefold() == "true")


def _exec_name(exec_line: str) -> str:
    cleaned = re.sub(r"\s+%[fFuUdDnNickvm]", "", exec_line)
    try:
        parts = shlex.split(cleaned)
    except ValueError:
        parts = cleaned.split()
    if not parts:
        return ""
    return Path(parts[0]).name


def _owning_package(path: Path) -> str | None:
    try:
        result = subprocess.run(
            ["dpkg-query", "-S", str(path)],
            check=False,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None

    if result.returncode != 0 or ": " not in result.stdout:
        return None
    owners = result.stdout.split(": ", 1)[0].split(",")
    return owners[0].strip()


def _looks_like_application_package(entry: AppEntry) -> bool:
    if entry.section.split("/", 1)[-1] in APPLICATION_SECTIONS:
        return True
    package = entry.package.split(":", 1)[0]
    return not (
        package.startswith(("lib", "gir1.", "python3-", "perl-", "ruby-", "fonts-"))
        or "-dev" in package
        or package.endswith(("-dev", "-doc", "-dbg", "-dbgsym", "-common", "-data"))
    )


def _build_aliases(
    package: str,
    name: str,
    exec_name: str | None = None,
    desktop_file: str | None = None,
) -> tuple[str, ...]:
    candidates = [
        package.split(":", 1)[0],
        name,
        exec_name or "",
        (desktop_file or "").removesuffix(".desktop"),
    ]
    aliases: list[str] = []
    for candidate in candidates:
        for alias in _alias_forms(candidate):
            if alias not in aliases:
                aliases.append(alias)
    return tuple(aliases)


def _alias_forms(value: str) -> tuple[str, ...]:
    value = value.strip().casefold()
    if not value:
        return ()
    normalized = re.sub(r"[^a-z0-9._+-]+", "-", value).strip(".-_+")
    normalized = re.sub(r"[-_]{2,}", "-", normalized)
    forms = {
        normalized,
        normalized.replace("_", "-"),
        normalized.replace("-", "_"),
    }
    return tuple(
        item
        for item in forms
        if len(item) >= 3 and item not in NOISY_ALIAS_WORDS and not item.isdigit()
    )


def _path_kind(path: Path) -> str:
    if path.is_symlink():
        return "Symlink"
    if path.is_dir():
        return "Folder"
    return "File"


def _path_size(path: Path) -> int:
    try:
        if path.is_symlink() or path.is_file():
            return path.lstat().st_size
        total = 0
        for root, dirs, files in os.walk(path, followlinks=False):
            for name in dirs + files:
                item = Path(root) / name
                try:
                    total += item.lstat().st_size
                except OSError:
                    continue
        return total
    except OSError:
        return 0


def _run(args: list[str]) -> str:
    result = subprocess.run(
        args,
        check=True,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=60,
    )
    return result.stdout
