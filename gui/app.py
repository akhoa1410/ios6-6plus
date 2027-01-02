"""gui/app.py — Main native GTK3 + VTE desktop application for ios6-6plus (N56AP)."""
from __future__ import annotations

import os
import shlex
import sys
import threading
from pathlib import Path

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from gui.backend import ROOT, WorkspaceStatus, load_gui_prefs, save_gui_prefs, scan_workspace  # noqa: E402
from gui.pages import (  # noqa: E402
    BootSshPage,
    BuildPage,
    DashboardPage,
    FlashPage,
    MaintenancePage,
    SetupPage,
)
from gui.terminal_dock import TerminalDock  # noqa: E402
from gui.theme import APP_CSS  # noqa: E402


NAV_ITEMS = [
    ("dashboard", "🏠  Tổng quan", "Trạng thái & thao tác nhanh"),
    ("boot", "🚀  Boot & SSH", "DFU Timer, Boot, usbmuxd, SSH"),
    ("setup", "📦  Chuẩn bị & IPSW", "Setup, 4 IPSW, Keys & IM4M"),
    ("build", "🔨  Build Hệ thống", "Bootchain, Kernel 4KB, RootFS"),
    ("flash", "💾  Flash NAND", "Đổ RootFS 3GB (Clean GPT/LwVM)"),
    ("maint", "🛠️  Bảo trì & Cứu hộ", "UI, Cydia 4KB, SSH, Rescue, Logs"),
]


