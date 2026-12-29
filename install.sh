#!/usr/bin/env bash
# Tasmee3 (سمّع) — one-command installer for Linux and macOS.
#
# Usage:
#   From a cloned repository:  ./install.sh
#   Directly from GitHub:      curl -fsSL https://raw.githubusercontent.com/mobadawyx4/tasmee3-quran/main/install.sh | bash
#
# What it does (safe to re-run):
#   1. Finds Python 3.11+ (set TASMEE3_PYTHON=/path/to/python to override).
#   2. Creates an isolated virtual environment in ~/.local/share/tasmee3/venv.
#   3. Installs Tasmee3 and its dependencies.
#   4. Downloads + SHA-256 verifies the offline speech model (with progress).
#   5. Installs a `tasmee3` command, an app launcher (`tasmee3-desktop`), icons in
#      ~/.local/share/icons/hicolor, a Mint menu entry «سمّع (Tasmee3)», and a
#      trusted desktop shortcut named «سمّع».

set -euo pipefail

REPO_URL="https://github.com/mobadawyx4/tasmee3-quran"
ARCHIVE_URL="${REPO_URL}/archive/refs/heads/main.tar.gz"
INSTALL_DIR="${TASMEE3_INSTALL_DIR:-$HOME/.local/share/tasmee3}"
BIN_DIR="$HOME/.local/bin"
LAUNCHER="$BIN_DIR/tasmee3"

say() { printf '\033[1;33m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;31mWarning:\033[0m %s\n' "$*" >&2; }

TMP_DIR=""
cleanup() {
  if [ -n "$TMP_DIR" ] && [ -d "$TMP_DIR" ]; then
    rm -rf "$TMP_DIR"
  fi
}
trap cleanup EXIT

find_python() {
  local candidates=()
  if [ -n "${TASMEE3_PYTHON:-}" ]; then
    candidates+=("$TASMEE3_PYTHON")
  fi
  candidates+=(python3.13 python3.12 python3.11 python3 python)
  local candidate
  for candidate in "${candidates[@]}"; do
    if command -v "$candidate" >/dev/null 2>&1; then
      if "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; then
        command -v "$candidate"
        return 0
      fi
    fi
  done
  return 1
}

PYTHON_BIN="$(find_python || true)"
if [ -z "$PYTHON_BIN" ]; then
  cat >&2 <<'EOF'
Error: Python 3.11 or newer was not found.

Please install Python 3.11+ and re-run this installer:
  • Ubuntu/Debian:  sudo apt update && sudo apt install python3 python3-venv python3-pip
  • Fedora:         sudo dnf install python3 python3-pip
  • macOS (Homebrew): brew install python@3.12
  • Or download from: https://www.python.org/downloads/

Then re-run:
  curl -fsSL https://raw.githubusercontent.com/mobadawyx4/tasmee3-quran/main/install.sh | bash
EOF
  exit 1
fi
say "Using Python: $("$PYTHON_BIN" --version 2>&1) ($PYTHON_BIN)"

# Locate local source checkout when run from a clone; otherwise download source.
SOURCE_DIR=""
if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  if [ -f "$SCRIPT_DIR/pyproject.toml" ] && [ -d "$SCRIPT_DIR/tasmee3" ]; then
    SOURCE_DIR="$SCRIPT_DIR"
  fi
fi

if [ -z "$SOURCE_DIR" ]; then
  TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/tasmee3-install.XXXXXX")"
  say "Downloading Tasmee3 source from GitHub..."
  if command -v curl >/dev/null 2>&1; then
    curl -fsSL "$ARCHIVE_URL" -o "$TMP_DIR/tasmee3.tar.gz"
  elif command -v wget >/dev/null 2>&1; then
    wget -qO "$TMP_DIR/tasmee3.tar.gz" "$ARCHIVE_URL"
  else
    echo "Error: curl or wget is required to download Tasmee3." >&2
    exit 1
  fi
  tar -xzf "$TMP_DIR/tasmee3.tar.gz" -C "$TMP_DIR"
  SOURCE_DIR="$TMP_DIR/tasmee3-quran-main"
  if [ ! -d "$SOURCE_DIR" ]; then
    SOURCE_DIR="$(find "$TMP_DIR" -maxdepth 1 -mindepth 1 -type d | head -n 1)"
  fi
fi

say "Installing Tasmee3 into $INSTALL_DIR ..."
mkdir -p "$INSTALL_DIR" "$BIN_DIR"

