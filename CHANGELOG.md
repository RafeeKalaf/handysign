# Changelog

All notable changes to this project will be documented in this file.

## 1.0.0 - 2026-12-21

- Initial release.
- On-demand local HTTP server with per-session PIN validation, constant-time comparison, per-IP rate limiting, strict HTTP security headers (`CSP`, `nosniff`, `DENY`, `no-referrer`), and direct port binding.
- Mobile touch canvas with automatic DE/EN language, natural fountain-pen ink (pressure/velocity width), undo/redo, offscreen cache, and aspect-ratio-preserving rotation.
- Transparent PNG export with decompression-bomb protection, automatic alpha-channel cropping, padding, single-pass encoding, and atomic file writes.
- Tkinter desktop app with live QR code, network selector + refresh, editable fixed filename, preview with **Copy PNG** button, and non-destructive CLI overrides (`--pin`, `--once`).
- Headless CLI mode with terminal QR code and script-friendly `--stdout` path output.
- Image clipboard support on Ubuntu (`wl-copy`, `xclip`, GTK3 fallback with non-blocking stdio), Windows (`PNG` + `CF_DIB`), and macOS (`osascript`).
- Ubuntu installer/uninstaller scripts and Windows standalone PyInstaller build script & release workflow with SHA256 checksums.
