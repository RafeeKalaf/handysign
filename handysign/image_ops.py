"""Signature image processing and QR code helpers."""

from __future__ import annotations

import base64
import binascii
import io
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import segno
from PIL import Image, UnidentifiedImageError

PNG_DATA_URL_PREFIX = "data:image/png;base64,"
MAX_PAYLOAD_BYTES = 6 * 1024 * 1024
MAX_IMAGE_PIXELS = 25_000_000


@dataclass(frozen=True)
class SaveResult:
    path: Path
    width: int
    height: int
    preview_data_url: str


def decode_and_crop_signature(data_url: str, padding: int = 16) -> Image.Image:
    """Decode a PNG data URL and crop tightly around non-transparent pixels."""
    if not isinstance(data_url, str) or not data_url.startswith(PNG_DATA_URL_PREFIX):
        raise ValueError("Invalid image format; expected a PNG data URL.")

    encoded = data_url[len(PNG_DATA_URL_PREFIX) :]
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("Invalid base64 image data.") from exc

    if len(raw) > MAX_PAYLOAD_BYTES:
        raise ValueError("Image payload exceeds the 6 MB limit.")

    try:
        with Image.open(io.BytesIO(raw)) as raw_img:
            if raw_img.width * raw_img.height > MAX_IMAGE_PIXELS:
                raise ValueError("Image dimensions exceed safety limit.")
            img = raw_img.convert("RGBA")
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
        raise ValueError("Uploaded data is not a valid PNG image.") from exc

    bbox = img.getchannel("A").getbbox()
    if bbox is None:
        raise ValueError("Signature canvas is empty.")

    left = max(0, bbox[0] - padding)
    top = max(0, bbox[1] - padding)
    right = min(img.width, bbox[2] + padding)
    bottom = min(img.height, bbox[3] + padding)
    return img.crop((left, top, right, bottom))


def sanitize_filename(name: str, default: str = "signature.png") -> str:
    cleaned = Path(name.strip()).name if name and name.strip() else default
    if cleaned in ("", ".", ".."):
        cleaned = default
    if not cleaned.lower().endswith(".png"):
        cleaned = f"{cleaned}.png"
    return cleaned


def resolve_output_path(
    output_dir: Path,
    filename_mode: str = "timestamp",
    fixed_filename: str = "signature.png",
    now: datetime | None = None,
) -> Path:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if filename_mode == "fixed":
        return output_dir / sanitize_filename(fixed_filename)

    ts = (now or datetime.now()).strftime("%Y%m%d_%H%M%S")
    candidate = output_dir / f"signature_{ts}.png"
    counter = 2
    while candidate.exists():
        candidate = output_dir / f"signature_{ts}_{counter}.png"
        counter += 1
    return candidate


def save_signature_png(
    data_url: str,
    output_dir: Path,
    filename_mode: str = "timestamp",
    fixed_filename: str = "signature.png",
    padding: int = 16,
) -> SaveResult:
    cropped = decode_and_crop_signature(data_url, padding=padding)
    target = resolve_output_path(
        output_dir, filename_mode=filename_mode, fixed_filename=fixed_filename
    )

    buf = io.BytesIO()
    cropped.save(buf, format="PNG", optimize=True)
    png_bytes = buf.getvalue()

    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=target.parent,
            prefix=".handysign_",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            tmp_path = Path(tmp.name)
            tmp.write(png_bytes)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp_path, target)
        tmp_path = None
    finally:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass

    preview_url = PNG_DATA_URL_PREFIX + base64.b64encode(png_bytes).decode("ascii")
    return SaveResult(
        path=target,
        width=cropped.width,
        height=cropped.height,
        preview_data_url=preview_url,
    )


def make_qr_png_base64(url: str, scale: int = 7, border: int = 2) -> str:
    """Return a base64-encoded PNG QR code suitable for tk.PhotoImage(data=...)."""
    qr = segno.make(url, error="m")
    buf = io.BytesIO()
    qr.save(buf, kind="png", scale=scale, border=border, dark="#0f172a", light="#ffffff")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def make_qr_terminal(url: str) -> str:
    """Return a compact Unicode QR code for terminal output."""
    qr = segno.make(url, error="m")
    buf = io.StringIO()
    qr.terminal(out=buf, compact=True)
    return buf.getvalue()


def make_preview_png_base64(path: Path, max_width: int = 380, max_height: int = 110) -> str:
    """Composite a transparent PNG on white and resize it for Tk preview display."""
    with Image.open(path).convert("RGBA") as src:
        bg = Image.new("RGBA", src.size, (255, 255, 255, 255))
        flat = Image.alpha_composite(bg, src).convert("RGB")
        flat.thumbnail((max_width, max_height), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        flat.save(buf, format="PNG", optimize=True)
        return base64.b64encode(buf.getvalue()).decode("ascii")
