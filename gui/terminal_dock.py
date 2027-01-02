"""gui/terminal_dock.py — 3-tab embedded interactive VTE terminal dock (Main, usbmuxd, iproxy)."""
from __future__ import annotations

import datetime
import shutil
import subprocess
from pathlib import Path

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango, Vte  # noqa: E402

from gui.backend import ROOT  # noqa: E402


def _rgba(hex_str: str) -> Gdk.RGBA:
    c = Gdk.RGBA()
    c.parse(hex_str)
    return c


ANSI_PALETTE = [
    "#161b22", "#ff7b72", "#3fb950", "#d29922",
    "#58a6ff", "#bc8cff", "#39c5cf", "#b1bac4",
    "#6e7681", "#ffa198", "#56d364", "#e3b341",
    "#79c0ff", "#d2a8ff", "#56d4dd", "#f0f6fc",
]


def _feed(term: Vte.Terminal, text: str) -> None:
    data = text.encode("utf-8")
    try:
        term.feed_child(data)
    except TypeError:
        term.feed_child(text, len(data))


def _spawn_bash(term: Vte.Terminal, cwd: Path) -> None:
    argv = ["/bin/bash", "--login"]
    try:
        term.spawn_sync(
            Vte.PtyFlags.DEFAULT,
            str(cwd),
            argv,
            None,
            GLib.SpawnFlags.DEFAULT,
            None,
            None,
            None,
        )
    except (AttributeError, TypeError):
        term.spawn_async(
            Vte.PtyFlags.DEFAULT,
            str(cwd),
            argv,
            None,
            GLib.SpawnFlags.DEFAULT,
            None,
            -1,
            None,
            lambda *_: None,
        )


def _make_vte() -> Vte.Terminal:
    term = Vte.Terminal()
    term.set_scrollback_lines(10000)
    term.set_scroll_on_output(True)
    term.set_scroll_on_keystroke(True)
    term.set_font(Pango.FontDescription("Monospace 10"))
    term.set_colors(
        _rgba("#e6edf3"),
        _rgba("#0d1016"),
        [_rgba(h) for h in ANSI_PALETTE],
    )
    term.set_cursor_blink_mode(Vte.CursorBlinkMode.ON)
    term.set_audible_bell(False)
    return term


