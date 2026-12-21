from __future__ import annotations

from pathlib import Path

from handysign.config import AppConfig, load_config, save_config


def test_load_missing_returns_defaults(tmp_path: Path) -> None:
    cfg = load_config(tmp_path / "missing.json")
    assert cfg.filename_mode == "timestamp"
    assert cfg.preferred_port == 8765
    assert cfg.copy_to_clipboard is True


def test_save_and_load_roundtrip(tmp_path: Path) -> None:
    cfg_path = tmp_path / "cfg" / "config.json"
    original = AppConfig(
        output_dir=str(tmp_path / "out"),
        filename_mode="fixed",
        fixed_filename="my_sig.png",
        copy_to_clipboard=False,
        auto_stop_after_save=True,
        preferred_port=9001,
    )
    save_config(original, cfg_path)
    loaded = load_config(cfg_path)
    assert loaded == original


def test_load_ignores_invalid_json_and_unknown_keys(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert load_config(bad).filename_mode == "timestamp"

    extra = tmp_path / "extra.json"
    extra.write_text('{"filename_mode": "fixed", "unknown_field": 123}', encoding="utf-8")
    cfg = load_config(extra)
    assert cfg.filename_mode == "fixed"
