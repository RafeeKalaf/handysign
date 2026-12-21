#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_DIR="$REPO_DIR/.venv"
BIN_DIR="$HOME/.local/bin"
APPS_DIR="$HOME/.local/share/applications"
ICON_PATH="$REPO_DIR/handysign/assets/icon.png"

# Pick a system Python that has tkinter installed.
PYTHON_BIN=""
for candidate in /usr/bin/python3.12 /usr/bin/python3 python3; do
  if command -v "$candidate" >/dev/null 2>&1; then
    if "$candidate" -c "import tkinter" >/dev/null 2>&1; then
      PYTHON_BIN="$(command -v "$candidate")"
      break
    fi
  fi
done

if [[ -z "$PYTHON_BIN" ]]; then
  echo "Error: python3 with tkinter support was not found." >&2
  echo "Install it on Ubuntu with: sudo apt install python3-tk" >&2
  exit 1
fi

echo "Using Python: $PYTHON_BIN"

if command -v uv >/dev/null 2>&1; then
  if [[ ! -d "$VENV_DIR" ]]; then
    uv venv --python "$PYTHON_BIN" "$VENV_DIR"
  fi
  uv pip install --python "$VENV_DIR/bin/python" -e "$REPO_DIR[dev]"
else
  if [[ ! -d "$VENV_DIR" ]]; then
    "$PYTHON_BIN" -m venv "$VENV_DIR"
  fi
  "$VENV_DIR/bin/pip" install --upgrade pip
  "$VENV_DIR/bin/pip" install -e "$REPO_DIR[dev]"
fi

mkdir -p "$BIN_DIR" "$APPS_DIR"
ln -sfn "$VENV_DIR/bin/handysign" "$BIN_DIR/handysign"

DESKTOP_FILE="$APPS_DIR/handysign.desktop"
cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=HandySign
Comment=Sign on your phone and save transparent PNGs locally
Exec=$BIN_DIR/handysign
Icon=$ICON_PATH
Terminal=false
Categories=Utility;Office;
StartupWMClass=handysign
EOF

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$APPS_DIR" >/dev/null 2>&1 || true
fi

echo ""
echo "Installed HandySign:"
echo "  Command:  $BIN_DIR/handysign"
echo "  Launcher: $DESKTOP_FILE"
