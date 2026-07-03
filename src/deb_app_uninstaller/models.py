from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class AppEntry:
    package: str
    name: str
    version: str
    summary: str = ""
    section: str = ""
    installed_size_kb: int = 0
    desktop_file: str | None = None
    exec_name: str | None = None
    icon: str | None = None
    is_gui: bool = False
    aliases: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class LeftoverItem:
    path: str
    kind: str
    scope: str
    size_bytes: int
    reason: str

    @property
    def size_label(self) -> str:
        value = float(self.size_bytes)
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if value < 1024 or unit == "TB":
                if unit == "B":
                    return f"{int(value)} {unit}"
                return f"{value:.1f} {unit}"
            value /= 1024
