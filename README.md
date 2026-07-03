# LiUninstaller

LiUninstaller is a native GTK/libadwaita uninstaller for Ubuntu and Debian
systems. It lists installed graphical applications, removes selected Debian
packages through `apt`, and helps users review leftover configuration, cache,
and data directories after uninstalling.

The app is designed around Debian package-manager safety. It does not blindly
delete package-owned files under `/usr`; package removal is delegated to
`apt-get`, while leftover cleanup is a separate reviewed step.

## Features

- Scans installed packages and highlights apps with desktop launchers.
- Searches and selects individual or multiple apps.
- Supports uninstall, purge, and autoremove actions.
- Uses `pkexec` for privileged package operations.
- Scans common user and system leftover locations after uninstalling.
- Requires user review before deleting leftover files or folders.
- Plays the desktop completion sound when user-triggered tasks finish.
- Ships as a Debian `.deb` package with a desktop launcher and app icon.

## Install

Download the latest `.deb` from the GitHub Releases page, then install it:

```bash
sudo apt install ./liuninstaller_0.1.0_all.deb
```

After installation, launch **LiUninstaller** from the application menu or run:

```bash
liuninstaller
```

## Runtime dependencies

LiUninstaller depends on Ubuntu/Debian system packages for GTK, libadwaita,
PyGObject, PolicyKit, APT, and dpkg:

```bash
sudo apt install python3 python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 apt dpkg hicolor-icon-theme policykit-1
```

## Development with uv

GTK, libadwaita, and PyGObject are intentionally installed from Debian packages,
not PyPI. Use a `uv` virtual environment with system site packages enabled:

```bash
uv venv --system-site-packages --no-python-downloads
uv sync
uv run liuninstaller
```

Run tests:

```bash
uv run python -m unittest discover -s tests -v
```

Validate desktop metadata:

```bash
desktop-file-validate data/io.github.liuninstaller.LiUninstaller.desktop
appstreamcli validate --no-net data/io.github.liuninstaller.LiUninstaller.metainfo.xml
```

## Build a .deb

```bash
uv run python scripts/build_deb.py
```

The package is written to `dist/liuninstaller_0.1.0_all.deb`.

Install a locally built package with:

```bash
sudo apt install ./dist/liuninstaller_0.1.0_all.deb
```

## Project layout

```text
src/deb_app_uninstaller/        Python application code
data/                           Desktop, AppStream, PolicyKit, and icon assets
packaging/control               Debian package control metadata
scripts/build_deb.py            uv-backed Debian package builder
tests/                          Unit tests
```

## Safety model

- Package removal is delegated to `apt-get remove` or `apt-get purge`.
- System-level actions are handled by a small `pkexec` helper.
- Leftover cleanup only scans exact app-name matches in common configuration,
  cache, state, and data directories.
- Package-owned files under `/usr` are not manually deleted.
- User-triggered scans and package actions play the desktop completion sound
  when they finish.

## License

GPL-3.0-or-later.