VENV_DIR="$INSTALL_DIR/venv"
VENV_PY="$VENV_DIR/bin/python"
if [ ! -x "$VENV_PY" ]; then
  say "Creating virtual environment..."
  "$PYTHON_BIN" -m venv "$VENV_DIR"
fi

say "Installing dependencies (first run may take a minute)..."
"$VENV_PY" -m pip install --disable-pip-version-check --upgrade "$SOURCE_DIR"

say "Downloading and verifying the offline Quran speech model (~78 MiB)..."
"$VENV_PY" -m tasmee3 --download-model

# Resolve bundled brand icons from the source checkout (or installed package).
BRAND_DIR="$SOURCE_DIR/tasmee3/static/brand"
if [ ! -f "$BRAND_DIR/favicon-512.png" ]; then
  BRAND_DIR="$("$VENV_PY" -c 'from pathlib import Path; import tasmee3; print(Path(tasmee3.__file__).parent / "static" / "brand")')"
fi
ICON_PNG="$INSTALL_DIR/icon.png"
cp "$BRAND_DIR/favicon-512.png" "$ICON_PNG"

# `tasmee3` command wrapper (foreground server, used by CLI/pipx users).
cat > "$LAUNCHER" <<EOF
#!/usr/bin/env bash
exec "$VENV_PY" -m tasmee3 "\$@"
EOF
chmod +x "$LAUNCHER"

# Desktop app launcher: starts/reuses the local server, then opens the app window.
DESKTOP_LAUNCHER="$INSTALL_DIR/tasmee3-desktop"
cp "$SOURCE_DIR/packaging/linux/tasmee3-desktop" "$DESKTOP_LAUNCHER"
chmod +x "$DESKTOP_LAUNCHER"
ln -sfn "$DESKTOP_LAUNCHER" "$BIN_DIR/tasmee3-desktop"

OS_NAME="$(uname -s 2>/dev/null || echo unknown)"
XDG_DATA_HOME_DIR="${XDG_DATA_HOME:-$HOME/.local/share}"
if [ "$OS_NAME" = "Darwin" ]; then
  APP_DIR="$HOME/Applications/سمّع.app"
  mkdir -p "$APP_DIR/Contents/MacOS"
  cat > "$APP_DIR/Contents/MacOS/سمّع" <<EOF
#!/usr/bin/env bash
exec "$DESKTOP_LAUNCHER" "\$@"
EOF
  chmod +x "$APP_DIR/Contents/MacOS/سمّع"
  mkdir -p "$APP_DIR/Contents/Resources"
  ICNS_NAME=""
  if command -v sips >/dev/null 2>&1 && command -v iconutil >/dev/null 2>&1; then
    ICONSET="$TMP_DIR/AppIcon.iconset"
    if [ -z "$TMP_DIR" ]; then
      TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/tasmee3-iconset.XXXXXX")"
      ICONSET="$TMP_DIR/AppIcon.iconset"
    fi
    rm -rf "$ICONSET"
    mkdir -p "$ICONSET"
    for size in 16 32 128 256 512; do
      sips -z "$size" "$size" "$ICON_PNG" --out "$ICONSET/icon_${size}x${size}.png" >/dev/null 2>&1 || true
      double=$((size * 2))
      sips -z "$double" "$double" "$ICON_PNG" --out "$ICONSET/icon_${size}x${size}@2x.png" >/dev/null 2>&1 || true
    done
    if iconutil -c icns "$ICONSET" -o "$APP_DIR/Contents/Resources/AppIcon.icns" >/dev/null 2>&1; then
      ICNS_NAME="<key>CFBundleIconFile</key><string>AppIcon</string>"
    fi
  fi
  cat > "$APP_DIR/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>سمّع</string>
  <key>CFBundleDisplayName</key><string>سمّع</string>
  <key>CFBundleExecutable</key><string>سمّع</string>
  <key>CFBundleIdentifier</key><string>com.mobadawyx4.tasmee3</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleVersion</key><string>0.1.0</string>
  <key>LSMinimumSystemVersion</key><string>11.0</string>
  ${ICNS_NAME}
</dict>
</plist>
EOF
  DESKTOP_DIR="${TASMEE3_DESKTOP_DIR:-$HOME/Desktop}"
  mkdir -p "$DESKTOP_DIR"
  rm -rf "$DESKTOP_DIR/سمّع.app"
  ln -s "$APP_DIR" "$DESKTOP_DIR/سمّع.app"
  say "Installed app launcher: $APP_DIR (and $DESKTOP_DIR/سمّع.app)"
