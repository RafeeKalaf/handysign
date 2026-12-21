from __future__ import annotations

import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from handysign.clipboard import copy_image_to_clipboard


def test_copy_missing_file(tmp_path: Path) -> None:
    ok, msg = copy_image_to_clipboard(tmp_path / "missing.png")
    assert ok is False
    assert "not found" in msg.lower()


def test_copy_linux_wl_copy_uses_devnull(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    img = tmp_path / "sig.png"
    img.write_bytes(b"fake-png")
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")

    with (
        patch("handysign.clipboard.sys.platform", "linux"),
        patch("handysign.clipboard.shutil.which", side_effect=lambda cmd: f"/usr/bin/{cmd}"),
        patch(
            "handysign.clipboard.subprocess.run",
            return_value=SimpleNamespace(returncode=0),
        ) as mock_run,
    ):
        ok, msg = copy_image_to_clipboard(img)

    assert ok is True
    assert "Copied" in msg
    args, kwargs = mock_run.call_args
    assert args[0] == ["wl-copy", "--type", "image/png"]
    assert kwargs["stdout"] is subprocess.DEVNULL
    assert kwargs["stderr"] is subprocess.DEVNULL


def test_copy_linux_wl_copy_timeout_falls_back_to_xclip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    img = tmp_path / "sig.png"
    img.write_bytes(b"fake-png")
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")

    def fake_run(cmd: list[str], **_kwargs: object) -> SimpleNamespace:
        if cmd[0] == "wl-copy":
            raise subprocess.TimeoutExpired(cmd, timeout=5)
        return SimpleNamespace(returncode=0)

    with (
        patch("handysign.clipboard.sys.platform", "linux"),
        patch("handysign.clipboard.shutil.which", side_effect=lambda cmd: f"/usr/bin/{cmd}"),
        patch("handysign.clipboard.subprocess.run", side_effect=fake_run) as mock_run,
    ):
        ok, msg = copy_image_to_clipboard(img)

    assert ok is True
    assert "Copied" in msg
    assert mock_run.call_count == 2
    xclip_args, xclip_kwargs = mock_run.call_args_list[1]
    assert xclip_args[0][0] == "xclip"
    assert xclip_kwargs["stdin"] is subprocess.DEVNULL
    assert xclip_kwargs["stdout"] is subprocess.DEVNULL
    assert xclip_kwargs["stderr"] is subprocess.DEVNULL


def test_copy_linux_gtk3_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    img = tmp_path / "sig.png"
    img.write_bytes(b"fake-png")
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)

    with (
        patch("handysign.clipboard.sys.platform", "linux"),
        patch("handysign.clipboard.shutil.which", return_value=None),
        patch("handysign.clipboard.Path.is_file", return_value=True),
        patch(
            "handysign.clipboard.subprocess.run",
            return_value=SimpleNamespace(returncode=0),
        ) as mock_run,
    ):
        ok, msg = copy_image_to_clipboard(img)

    assert ok is True
    assert "Copied" in msg
    assert Path(mock_run.call_args.args[0][0]).as_posix() == "/usr/bin/python3"


def test_copy_macos_osascript(tmp_path: Path) -> None:
    img = tmp_path / "sig.png"
    img.write_bytes(b"fake-png")

    with (
        patch("handysign.clipboard.sys.platform", "darwin"),
        patch(
            "handysign.clipboard.subprocess.run",
            return_value=SimpleNamespace(returncode=0),
        ) as mock_run,
    ):
        ok, msg = copy_image_to_clipboard(img)

    assert ok is True
    assert "Copied" in msg
    assert mock_run.call_args.args[0][0] == "osascript"
