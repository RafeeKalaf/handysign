#!/usr/bin/env bash
set -euo pipefail

rm -f "$HOME/.local/bin/handysign" "$HOME/.local/share/applications/handysign.desktop"

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$HOME/.local/share/applications" >/dev/null 2>&1 || true
fi

echo "Removed ~/.local/bin/handysign and ~/.local/share/applications/handysign.desktop."
echo "The source folder was left untouched."