else
  # Install the brown/gold app icon into the hicolor theme at all sizes.
  ICON_THEME_DIR="$XDG_DATA_HOME_DIR/icons/hicolor"
  for size in 16 32 48 64 128 192 512; do
    src="$BRAND_DIR/favicon-${size}.png"
    if [ -f "$src" ]; then
      dst_dir="$ICON_THEME_DIR/${size}x${size}/apps"
      mkdir -p "$dst_dir"
      cp "$src" "$dst_dir/tasmee3.png"
      chmod 644 "$dst_dir/tasmee3.png"
    fi
  done
  if command -v gtk-update-icon-cache >/dev/null 2>&1 && [ -f "$ICON_THEME_DIR/index.theme" ]; then
    gtk-update-icon-cache -f -t "$ICON_THEME_DIR" >/dev/null 2>&1 || true
  elif command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -f -t --ignore-theme-index "$ICON_THEME_DIR" >/dev/null 2>&1 || true
  fi

  DESKTOP_ENTRY="$INSTALL_DIR/tasmee3.desktop"
  cat > "$DESKTOP_ENTRY" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=سمّع (Tasmee3)
Name[ar]=سمّع (Tasmee3)
GenericName=Quran Recitation Checker
GenericName[ar]=مصحف التسميع الشخصي
Comment=Offline Quran recitation checker — recite from memory, get word-by-word correction, plus adhkar and Quran daily wird
Comment[ar]=مصحف التسميع الشخصي — مدقق تلاوة القرآن الكريم دون إنترنت
Exec="$BIN_DIR/tasmee3-desktop"
Icon=tasmee3
Terminal=false
Categories=Education;
Keywords=Quran;Tasmee3;Hifz;Memorization;Adhkar;سمّع;قرآن;أذكار;
StartupNotify=true
StartupWMClass=Tasmee3
Actions=Stop;

[Desktop Action Stop]
Name=إيقاف Tasmee3 (Stop)
Exec="$BIN_DIR/tasmee3-desktop" --stop
EOF
  chmod 755 "$DESKTOP_ENTRY"

  APPS_DIR="$XDG_DATA_HOME_DIR/applications"
  mkdir -p "$APPS_DIR"
  cp "$DESKTOP_ENTRY" "$APPS_DIR/tasmee3.desktop"
  chmod 755 "$APPS_DIR/tasmee3.desktop"
  if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APPS_DIR" >/dev/null 2>&1 || true
  fi

  # Trusted desktop shortcut named «سمّع» (executable + GIO trusted metadata).
  DESKTOP_DIR="${TASMEE3_DESKTOP_DIR:-}"
  if [ -z "$DESKTOP_DIR" ] && command -v xdg-user-dir >/dev/null 2>&1; then
    DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || true)"
  fi
  if [ -z "$DESKTOP_DIR" ]; then
    DESKTOP_DIR="$HOME/Desktop"
  fi
  mkdir -p "$DESKTOP_DIR"
  SHORTCUT="$DESKTOP_DIR/سمّع.desktop"
  cp "$DESKTOP_ENTRY" "$SHORTCUT"
  chmod 755 "$SHORTCUT"
  if command -v gio >/dev/null 2>&1; then
    gio set "$SHORTCUT" metadata::trusted true >/dev/null 2>&1 || true
  fi
  say "Installed app menu entry: $APPS_DIR/tasmee3.desktop (سمّع (Tasmee3))"
  say "Installed trusted desktop shortcut: $SHORTCUT"
fi

say "Done! Tasmee3 is installed."
echo
echo "  Open from the Mint menu/desktop:  سمّع (Tasmee3)"
echo "  Or from a terminal:               tasmee3-desktop"
echo "  Stop the app/server cleanly:      tasmee3-desktop --stop"
echo "  App URL:                          http://127.0.0.1:8765"
if [[ ":$PATH:" != *":$BIN_DIR:"* ]]; then
  echo
  warn "$BIN_DIR is not on your PATH."
  echo "  Add this line to ~/.bashrc or ~/.zshrc to run 'tasmee3' anywhere:"
  echo "    export PATH=\"\$HOME/.local/bin:\$PATH\""
fi
