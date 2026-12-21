from __future__ import annotations

import base64
import io
from datetime import datetime
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from handysign import image_ops
from handysign.image_ops import (
    PNG_DATA_URL_PREFIX,
    decode_and_crop_signature,
    make_preview_png_base64,
    make_qr_png_base64,
    make_qr_terminal,
    resolve_output_path,
    sanitize_filename,
    save_signature_png,
)


def _make_data_url(draw_line: bool = True, size: tuple[int, int] = (400, 200)) -> str:
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    if draw_line:
        ImageDraw.Draw(img).line((100, 80, 260, 120), fill=(20, 38, 64, 255), width=6)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return PNG_DATA_URL_PREFIX + base64.b64encode(buf.getvalue()).decode("ascii")


def test_decode_and_crop_trims_transparent_margin() -> None:
    cropped = decode_and_crop_signature(_make_data_url(), padding=10)
    assert cropped.mode == "RGBA"
    assert cropped.width < 220
    assert cropped.height < 100
    assert cropped.getchannel("A").getbbox() is not None


def test_decode_empty_canvas_raises() -> None:
    with pytest.raises(ValueError, match="empty"):
        decode_and_crop_signature(_make_data_url(draw_line=False))


def test_decode_rejects_bad_prefix() -> None:
    with pytest.raises(ValueError, match="PNG data URL"):
        decode_and_crop_signature("data:image/jpeg;base64,abc")


def test_sanitize_filename_blocks_traversal_and_adds_ext() -> None:
    assert sanitize_filename("../../evil/sig") == "sig.png"
    assert sanitize_filename("") == "signature.png"
    assert sanitize_filename("my.PNG") == "my.PNG"


def test_resolve_output_path_timestamp_and_collision(tmp_path: Path) -> None:
    fixed_dt = datetime(2026, 12, 21, 10, 30, 0)
    first = resolve_output_path(tmp_path, filename_mode="timestamp", now=fixed_dt)
    assert first.name == "signature_20261221_103000.png"
    first.write_bytes(b"png")
    second = resolve_output_path(tmp_path, filename_mode="timestamp", now=fixed_dt)
    assert second.name == "signature_20261221_103000_2.png"


def test_resolve_output_path_fixed(tmp_path: Path) -> None:
    target = resolve_output_path(tmp_path, filename_mode="fixed", fixed_filename="../custom")
    assert target == tmp_path / "custom.png"


def test_save_signature_and_preview(tmp_path: Path) -> None:
    result = save_signature_png(
        _make_data_url(),
        output_dir=tmp_path / "nested",
        filename_mode="fixed",
        fixed_filename="sig.png",
    )
    assert result.path.is_file()
    assert result.preview_data_url.startswith(PNG_DATA_URL_PREFIX)
    pv_b64 = make_preview_png_base64(result.path)
    pv_img = Image.open(io.BytesIO(base64.b64decode(pv_b64)))
    assert pv_img.format == "PNG"


def test_decode_rejects_oversized_pixel_dimensions(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(image_ops, "MAX_IMAGE_PIXELS", 1000)
    with pytest.raises(ValueError, match="safety limit"):
        decode_and_crop_signature(_make_data_url(size=(100, 100)))


def test_save_signature_leaves_no_tmp_files(tmp_path: Path) -> None:
    result = save_signature_png(
        _make_data_url(),
        output_dir=tmp_path,
        filename_mode="fixed",
        fixed_filename="sig.png",
    )
    assert result.path.is_file()
    assert list(tmp_path.glob("*.tmp")) == []


def test_qr_generators() -> None:
    url = "http://192.0.2.10:8765/1234"
    qr_b64 = make_qr_png_base64(url)
    qr_img = Image.open(io.BytesIO(base64.b64decode(qr_b64)))
    assert qr_img.format == "PNG"
    assert qr_img.width > 50

    term_qr = make_qr_terminal(url)
    assert len(term_qr.strip()) > 0
