from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from .models import LeftoverItem


INSTALLED_HELPER = Path("/usr/lib/liuninstaller/liuninstaller-helper")


class ActionError(RuntimeError):
    pass


def remove_packages(packages: list[str], purge: bool = False) -> subprocess.CompletedProcess[str]:
    if not packages:
        raise ActionError("No packages selected.")
    operation = "purge" if purge else "remove"
    return _run_privileged([operation, *packages])


def autoremove() -> subprocess.CompletedProcess[str]:
    return _run_privileged(["autoremove"])


def delete_leftovers(items: list[LeftoverItem]) -> subprocess.CompletedProcess[str]:
    if not items:
        raise ActionError("No leftover files selected.")

    user_paths: list[str] = []
    system_paths: list[str] = []
    home = Path.home().resolve()

    for item in items:
        path = Path(item.path)
        try:
            resolved = path.resolve(strict=False)
        except OSError:
            system_paths.append(item.path)
            continue
        if _is_relative_to(resolved, home):
            user_paths.append(item.path)
        else:
            system_paths.append(item.path)

    output = []
    for path in user_paths:
        _delete_user_path(Path(path), home)
        output.append(f"Deleted {path}")

    if system_paths:
        result = _run_privileged(["delete-leftovers", *system_paths])
        output.append(result.stdout)
        return subprocess.CompletedProcess(
            result.args,
            result.returncode,
            stdout="\n".join(part for part in output if part),
            stderr=result.stderr,
        )

    return subprocess.CompletedProcess(
        ["delete-leftovers", *user_paths],
        0,
        stdout="\n".join(output),
        stderr="",
    )


def _run_privileged(args: list[str]) -> subprocess.CompletedProcess[str]:
    helper = _helper_command()
    command = ["pkexec", *helper, *args]
    return subprocess.run(
        command,
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=None,
    )


def _helper_command() -> list[str]:
    if INSTALLED_HELPER.exists():
        return [str(INSTALLED_HELPER)]
    helper_file = Path(__file__).with_name("privileged_helper.py")
    return [sys.executable, str(helper_file)]


def _delete_user_path(path: Path, home: Path) -> None:
    try:
        resolved = path.resolve(strict=False)
    except OSError as exc:
        raise ActionError(str(exc)) from exc

    if not _is_relative_to(resolved, home):
        raise ActionError(f"Refusing to delete path outside the home directory: {path}")
    if not path.exists() and not path.is_symlink():
        return
    if path.is_symlink() or path.is_file():
        path.unlink()
        return
    if path.is_dir():
        shutil.rmtree(path)
        return
    raise ActionError(f"Unsupported leftover path: {path}")


def _is_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False