class Ios6ToolkitApp(Gtk.Application):
    def __init__(self) -> None:
        super().__init__(
            application_id="io.github.akhoa1410.ios6_6plus",
            flags=Gio.ApplicationFlags.FLAGS_NONE,
        )
        self.window: Gtk.ApplicationWindow | None = None
        self.prefs = load_gui_prefs()
        self._scanning = False
        self._pages: dict[str, Gtk.Widget] = {}

    def usb_port(self) -> str:
        return (self.prefs.get("usb_port") or "2222").strip()

    def wifi_host(self) -> str:
        return (self.prefs.get("wifi_host") or "").strip()

    def wifi_port(self) -> str:
        return (self.prefs.get("wifi_port") or "22").strip()

    def update_prefs(self, **kwargs) -> None:
        self.prefs.update(kwargs)
        save_gui_prefs(self.prefs)

    def _apply_css(self) -> None:
        provider = Gtk.CssProvider()
        provider.load_from_data(APP_CSS)
        screen = Gdk.Screen.get_default()
        if screen is not None:
            Gtk.StyleContext.add_provider_for_screen(
                screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )

    def do_activate(self) -> None:
        if self.window is not None:
            self.window.present()
            return

        self._apply_css()

        win = Gtk.ApplicationWindow(application=self)
        win.set_default_size(1220, 820)
        win.set_size_request(960, 640)
        win.set_position(Gtk.WindowPosition.CENTER)
        win.set_icon_name("phone")
        self.window = win

        # HeaderBar
        hb = Gtk.HeaderBar()
        hb.set_show_close_button(True)
        hb.set_title("ios6-6plus Toolkit")
        hb.set_subtitle("iPhone 6 Plus (iPhone7,1 / N56AP) — iOS 6.1.4 • A8 4 KB • no-SEP")

        self.hdr_usb_badge = Gtk.Label(label="USB: Đang quét...")
        self.hdr_usb_badge.get_style_context().add_class("badge-info")
        hb.pack_end(self.hdr_usb_badge)

        btn_refresh = Gtk.Button(label="↻ Quét lại")
        btn_refresh.get_style_context().add_class("btn-subtle")
        btn_refresh.connect("clicked", lambda *_: self.trigger_refresh())
        hb.pack_end(btn_refresh)

        btn_quick_ssh = Gtk.Button(label="💻 SSH")
        btn_quick_ssh.get_style_context().add_class("btn-subtle")
        btn_quick_ssh.set_tooltip_text("Mở SSH Root Shell (USB localhost:2222)")
        btn_quick_ssh.connect("clicked", lambda *_: self.open_ssh_default())
        hb.pack_start(btn_quick_ssh)

        win.set_titlebar(hb)

        # Root layout: Horizontal [Sidebar | Right Paned(Pages / TerminalDock)]
        hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        win.add(hbox)

        # Left Navigation Sidebar
        nav_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        nav_col.get_style_context().add_class("nav-sidebar")
        nav_col.set_size_request(225, -1)

        self.nav_list = Gtk.ListBox()
        self.nav_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        for key, title, sub in NAV_ITEMS:
            row = Gtk.ListBoxRow()
            row._page_key = key  # type: ignore[attr-defined]
            rb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            l1 = Gtk.Label(label=title)
            l1.set_xalign(0.0)
            l2 = Gtk.Label(label=sub)
            l2.set_xalign(0.0)
            l2.get_style_context().add_class("card-desc")
            rb.pack_start(l1, False, False, 0)
            rb.pack_start(l2, False, False, 0)
            row.add(rb)
            self.nav_list.add(row)
        self.nav_list.connect("row-selected", self._on_nav_selected)
        nav_col.pack_start(self.nav_list, True, True, 0)

        # Compact hardware lock footer in sidebar
        hw_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        hw_box.get_style_context().add_class("card")
        hw_l1 = Gtk.Label(label="🔒 Target Locked")
        hw_l1.set_xalign(0.0)
        hw_l1.get_style_context().add_class("card-title")
        hw_l2 = Gtk.Label(label="iPhone7,1 / N56AP\nApple A8 • 4 KB\n1080×1920 @3x • no-SEP")
        hw_l2.set_xalign(0.0)
        hw_l2.get_style_context().add_class("mono")
        hw_box.pack_start(hw_l1, False, False, 0)
        hw_box.pack_start(hw_l2, False, False, 0)
        nav_col.pack_end(hw_box, False, False, 4)

        hbox.pack_start(nav_col, False, False, 0)

        # Right column: Vertical Paned (Top: Toast + Stack, Bottom: 3-tab TerminalDock)
        paned = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
        paned.set_position(470)

        top_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        # Dismissible InfoBar toast
        self.infobar = Gtk.InfoBar()
        self.infobar.set_message_type(Gtk.MessageType.INFO)
        self.infobar.set_show_close_button(True)
        self.infobar.connect("response", lambda bar, *_: bar.hide())
        self.infobar_lbl = Gtk.Label(label="")
        self.infobar_lbl.set_xalign(0.0)
        self.infobar.get_content_area().pack_start(self.infobar_lbl, True, True, 4)
        self.infobar.set_no_show_all(True)
        top_box.pack_start(self.infobar, False, False, 0)

        # Terminal Dock (created first so pages can reference it)
        self.dock = TerminalDock(on_toast=self.show_toast)

        # Page Stack
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(120)

        self._pages = {
            "dashboard": DashboardPage(self.dock, self),
            "boot": BootSshPage(self.dock, self),
            "setup": SetupPage(self.dock, self),
            "build": BuildPage(self.dock, self),
            "flash": FlashPage(self.dock, self),
            "maint": MaintenancePage(self.dock, self),
        }
        for key, widget in self._pages.items():
            self.stack.add_named(widget, key)

        top_box.pack_start(self.stack, True, True, 0)
        paned.pack1(top_box, resize=True, shrink=False)
        paned.pack2(self.dock, resize=True, shrink=False)

        hbox.pack_start(paned, True, True, 0)

        win.show_all()
        self.infobar.hide()
        first_row = self.nav_list.get_row_at_index(0)
        if first_row is not None:
            self.nav_list.select_row(first_row)

        # Initial + periodic non-blocking status refresh (every 4s)
        self.trigger_refresh()
        GLib.timeout_add_seconds(4, self._periodic_refresh)

    def _on_nav_selected(self, _listbox: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        if row is not None and hasattr(row, "_page_key"):
            self.stack.set_visible_child_name(row._page_key)

    def show_toast(self, msg: str) -> None:
        self.infobar_lbl.set_text(msg)
        self.infobar.show_all()

    def open_ssh_default(self) -> None:
        port = self.usb_port()
        self.dock.run_main(f"./ios6-6plus.sh ssh localhost {shlex.quote(port)}")

    def install_desktop_shortcut(self) -> None:
        desktop_dir = Path.home() / "Desktop"
        if not desktop_dir.is_dir():
            self.show_toast("Không tìm thấy thư mục ~/Desktop.")
            return
        shortcut = desktop_dir / "ios6-6plus-gui.desktop"
        launcher = ROOT / "ios6-6plus-gui.sh"
        content = (
            "[Desktop Entry]\n"
            "Version=1.0\n"
            "Type=Application\n"
            "Name=iOS 6.1.4 Toolkit (iPhone 6 Plus)\n"
            "Comment=Boot, Flash, Cydia 4KB, OpenSSH & 5.5-inch UI Toolkit for N56AP\n"
            f"Exec={launcher}\n"
            f"Path={ROOT}\n"
            "Icon=phone\n"
            "Terminal=false\n"
            "Categories=Utility;System;\n"
        )
        try:
            shortcut.write_text(content, encoding="utf-8")
            os.chmod(shortcut, 0o755)
            self.show_toast(f"Đã tạo shortcut ngoài Desktop: {shortcut}")
        except OSError as exc:
            self.show_toast(f"Không thể tạo shortcut Desktop: {exc}")

    def _periodic_refresh(self) -> bool:
        self.trigger_refresh()
        return True

    def trigger_refresh(self) -> None:
        if self._scanning:
            return
        self._scanning = True
        try:
            port = int(self.usb_port())
        except ValueError:
            port = 2222

        def _worker() -> None:
            st = scan_workspace(iproxy_port=port)
            GLib.idle_add(self._apply_status, st)

        threading.Thread(target=_worker, daemon=True).start()

    def _apply_status(self, st: WorkspaceStatus) -> bool:
        self._scanning = False
        for key in ("dashboard", "setup", "flash", "maint"):
            page = self._pages.get(key)
            if page is not None and hasattr(page, "refresh"):
                page.refresh(st)

        ctx = self.hdr_usb_badge.get_style_context()
        for c in ("badge-ok", "badge-warn", "badge-err", "badge-info"):
            ctx.remove_class(c)
        if st.fastcharge_loaded:
            ctx.add_class("badge-err")
            self.hdr_usb_badge.set_text("⚠ fastcharge bật!")
        elif st.usbmuxd_no_preflight and st.iproxy_port_open:
            ctx.add_class("badge-ok")
            self.hdr_usb_badge.set_text(f"USB SSH :{self.usb_port()} OK")
        elif st.usbmuxd_no_preflight:
            ctx.add_class("badge-info")
            self.hdr_usb_badge.set_text("usbmuxd --no-preflight")
        else:
            ctx.add_class("badge-info")
            self.hdr_usb_badge.set_text(f"N56AP • {st.active_layout.upper()}")
        return False


def main() -> int:
    app = Ios6ToolkitApp()
    return app.run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
