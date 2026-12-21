from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from handysign import __version__
from handysign.cli import main
from handysign.config import AppConfig


def test_cli_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_cli_help(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert "--headless" in out
    assert "--stdout" in out
    assert "Examples:" in out


def test_cli_rejects_invalid_port(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--port", "99999"]) == 2
    assert "invalid port" in capsys.readouterr().err


@pytest.mark.parametrize("bad_pin", ["123", "12/34", '12"34', "12?34", "12 34"])
def test_cli_rejects_invalid_pin(bad_pin: str, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--pin", bad_pin]) == 2
    assert "PIN" in capsys.readouterr().err


def test_cli_gui_passes_overrides_without_mutating_config(tmp_path: Path) -> None:
    original_cfg = AppConfig(
        output_dir=str(tmp_path / "default_out"),
        filename_mode="timestamp",
        fixed_filename="signature.png",
        copy_to_clipboard=True,
        auto_stop_after_save=False,
        preferred_port=8765,
    )
    override_dir = tmp_path / "custom_out"

    with (
        patch("handysign.cli.load_config", return_value=original_cfg),
        patch("handysign.gui.run_gui", return_value=0) as mock_run_gui,
    ):
        rc = main(
            [
                "--dir",
                str(override_dir),
                "--filename",
                "once.png",
                "--port",
                "9000",
                "--pin",
                "my_pin-1",
                "--no-clipboard",
                "--once",
            ]
        )

    assert rc == 0
    mock_run_gui.assert_called_once()
    kwargs = mock_run_gui.call_args.kwargs
    assert kwargs["config"].output_dir == str(tmp_path / "default_out")
    assert kwargs["config"].filename_mode == "timestamp"
    assert kwargs["config"].copy_to_clipboard is True
    assert kwargs["config"].auto_stop_after_save is False
    assert kwargs["config"].preferred_port == 8765
    assert kwargs["override_dir"] == override_dir
    assert kwargs["override_filename"] == "once.png"
    assert kwargs["override_port"] == 9000
    assert kwargs["override_no_clipboard"] is True
    assert kwargs["override_once"] is True
    assert kwargs["pin"] == "my_pin-1"
