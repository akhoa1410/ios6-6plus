#!/usr/bin/env bash
# ==============================================================================
# ios6-6plus-gui.sh — Native GTK3 + VTE Desktop GUI Launcher for ios6-6plus
# Uses Linux Mint/Ubuntu system python3 (PyGObject Gtk 3.0 + Vte 2.91).
# ==============================================================================
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

SYS_PY="/usr/bin/python3"
[ -x "$SYS_PY" ] || SYS_PY="$(command -v python3)"

if ! "$SYS_PY" -c 'import gi; gi.require_version("Gtk","3.0"); gi.require_version("Vte","2.91"); from gi.repository import Gtk, Vte' 2>/dev/null; then
    echo "[ERROR] Missing GTK3 / VTE Python bindings (python3-gi, gir1.2-gtk-3.0, gir1.2-vte-2.91)." >&2
    echo "        Install with: sudo apt install -y python3-gi gir1.2-gtk-3.0 gir1.2-vte-2.91" >&2
    exit 1
fi

exec "$SYS_PY" -m gui.app "$@"
