# HandySign

Draw a handwritten signature on your phone and save it directly to your computer as a cropped, transparent PNG — 100% locally over Wi-Fi, with no cloud service and no mobile app.

[![CI](https://github.com/RafeeKalaf/handysign/actions/workflows/ci.yml/badge.svg)](https://github.com/RafeeKalaf/handysign/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/RafeeKalaf/handysign)](https://github.com/RafeeKalaf/handysign/releases)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
![Platforms](https://img.shields.io/badge/platform-Linux%20%7C%20Windows%20%7C%20macOS-lightgrey.svg)

<!-- Tip: Add a side-by-side desktop + phone screenshot or demo GIF here, e.g.:
![HandySign demo](docs/demo.gif)
-->

## How It Works

1. **Start HandySign** on your computer — a local QR code appears immediately.
2. **Scan with your phone camera** — the mobile signing pad opens right in Safari or Chrome (auto DE/EN).
3. **Sign and tap Save PNG** — the cropped transparent PNG lands in your chosen folder and optionally in your clipboard.

## Features

- **Natural fountain-pen ink:** Stylus pressure (`PointerEvent.pressure`) and speed-smoothed variable stroke width.
- **Mobile-first canvas:** Tuned for iOS Safari and Android Chrome, with 3 ink colors, 3 stroke widths, undo/redo/clear, offscreen rendering cache, and rotation that preserves the signature's aspect ratio.
- **Auto DE/EN language:** Automatically matches your phone browser's language.
- **Automatic alpha-channel crop:** Tightly trims transparent margins with clean padding and writes files atomically.
- **Timestamped or fixed filenames:** Save as `signature_YYYYMMDD_HHMMSS.png` or overwrite a custom editable filename.
- **System clipboard support:** Automatically copies saved PNGs (Ubuntu `wl-copy` / `xclip` / GTK3, Windows `PNG` + `CF_DIB`, macOS `osascript`), plus a **Copy PNG** button to re-copy anytime.
- **Flexible networking:** Switch between detected interfaces (Wi-Fi/LAN, Tailscale) and refresh without restarting.
- **Headless CLI & scripting:** Terminal QR code mode with `--once` and `--stdout` (prints only the saved file path).

## Privacy & Security

- **100% local:** Nothing leaves your network. No cloud, no account, no telemetry.
- **On-demand lifecycle:** The server runs only while the window or CLI process is open.
- **Session PIN & rate limiting:** Each session generates a random 4-digit PIN (or uses a validated custom `--pin`), verified with constant-time comparison and per-IP rate limiting (`429` after repeated invalid attempts).
- **Hardened server & image decoding:** Security headers (`CSP`, `nosniff`, `DENY`, `no-referrer`), upload byte/pixel limits, and atomic file writes.

See [SECURITY.md](SECURITY.md) for the full threat model and reporting instructions.

## Install on Ubuntu

Requires Python 3.10+ with `tkinter` (and `uv` if available; falls back to `python3 -m venv`).

```bash
git clone https://github.com/RafeeKalaf/handysign.git
cd handysign
./scripts/install_ubuntu.sh
```

This creates a local `.venv`, links `~/.local/bin/handysign`, and adds a desktop launcher for your application menu. To remove the launcher and symlink later:

```bash
./scripts/uninstall_ubuntu.sh
```

## Windows (no Python required)

Download `HandySign.exe` (and optional `HandySign.exe.sha256` checksum) from the [Releases](https://github.com/RafeeKalaf/handysign/releases) page (or from the **Build Windows Executable** GitHub Actions workflow artifact) and run it directly.

Verify the checksum in PowerShell (optional):

```powershell
Get-FileHash .\HandySign.exe -Algorithm SHA256
Get-Content .\HandySign.exe.sha256
```

To build the executable locally on Windows instead:

```powershell
.\scripts\build_windows.ps1
```

The output file is written to `dist\HandySign.exe`.

## Usage

Start the desktop app from your application menu or run:

```bash
handysign
```

### CLI options

```text
handysign [options]

  --headless         Run in the terminal with a QR code instead of the GUI
  -d, --dir PATH     Output directory for saved PNG files
  -f, --filename     Fixed output filename (switches to fixed mode)
  -p, --port PORT    Preferred starting port (default: 8765)
  --pin PIN          Custom PIN (4-32 chars: letters, digits, '-' or '_')
  --once             Stop after saving the first signature
  --stdout           Print only the saved PNG path to stdout in headless mode
  --no-clipboard     Do not copy the saved PNG to the clipboard
  -v, --version      Show version and exit
  --debug            Show full tracebacks on unexpected errors
```

One-off CLI flags override settings for the current session without overwriting your saved GUI defaults.

Examples:

```bash
# Open the GUI writing into the current directory
handysign --dir .

# Terminal-only mode, save one file as sig.png, and exit
handysign --headless --dir . --filename sig.png --once

# Capture the saved file path in a shell script
SIG_PATH="$(handysign --headless --once --stdout)"
```

## Troubleshooting

- **Phone cannot reach the server:** Ensure both devices are on the same Wi-Fi/LAN or connected over Tailscale. Guest Wi-Fi networks often enable *client isolation*, blocking phone-to-PC traffic.
- **Multiple network interfaces (e.g. Wi-Fi & Tailscale):** Use the **Network** dropdown and **Refresh** button in the GUI to pick the reachable address.
- **Windows Firewall / SmartScreen:** Allow access on **Private networks** when prompted. Because `HandySign.exe` is not commercially code-signed, SmartScreen may show an "Unknown publisher" warning on first launch.
- **Ubuntu firewall (`ufw`):** Allow the local port if `ufw` is active: `sudo ufw allow 8765/tcp`.
- **Missing `tkinter` on Ubuntu:** Install it with `sudo apt install python3-tk`.

## Development

```bash
uv pip install -e ".[dev]"
ruff check .
ruff format --check .
mypy handysign
pytest -v --cov=handysign --cov-report=term-missing
```

Configuration is stored locally at:

- Linux / macOS: `~/.config/handysign/config.json` (respects `XDG_CONFIG_HOME`)
- Windows: `%APPDATA%\HandySign\config.json`

## License

[MIT](LICENSE) © 2026 RafeeKalaf
