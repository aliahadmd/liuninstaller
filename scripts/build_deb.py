#!/usr/bin/env python3
from __future__ import annotations

import os
import shutil
import subprocess
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BUILD_ROOT = ROOT / "build/debroot"
PYTHON_DIST = ROOT / "build/python-dist"
DIST = ROOT / "dist"
PACKAGE_NAME = "liuninstaller"
VERSION = "0.1.0"


def main() -> int:
    if BUILD_ROOT.exists():
        shutil.rmtree(BUILD_ROOT)
    DIST.mkdir(exist_ok=True)

    _build_python_wheel()
    _install_package()
    _install_wrappers()
    _install_data()
    _install_control()
    _normalise_modes()

    output = DIST / f"{PACKAGE_NAME}_{VERSION}_all.deb"
    if output.exists():
        output.unlink()
    subprocess.run(
        ["dpkg-deb", "--root-owner-group", "--build", str(BUILD_ROOT), str(output)],
        check=True,
    )
    print(output)
    return 0


def _install_package() -> None:
    target = BUILD_ROOT / "usr/lib/liuninstaller"
    target.mkdir(parents=True, exist_ok=True)
    wheels = sorted(PYTHON_DIST.glob("*.whl"))
    if not wheels:
        raise RuntimeError("uv did not build a wheel.")
    with zipfile.ZipFile(wheels[0]) as wheel:
        wheel.extractall(target)


def _build_python_wheel() -> None:
    if PYTHON_DIST.exists():
        shutil.rmtree(PYTHON_DIST)
    PYTHON_DIST.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "uv",
            "build",
            "--wheel",
            "--out-dir",
            str(PYTHON_DIST),
            "--no-python-downloads",
        ],
        cwd=ROOT,
        check=True,
    )


def _install_wrappers() -> None:
    bin_dir = BUILD_ROOT / "usr/bin"
    helper_dir = BUILD_ROOT / "usr/lib/liuninstaller"
    bin_dir.mkdir(parents=True, exist_ok=True)
    helper_dir.mkdir(parents=True, exist_ok=True)

    app = bin_dir / "liuninstaller"
    app.write_text(
        "#!/bin/sh\n"
        "export PYTHONPATH=/usr/lib/liuninstaller\n"
        "exec python3 -m deb_app_uninstaller \"$@\"\n",
        encoding="utf-8",
    )
    app.chmod(0o755)

    helper = helper_dir / "liuninstaller-helper"
    helper.write_text(
        "#!/bin/sh\n"
        "exec python3 /usr/lib/liuninstaller/deb_app_uninstaller/privileged_helper.py \"$@\"\n",
        encoding="utf-8",
    )
    helper.chmod(0o755)


def _install_data() -> None:
    desktop_dir = BUILD_ROOT / "usr/share/applications"
    metainfo_dir = BUILD_ROOT / "usr/share/metainfo"
    polkit_dir = BUILD_ROOT / "usr/share/polkit-1/actions"
    icon_dir = BUILD_ROOT / "usr/share/icons/hicolor/scalable/apps"
    desktop_dir.mkdir(parents=True, exist_ok=True)
    metainfo_dir.mkdir(parents=True, exist_ok=True)
    polkit_dir.mkdir(parents=True, exist_ok=True)
    icon_dir.mkdir(parents=True, exist_ok=True)

    shutil.copy2(
        ROOT / "data/io.github.liuninstaller.LiUninstaller.desktop",
        desktop_dir / "io.github.liuninstaller.LiUninstaller.desktop",
    )
    shutil.copy2(
        ROOT / "data/io.github.liuninstaller.LiUninstaller.metainfo.xml",
        metainfo_dir / "io.github.liuninstaller.LiUninstaller.metainfo.xml",
    )
    shutil.copy2(
        ROOT / "data/io.github.liuninstaller.LiUninstaller.policy",
        polkit_dir / "io.github.liuninstaller.LiUninstaller.policy",
    )
    shutil.copy2(
        ROOT / "data/icons/hicolor/scalable/apps/liuninstaller.svg",
        icon_dir / "liuninstaller.svg",
    )


def _install_control() -> None:
    debian = BUILD_ROOT / "DEBIAN"
    debian.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "packaging/control", debian / "control")
    os.chmod(debian / "control", 0o644)


def _normalise_modes() -> None:
    BUILD_ROOT.chmod(0o755)
    for path in BUILD_ROOT.rglob("*"):
        if path.is_dir():
            path.chmod(0o755)
        elif path.is_file():
            path.chmod(0o644)

    for executable in (
        BUILD_ROOT / "usr/bin/liuninstaller",
        BUILD_ROOT / "usr/lib/liuninstaller/liuninstaller-helper",
        BUILD_ROOT / "usr/lib/liuninstaller/deb_app_uninstaller/privileged_helper.py",
    ):
        if executable.exists():
            executable.chmod(0o755)


if __name__ == "__main__":
    raise SystemExit(main())