class TerminalDock(Gtk.Box):
    """Bottom resizable dock containing 3 independent interactive VTE terminals."""

    TAB_MAIN = 0
    TAB_USBMUXD = 1
    TAB_IPROXY = 2

    def __init__(self, on_toast=None) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.get_style_context().add_class("terminal-dock")
        self._on_toast = on_toast

        # Toolbar
        tb = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        tb.get_style_context().add_class("terminal-toolbar")

        title = Gtk.Label(label="Terminal Tích Hợp (Hỗ trợ đầy đủ sudo, SSH, FLASH-N56AP, màu ANSI)")
        title.set_xalign(0.0)
        title.get_style_context().add_class("card-desc")
        tb.pack_start(title, True, True, 4)

        for label, cb, tooltip in (
            ("⏹ Dừng (Ctrl+C)", self.send_ctrl_c, "Gửi Ctrl+C vào tab đang chọn"),
            ("🧹 Xóa", self.clear_active, "Xóa nội dung hiển thị tab hiện tại"),
            ("📋 Copy", self.copy_active, "Copy vùng đang bôi đen"),
            ("📥 Paste", self.paste_active, "Dán từ clipboard vào terminal"),
            ("💾 Lưu log", self.save_active_log, "Lưu toàn bộ output của tab vào logs/"),
            ("↻ Reset Shell", self.respawn_active, "Khởi động lại bash ở tab hiện tại"),
            ("🗔 Terminal ngoài", self.open_external_terminal, "Mở cửa sổ xfce4-terminal ngoài"),
        ):
            btn = Gtk.Button(label=label)
            btn.set_tooltip_text(tooltip)
            btn.get_style_context().add_class("btn-subtle")
            btn.connect("clicked", cb)
            tb.pack_end(btn, False, False, 0)

        self.pack_start(tb, False, False, 0)

        # Notebook with 3 terminals
        self.notebook = Gtk.Notebook()
        self.notebook.set_scrollable(True)
        self.terms: list[Vte.Terminal] = []

        tab_specs = [
            ("Tab 1: Console Chính", True),
            ("Tab 2: USB Mux (usbmuxd)", False),
            ("Tab 3: USB Tunnel (iproxy)", False),
        ]
        for tab_title, is_main in tab_specs:
            term = _make_vte()
            term.connect("child-exited", self._on_child_exited)
            sw = Gtk.ScrolledWindow()
            sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
            sw.add(term)
            lbl = Gtk.Label(label=tab_title)
            self.notebook.append_page(sw, lbl)
            self.terms.append(term)
            _spawn_bash(term, ROOT)
            if is_main:
                GLib.timeout_add(
                    250,
                    lambda t=term: (
                        _feed(
                            t,
                            f"cd '{ROOT}' && clear && printf '\\033[1;36m=== ios6-6plus GUI Console (iPhone 6 Plus / N56AP) ===\\033[0m\\n"
                            "San sang chay lenh bang nut bam phia tren, hoac go lenh truc tiep tai day.\\n\\n'\n",
                        ),
                        False,
                    )[1],
                )

        self.pack_start(self.notebook, True, True, 0)

    def _on_child_exited(self, term: Vte.Terminal, status: int) -> None:
        _spawn_bash(term, ROOT)

    def _active_term(self) -> Vte.Terminal:
        idx = max(0, self.notebook.get_current_page())
        return self.terms[idx]

    def run_in_tab(self, tab_idx: int, cmd: str, interrupt_first: bool = False) -> None:
        self.notebook.set_current_page(tab_idx)
        term = self.terms[tab_idx]
        if interrupt_first:
            _feed(term, "\x03")
            GLib.timeout_add(150, lambda: (_feed(term, f"cd '{ROOT}' && {cmd}\n"), False)[1])
        else:
            _feed(term, f"cd '{ROOT}' && {cmd}\n")
        term.grab_focus()

    def run_main(self, cmd: str) -> None:
        self.run_in_tab(self.TAB_MAIN, cmd, interrupt_first=False)

    def start_usbmuxd_no_preflight(self) -> None:
        cmd = (
            "sudo systemctl stop usbmuxd 2>/dev/null || true; "
            "sudo pkill -9 -x usbmuxd 2>/dev/null || true; "
            "sudo rm -f /var/run/usbmuxd /var/run/usbmuxd.pid; "
            "sudo /usr/sbin/usbmuxd -f -v --no-preflight"
        )
        self.run_in_tab(self.TAB_USBMUXD, cmd, interrupt_first=True)

    def restore_system_usbmuxd(self) -> None:
        cmd = (
            "sudo pkill -9 -x usbmuxd 2>/dev/null || true; "
            "sudo rm -f /var/run/usbmuxd /var/run/usbmuxd.pid; "
            "sudo systemctl start usbmuxd && echo '[OK] Da khoi phuc usbmuxd mac dinh!'"
        )
        self.run_in_tab(self.TAB_USBMUXD, cmd, interrupt_first=True)

    def start_iproxy(self, local_port: str = "2222") -> None:
        port = local_port.strip() or "2222"
        iproxy_bin = ROOT / "work/tools_bin/iproxy"
        bin_cmd = f"'{iproxy_bin}'" if iproxy_bin.is_file() else "iproxy"
        self.run_in_tab(self.TAB_IPROXY, f"{bin_cmd} {port} 22", interrupt_first=True)

    def stop_iproxy(self) -> None:
        self.notebook.set_current_page(self.TAB_IPROXY)
        _feed(self.terms[self.TAB_IPROXY], "\x03")

    def send_ctrl_c(self, *_args) -> None:
        _feed(self._active_term(), "\x03")

    def clear_active(self, *_args) -> None:
        t = self._active_term()
        t.reset(True, True)
        _feed(t, "\n")

    def copy_active(self, *_args) -> None:
        t = self._active_term()
        if hasattr(t, "copy_clipboard_format"):
            t.copy_clipboard_format(Vte.Format.TEXT)
        else:
            t.copy_clipboard()

    def paste_active(self, *_args) -> None:
        self._active_term().paste_clipboard()

    def respawn_active(self, *_args) -> None:
        t = self._active_term()
        t.reset(True, True)
        _spawn_bash(t, ROOT)

    def save_active_log(self, *_args) -> None:
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        out_dir = ROOT / "logs"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_file = out_dir / f"gui_console_{ts}.log"
        t = self._active_term()
        try:
            gfile = Gio.File.new_for_path(str(out_file))
            stream = gfile.replace(None, False, Gio.FileCreateFlags.NONE, None)
            t.write_contents_sync(stream, Vte.WriteFlags.DEFAULT, None)
            stream.close(None)
            if self._on_toast:
                self._on_toast(f"Đã lưu log tại: {out_file}")
        except Exception as exc:
            if self._on_toast:
                self._on_toast(f"Lỗi lưu log: {exc}")

    def open_external_terminal(self, *_args) -> None:
        for term_cmd in (
            ["xfce4-terminal", f"--working-directory={ROOT}"],
            ["gnome-terminal", f"--working-directory={ROOT}"],
            ["x-terminal-emulator"],
        ):
            if shutil.which(term_cmd[0]):
                subprocess.Popen(term_cmd, cwd=str(ROOT))
                return
