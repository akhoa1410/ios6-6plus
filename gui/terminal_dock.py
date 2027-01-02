"""gui/terminal_dock.py — Clean light-themed 3-tab embedded interactive VTE terminal dock."""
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
from gui.i18n import tr  # noqa: E402


def _rgba(hex_str: str) -> Gdk.RGBA:
    c = Gdk.RGBA()
    c.parse(hex_str)
    return c


# High-contrast light-mode ANSI palette (GitHub Light inspired)
LIGHT_ANSI_PALETTE = [
    "#24292f", "#cf222e", "#116329", "#7d4e00",
    "#0969da", "#8250df", "#1b7c83", "#57606a",
    "#6e7781", "#a40e26", "#1a7f37", "#9a6700",
    "#218bff", "#a475f9", "#3192aa", "#24292f",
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
        _rgba("#1f2328"),
        _rgba("#ffffff"),
        [_rgba(h) for h in LIGHT_ANSI_PALETTE],
    )
    term.set_cursor_blink_mode(Vte.CursorBlinkMode.ON)
    term.set_audible_bell(False)
    return term


class TerminalDock(Gtk.Box):
    """Bottom resizable light dock with 3 independent interactive VTE terminals."""

    TAB_MAIN = 0
    TAB_USBMUXD = 1
    TAB_IPROXY = 2

    def __init__(self, lang: str = "en", on_toast=None) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.get_style_context().add_class("terminal-dock")
        self._lang = lang
        self._on_toast = on_toast

        # Minimalist toolbar
        tb = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        tb.get_style_context().add_class("terminal-toolbar")

        self._title_lbl = Gtk.Label(label=tr(lang, "term_title"))
        self._title_lbl.set_xalign(0.0)
        self._title_lbl.get_style_context().add_class("card-desc")
        tb.pack_start(self._title_lbl, True, True, 4)

        self._tb_buttons: list[tuple[Gtk.Button, str, str]] = []
        for lkey, tkey, cb in (
            ("term_stop", "term_stop_tip", self.send_ctrl_c),
            ("term_clear", "term_clear_tip", self.clear_active),
            ("term_copy", "term_copy_tip", self.copy_active),
            ("term_paste", "term_paste_tip", self.paste_active),
            ("term_save", "term_save_tip", self.save_active_log),
            ("term_reset", "term_reset_tip", self.respawn_active),
            ("term_ext", "term_ext_tip", self.open_external_terminal),
        ):
            btn = Gtk.Button(label=tr(lang, lkey))
            btn.set_tooltip_text(tr(lang, tkey))
            btn.get_style_context().add_class("btn-subtle")
            btn.connect("clicked", cb)
            tb.pack_end(btn, False, False, 0)
            self._tb_buttons.append((btn, lkey, tkey))

        self.pack_start(tb, False, False, 0)

        # Notebook with 3 terminals
        self.notebook = Gtk.Notebook()
        self.notebook.set_scrollable(True)
        self.terms: list[Vte.Terminal] = []
        self._tab_labels: list[tuple[Gtk.Label, str]] = []

        for key, is_main in (
            ("term_tab_main", True),
            ("term_tab_mux", False),
            ("term_tab_iproxy", False),
        ):
            term = _make_vte()
            term.connect("child-exited", self._on_child_exited)
            sw = Gtk.ScrolledWindow()
            sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
            sw.add(term)
            lbl = Gtk.Label(label=tr(lang, key))
            self.notebook.append_page(sw, lbl)
            self.terms.append(term)
            self._tab_labels.append((lbl, key))
            _spawn_bash(term, ROOT)
            if is_main:
                GLib.timeout_add(
                    250,
                    lambda t=term: (
                        _feed(
                            t,
                            f"cd '{ROOT}' && clear && printf '=== ios6-6plus Toolkit Console (iPhone 6 Plus / N56AP) ===\\n\\n'\n",
                        ),
                        False,
                    )[1],
                )

        self.pack_start(self.notebook, True, True, 0)

    def set_language(self, lang: str) -> None:
        self._lang = lang
        self._title_lbl.set_text(tr(lang, "term_title"))
        for btn, lkey, tkey in self._tb_buttons:
            btn.set_label(tr(lang, lkey))
            btn.set_tooltip_text(tr(lang, tkey))
        for lbl, key in self._tab_labels:
            lbl.set_text(tr(lang, key))

    def _on_child_exited(self, term: Vte.Terminal, _status: int) -> None:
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
            "sudo systemctl start usbmuxd && echo '[OK] System usbmuxd restored.'"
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
                self._on_toast(tr(self._lang, "toast_log_saved", path=out_file))
        except Exception as exc:
            if self._on_toast:
                self._on_toast(tr(self._lang, "toast_log_err", err=exc))

    def open_external_terminal(self, *_args) -> None:
        for term_cmd in (
            ["xfce4-terminal", f"--working-directory={ROOT}"],
            ["gnome-terminal", f"--working-directory={ROOT}"],
            ["x-terminal-emulator"],
        ):
            if shutil.which(term_cmd[0]):
                subprocess.Popen(term_cmd, cwd=str(ROOT))
                return
