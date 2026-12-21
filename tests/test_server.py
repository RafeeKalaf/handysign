from __future__ import annotations

import base64
import http.client
import io
import json
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from handysign.image_ops import PNG_DATA_URL_PREFIX, SaveResult
from handysign.server import SignatureServer, validate_pin


def _sample_data_url(draw_line: bool = True) -> str:
    img = Image.new("RGBA", (320, 160), (0, 0, 0, 0))
    if draw_line:
        ImageDraw.Draw(img).line((40, 60, 200, 100), fill=(20, 38, 64, 255), width=5)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return PNG_DATA_URL_PREFIX + base64.b64encode(buf.getvalue()).decode("ascii")


def _request(
    port: int,
    method: str,
    path: str,
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.request(method, path, body=body, headers=headers or {})
        resp = conn.getresponse()
        return resp.status, resp.read(), resp.headers
    finally:
        conn.close()


def test_validate_pin() -> None:
    assert validate_pin("4321") == "4321"
    assert validate_pin("  my_pin-01  ") == "my_pin-01"
    for bad in ("123", 'ab"cd', "ab/cd", "ab?cd", "ab cd", "a" * 33):
        with pytest.raises(ValueError, match="PIN"):
            validate_pin(bad)


def test_server_routes_upload_and_pin_regeneration(tmp_path: Path) -> None:
    saved_events: list[SaveResult] = []
    server = SignatureServer(
        output_dir=tmp_path,
        filename_mode="fixed",
        fixed_filename="test_sig.png",
        pin="4321",
        on_saved=saved_events.append,
    )
    port = server.start(exact_port=0)
    try:
        status, body, headers = _request(port, "GET", "/4321")
        assert status == 200
        assert b"HandySign" in body
        assert b'const SAVE_URL = "/4321/save";' in body
        assert headers.get("X-Content-Type-Options") == "nosniff"
        assert headers.get("X-Frame-Options") == "DENY"
        assert headers.get("Referrer-Policy") == "no-referrer"
        assert "default-src 'none'" in (headers.get("Content-Security-Policy") or "")

        assert _request(port, "GET", "/9999")[0] == 403
        assert _request(port, "GET", "/favicon.ico")[0] == 204
        assert _request(port, "GET", "/health")[0] == 200
        assert _request(port, "POST", "/9999/save", b"{}")[0] == 403

        # Non-dict JSON returns 400
        for raw_json in (b"[]", b"null"):
            status, _, _ = _request(
                port, "POST", "/4321/save", raw_json, {"Content-Type": "application/json"}
            )
            assert status == 400

        # Empty canvas returns 400
        empty_payload = json.dumps({"image": _sample_data_url(draw_line=False)}).encode("utf-8")
        status, _, _ = _request(
            port, "POST", "/4321/save", empty_payload, {"Content-Type": "application/json"}
        )
        assert status == 400

        # Valid signature saves PNG and triggers callback
        payload = json.dumps({"image": _sample_data_url(draw_line=True)}).encode("utf-8")
        status, resp_bytes, _ = _request(
            port, "POST", "/4321/save", payload, {"Content-Type": "application/json"}
        )
        assert status == 200
        resp = json.loads(resp_bytes.decode("utf-8"))
        assert resp["ok"] is True
        assert resp["filename"] == "test_sig.png"
        assert (tmp_path / "test_sig.png").is_file()
        assert len(saved_events) == 1

        # Oversized Content-Length returns 413
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            conn.putrequest("POST", "/4321/save")
            conn.putheader("Content-Length", str(20 * 1024 * 1024))
            conn.endheaders()
            assert conn.getresponse().status == 413
        finally:
            conn.close()

        # Regenerated PIN invalidates old PIN
        new_pin = server.regenerate_pin()
        assert _request(port, "GET", f"/{new_pin}")[0] == 200
        if new_pin != "4321":
            assert _request(port, "GET", "/4321")[0] == 403
    finally:
        server.stop()


def test_server_rate_limits_invalid_pin_attempts(tmp_path: Path) -> None:
    server = SignatureServer(output_dir=tmp_path, pin="4321")
    port = server.start(exact_port=0)
    try:
        statuses = [_request(port, "GET", "/0000")[0] for _ in range(14)]
        assert all(code == 403 for code in statuses)

        status, _, headers = _request(port, "GET", "/0000")
        assert status == 429
        assert headers.get("Retry-After") == "60"

        # Subsequent requests from the same IP remain blocked during the window.
        assert _request(port, "GET", "/4321")[0] == 429
    finally:
        server.stop()
