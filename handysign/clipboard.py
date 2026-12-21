"""Cross-platform image clipboard helpers."""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image


def _copy_windows(png_path: Path) -> tuple[bool, str]:
    if sys.platform != "win32":
        return False, "Windows clipboard is only available on Windows."

    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.EmptyClipboard.argtypes = []
    user32.EmptyClipboard.restype = wintypes.BOOL
    user32.CloseClipboard.argtypes = []
    user32.CloseClipboard.restype = wintypes.BOOL
    user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
    user32.RegisterClipboardFormatW.restype = wintypes.UINT
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.SetClipboardData.restype = wintypes.HANDLE

    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = wintypes.LPVOID
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.restype = wintypes.BOOL
    kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalFree.restype = wintypes.HGLOBAL

    gmem_moveable = 0x0002
    cf_dib = 8

    png_bytes = png_path.read_bytes()
    with Image.open(io.BytesIO(png_bytes)).convert("RGBA") as rgba:
        bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        rgb = Image.alpha_composite(bg, rgba).convert("RGB")
        bmp_buf = io.BytesIO()
        rgb.save(bmp_buf, format="BMP")
        # CF_DIB expects BMP data without the 14-byte BITMAPFILEHEADER.
        dib_bytes = bmp_buf.getvalue()[14:]

    def set_bytes(fmt: int, data: bytes) -> bool:
        hmem = kernel32.GlobalAlloc(gmem_moveable, len(data))
        if not hmem:
            return False
        ptr = kernel32.GlobalLock(hmem)
        if not ptr:
            kernel32.GlobalFree(hmem)
            return False
        try:
            ctypes.memmove(ptr, data, len(data))
        finally:
            kernel32.GlobalUnlock(hmem)
        if not user32.SetClipboardData(fmt, hmem):
            kernel32.GlobalFree(hmem)
            return False
        return True

    if not user32.OpenClipboard(None):
        return False, "Could not open the Windows clipboard."
    try:
        user32.EmptyClipboard()
        png_fmt = user32.RegisterClipboardFormatW("PNG")
        ok_png = bool(png_fmt) and set_bytes(png_fmt, png_bytes)
        ok_dib = set_bytes(cf_dib, dib_bytes)
        if ok_png or ok_dib:
            return True, "Copied to clipboard."
        return False, "Failed to write image data to the clipboard."
    finally:
        user32.CloseClipboard()


def _copy_linux(png_path: Path) -> tuple[bool, str]:
    png_bytes = png_path.read_bytes()

    if os.environ.get("WAYLAND_DISPLAY") and shutil.which("wl-copy"):
        try:
            res = subprocess.run(
                ["wl-copy", "--type", "image/png"],
                input=png_bytes,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
            )
            if res.returncode == 0:
                return True, "Copied to clipboard."
        except (OSError, subprocess.SubprocessError):
            pass

    if shutil.which("xclip"):
        try:
            res = subprocess.run(
                ["xclip", "-selection", "clipboard", "-t", "image/png", "-i", str(png_path)],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
            )
            if res.returncode == 0:
                return True, "Copied to clipboard."
        except (OSError, subprocess.SubprocessError):
            pass

    # Fallback using system Python's GTK3 bindings (preinstalled on Ubuntu desktop).
    sys_python = Path("/usr/bin/python3")
    if sys_python.is_file():
        script = (
            "import sys, gi\n"
            "gi.require_version('Gtk', '3.0')\n"
            "from gi.repository import Gtk, Gdk, GdkPixbuf\n"
            "pb = GdkPixbuf.Pixbuf.new_from_file(sys.argv[1])\n"
            "cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)\n"
            "cb.set_image(pb)\n"
            "cb.store()\n"
            "Gtk.main_iteration_do(False)\n"
        )
        try:
            res = subprocess.run(
                [str(sys_python), "-c", script, str(png_path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                timeout=5,
            )
            if res.returncode == 0:
                return True, "Copied to clipboard."
        except (OSError, subprocess.SubprocessError):
            pass

    return False, "Clipboard copy unavailable (install xclip or wl-clipboard)."


def _copy_macos(png_path: Path) -> tuple[bool, str]:
    escaped = str(png_path).replace("\\", "\\\\").replace('"', '\\"')
    script = f'set the clipboard to (read (POSIX file "{escaped}") as «class PNGf»)'
    res = subprocess.run(
        ["osascript", "-e", script],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        timeout=5,
    )
    if res.returncode == 0:
        return True, "Copied to clipboard."
    return False, "Failed to copy image to the macOS clipboard."


def copy_image_to_clipboard(png_path: Path) -> tuple[bool, str]:
    """Copy a PNG file to the OS clipboard as an image. Returns (success, message)."""
    png_path = Path(png_path)
    if not png_path.is_file():
        return False, f"Image file not found: {png_path}"
    try:
        if sys.platform == "win32":
            return _copy_windows(png_path)
        if sys.platform.startswith("linux"):
            return _copy_linux(png_path)
        if sys.platform == "darwin":
            return _copy_macos(png_path)
        return False, f"Clipboard copy is not supported on {sys.platform}."
    except Exception as exc:
        return False, f"Clipboard error: {exc}"
