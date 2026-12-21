"""Persistent user configuration."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path


def default_output_dir() -> Path:
    return Path.home() / "Pictures" / "Signatures"


def get_config_path() -> Path:
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
        return base / "HandySign" / "config.json"
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / "handysign" / "config.json"


@dataclass
class AppConfig:
    output_dir: str = ""
    filename_mode: str = "timestamp"  # "timestamp" or "fixed"
    fixed_filename: str = "signature.png"
    copy_to_clipboard: bool = True
    auto_stop_after_save: bool = False
    preferred_port: int = 8765

    def __post_init__(self) -> None:
        if not self.output_dir:
            self.output_dir = str(default_output_dir())
        if self.filename_mode not in ("timestamp", "fixed"):
            self.filename_mode = "timestamp"
        if not self.fixed_filename.strip():
            self.fixed_filename = "signature.png"
        if not (1 <= int(self.preferred_port) <= 65535):
            self.preferred_port = 8765
        else:
            self.preferred_port = int(self.preferred_port)


def load_config(path: Path | None = None) -> AppConfig:
    cfg_path = path or get_config_path()
    if not cfg_path.is_file():
        return AppConfig()
    try:
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return AppConfig()
    if not isinstance(raw, dict):
        return AppConfig()
    valid_keys = {f.name for f in fields(AppConfig)}
    filtered = {k: v for k, v in raw.items() if k in valid_keys}
    try:
        return AppConfig(**filtered)
    except (TypeError, ValueError):
        return AppConfig()


def save_config(cfg: AppConfig, path: Path | None = None) -> None:
    cfg_path = path or get_config_path()
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(json.dumps(asdict(cfg), indent=2) + "\n", encoding="utf-8")
