#!/usr/bin/env bash
# ==============================================================================
# ios6-6plus-gui.sh — Native GTK3 + VTE Desktop GUI Launcher for ios6-6plus
# Works both from terminal (./ios6-6plus-gui.sh) and by double-clicking
# iOS6-6Plus-Toolkit.desktop inside the project folder (no terminal needed).
# ==============================================================================
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"

SYS_PY="/usr/bin/python3"
[ -x "$SYS_PY" ] || SYS_PY="$(command -v python3)"

notify_err() {
    local msg="$1"
    printf '[ERROR] %s\n' "$msg" >&2
    if command -v zenity >/dev/null 2>&1; then
        zenity --error --title="ios6-6plus Toolkit" --text="$msg" 2>/dev/null || true
    elif command -v notify-send >/dev/null 2>&1; then
        notify-send -u critical "ios6-6plus Toolkit" "$msg" 2>/dev/null || true
    fi
}

if ! "$SYS_PY" -c 'import gi; gi.require_version("Gdk","3.0"); gi.require_version("Gtk","3.0"); gi.require_version("Vte","2.91"); from gi.repository import Gdk, Gtk, Vte' 2>/dev/null; then
    notify_err "Missing GTK3 / VTE Python bindings. Install with:\nsudo apt install -y python3-gi gir1.2-gtk-3.0 gir1.2-vte-2.91"
    exit 1
fi

# When launched via mouse click (no TTY), record any unexpected crash to logs/gui_launch.log
if [ ! -t 1 ] && [ ! -t 2 ]; then
    mkdir -p "$ROOT/logs"
    exec "$SYS_PY" -m gui.app "$@" >>"$ROOT/logs/gui_launch.log" 2>&1
else
    exec "$SYS_PY" -m gui.app "$@"
fi
