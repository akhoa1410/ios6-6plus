"""gui/app.py — Minimalist Light-only, Bilingual (EN default / VI) GTK3 + VTE toolkit."""
from __future__ import annotations

import hashlib
import os
import shlex
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk  # noqa: E402

from gui.backend import ROOT, WorkspaceStatus, load_gui_prefs, save_gui_prefs, scan_workspace  # noqa: E402
from gui.guide_dialog import BeginnerGuideWindow  # noqa: E402
from gui.i18n import tr  # noqa: E402
from gui.pages import (  # noqa: E402
    BootSshPage,
    BuildPage,
    CreditsPage,
    DashboardPage,
    FlashPage,
    MaintenancePage,
    SetupPage,
)
from gui.terminal_dock import TerminalDock  # noqa: E402
from gui.theme import APP_CSS  # noqa: E402


NAV_ITEMS = [
    ("dashboard", "nav_dashboard", "nav_dashboard_sub"),
    ("boot", "nav_boot", "nav_boot_sub"),
    ("setup", "nav_setup", "nav_setup_sub"),
    ("build", "nav_build", "nav_build_sub"),
    ("flash", "nav_flash", "nav_flash_sub"),
    ("maint", "nav_maint", "nav_maint_sub"),
    ("credits", "nav_credits", "nav_credits_sub"),
]


class Ios6ToolkitApp(Gtk.Application):
    def __init__(self) -> None:
        super().__init__(
            application_id="io.github.akhoa1410.ios6_6plus",
            flags=Gio.ApplicationFlags.FLAGS_NONE,
        )
        self.window: Gtk.ApplicationWindow | None = None
        self.prefs = load_gui_prefs()
        pref_lang = self.prefs.get("lang", "en")
        self.lang: str = pref_lang if pref_lang in ("en", "vi") else "en"
        self._scanning = False
        self._updating_lang_btns = False
        self._last_st: WorkspaceStatus | None = None
        self._guide_win: BeginnerGuideWindow | None = None
        self._pages: dict[str, Gtk.Widget] = {}
        self._nav_rows: dict[str, Gtk.ListBoxRow] = {}
        self._nav_labels: list[tuple[Gtk.ListBoxRow, Gtk.Label, str, str]] = []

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
        settings = Gtk.Settings.get_default()
        if settings is not None:
            settings.set_property("gtk-application-prefer-dark-theme", False)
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
        win.set_default_size(1200, 800)
        win.set_size_request(940, 620)
        win.set_position(Gtk.WindowPosition.CENTER)
        icon_file = self._app_icon_path()
        if icon_file is not None:
            try:
                win.set_icon_from_file(str(icon_file))
            except Exception:
                win.set_icon_name("ios6-6plus-toolkit")
        else:
            win.set_icon_name("phone")
        win.connect("destroy", self._on_main_destroy)
        self.window = win

        # Clean Light HeaderBar
        self.hb = Gtk.HeaderBar()
        self.hb.set_show_close_button(True)
        self.hb.set_title(tr(self.lang, "app_title"))
        self.hb.set_subtitle(tr(self.lang, "app_subtitle"))

        # Right side of HeaderBar: EN | VI toggle, Refresh, USB pill
        self.lang_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self.lang_box.get_style_context().add_class("linked")
        self.lang_box.set_tooltip_text(tr(self.lang, "hdr_lang_tip"))

        self.btn_en = Gtk.ToggleButton(label="EN")
        self.btn_en.get_style_context().add_class("lang-btn")
        self.btn_en.set_active(self.lang == "en")
        self.btn_en.connect("toggled", self._on_lang_toggled, "en")

        self.btn_vi = Gtk.ToggleButton(label="VI")
        self.btn_vi.get_style_context().add_class("lang-btn")
        self.btn_vi.set_active(self.lang == "vi")
        self.btn_vi.connect("toggled", self._on_lang_toggled, "vi")

        self.lang_box.pack_start(self.btn_en, False, False, 0)
        self.lang_box.pack_start(self.btn_vi, False, False, 0)
        self.hb.pack_end(self.lang_box)

        self.btn_refresh = Gtk.Button(label=tr(self.lang, "hdr_refresh"))
        self.btn_refresh.get_style_context().add_class("btn-subtle")
        self.btn_refresh.connect("clicked", lambda *_: self.trigger_refresh())
        self.hb.pack_end(self.btn_refresh)

        self.hdr_usb_badge = Gtk.Label(label=tr(self.lang, "hdr_usb_scan"))
        self.hdr_usb_badge.get_style_context().add_class("badge-info")
        self.hb.pack_end(self.hdr_usb_badge)

        # Left side of HeaderBar: Beginner Guide + Quick SSH
        self.btn_guide = Gtk.Button(label=tr(self.lang, "hdr_guide"))
        self.btn_guide.get_style_context().add_class("btn-guide")
        self.btn_guide.set_tooltip_text(tr(self.lang, "hdr_guide_tip"))
        self.btn_guide.connect("clicked", lambda *_: self.open_guide())
        self.hb.pack_start(self.btn_guide)

        self.btn_quick_ssh = Gtk.Button(label=tr(self.lang, "hdr_ssh"))
        self.btn_quick_ssh.get_style_context().add_class("btn-subtle")
        self.btn_quick_ssh.set_tooltip_text(tr(self.lang, "hdr_ssh_tip"))
        self.btn_quick_ssh.connect("clicked", lambda *_: self.open_ssh_default())
        self.hb.pack_start(self.btn_quick_ssh)

        win.set_titlebar(self.hb)

        # Root layout: [Ultra-Compact Sidebar | Paned(Pages / Light TerminalDock)]
        hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        win.add(hbox)

        nav_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        nav_col.get_style_context().add_class("nav-sidebar")
        nav_col.set_size_request(146, -1)

        # Compact iOS 6 logo brand row at top of sidebar
        brand = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=7)
        brand.set_margin_start(4)
        brand.set_margin_top(2)
        brand.set_margin_bottom(4)
        if icon_file is not None:
            try:
                pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(icon_file), 24, 24, True)
                brand.pack_start(Gtk.Image.new_from_pixbuf(pb), False, False, 0)
            except Exception:
                pass
        brand_lbl = Gtk.Label(label="iOS 6.1.4")
        brand_lbl.set_xalign(0.0)
        brand_lbl.get_style_context().add_class("card-title")
        brand.pack_start(brand_lbl, False, False, 0)
        nav_col.pack_start(brand, False, False, 0)

        self.nav_list = Gtk.ListBox()
        self.nav_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        for key, title_key, sub_key in NAV_ITEMS:
            row = Gtk.ListBoxRow()
            row._page_key = key  # type: ignore[attr-defined]
            row.set_tooltip_text(tr(self.lang, sub_key))
            l1 = Gtk.Label(label=tr(self.lang, title_key))
            l1.set_xalign(0.0)
            row.add(l1)
            self.nav_list.add(row)
            self._nav_rows[key] = row
            self._nav_labels.append((row, l1, title_key, sub_key))
        self.nav_list.connect("row-selected", self._on_nav_selected)
        nav_col.pack_start(self.nav_list, True, True, 0)

        # Ultra-compact hardware target footer
        hw_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        hw_box.get_style_context().add_class("hw-footer")
        self.hw_l1 = Gtk.Label(label=tr(self.lang, "hw_lock_title"))
        self.hw_l1.set_xalign(0.0)
        self.hw_l1.get_style_context().add_class("hw-footer-title")
        self.hw_l2 = Gtk.Label(label=tr(self.lang, "hw_lock_body"))
        self.hw_l2.set_xalign(0.0)
        self.hw_l2.get_style_context().add_class("hw-footer-sub")
        hw_box.pack_start(self.hw_l1, False, False, 0)
        hw_box.pack_start(self.hw_l2, False, False, 0)
        nav_col.pack_end(hw_box, False, False, 2)

        hbox.pack_start(nav_col, False, False, 0)

        # Right column: Vertical Paned (Top: Toast + Stack, Bottom: 3-tab Light TerminalDock)
        paned = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
        paned.set_position(460)

        top_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        self.infobar = Gtk.InfoBar()
        self.infobar.set_message_type(Gtk.MessageType.INFO)
        self.infobar.set_show_close_button(True)
        self.infobar.connect("response", lambda bar, *_: bar.hide())
        self.infobar_lbl = Gtk.Label(label="")
        self.infobar_lbl.set_xalign(0.0)
        self.infobar.get_content_area().pack_start(self.infobar_lbl, True, True, 4)
        self.infobar.set_no_show_all(True)
        top_box.pack_start(self.infobar, False, False, 0)

        self.dock = TerminalDock(lang=self.lang, on_toast=self.show_toast)

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(100)

        self._pages = {
            "dashboard": DashboardPage(self.dock, self),
            "boot": BootSshPage(self.dock, self),
            "setup": SetupPage(self.dock, self),
            "build": BuildPage(self.dock, self),
            "flash": FlashPage(self.dock, self),
            "maint": MaintenancePage(self.dock, self),
            "credits": CreditsPage(self.dock, self),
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

        self.trigger_refresh()
        GLib.timeout_add_seconds(4, self._periodic_refresh)

    def _on_lang_toggled(self, btn: Gtk.ToggleButton, lang: str) -> None:
        if self._updating_lang_btns:
            return
        if not btn.get_active():
            if self.lang == lang:
                self._updating_lang_btns = True
                btn.set_active(True)
                self._updating_lang_btns = False
            return
        self.set_language(lang)

    def set_language(self, lang: str) -> None:
        if lang not in ("en", "vi"):
            lang = "en"
        self.lang = lang
        self.update_prefs(lang=lang)

        self._updating_lang_btns = True
        self.btn_en.set_active(lang == "en")
        self.btn_vi.set_active(lang == "vi")
        self._updating_lang_btns = False

        self.hb.set_title(tr(lang, "app_title"))
        self.hb.set_subtitle(tr(lang, "app_subtitle"))
        self.lang_box.set_tooltip_text(tr(lang, "hdr_lang_tip"))
        self.btn_refresh.set_label(tr(lang, "hdr_refresh"))
        self.btn_guide.set_label(tr(lang, "hdr_guide"))
        self.btn_guide.set_tooltip_text(tr(lang, "hdr_guide_tip"))
        self.btn_quick_ssh.set_label(tr(lang, "hdr_ssh"))
        self.btn_quick_ssh.set_tooltip_text(tr(lang, "hdr_ssh_tip"))

        for row, l1, tkey, skey in self._nav_labels:
            l1.set_text(tr(lang, tkey))
            row.set_tooltip_text(tr(lang, skey))
        self.hw_l1.set_text(tr(lang, "hw_lock_title"))
        self.hw_l2.set_text(tr(lang, "hw_lock_body"))

        self.dock.set_language(lang)
        for page in self._pages.values():
            if hasattr(page, "set_language"):
                page.set_language(lang)
        if self._guide_win is not None:
            self._guide_win.set_language(lang)

        if self._last_st is not None:
            self._update_header_badge(self._last_st)
        else:
            self.hdr_usb_badge.set_text(tr(lang, "hdr_usb_scan"))

    def select_page(self, page_key: str) -> None:
        row = self._nav_rows.get(page_key)
        if row is not None:
            self.nav_list.select_row(row)
        if page_key in self._pages:
            self.stack.set_visible_child_name(page_key)

    def _on_main_destroy(self, *_args) -> None:
        if self._guide_win is not None:
            self._guide_win.destroy()
            self._guide_win = None

    def open_guide(self, stage_idx: int | None = None) -> None:
        if self._guide_win is None:
            self._guide_win = BeginnerGuideWindow(self)
            self._guide_win.connect("delete-event", lambda w, _e: (w.hide(), True)[1])
        self._guide_win.set_language(self.lang)
        if stage_idx is not None:
            self._guide_win.select_stage(stage_idx)
        self._guide_win.show_all()
        self._guide_win.present()

    def start_dfu_timer_from_guide(self) -> None:
        self.select_page("boot")
        boot_page = self._pages.get("boot")
        if boot_page is not None and hasattr(boot_page, "start_dfu_timer"):
            boot_page.start_dfu_timer()
        if self.window is not None:
            self.window.present()

    def create_keys_env(self) -> None:
        dst = ROOT / "boot/keys.env"
        src = ROOT / "boot/keys.env.example"
        if dst.exists():
            self.show_toast(tr(self.lang, "toast_keys_exists"))
        elif src.exists():
            shutil.copy2(src, dst)
            self.show_toast(tr(self.lang, "toast_keys_created"))
            self.trigger_refresh()
        else:
            self.show_toast(tr(self.lang, "toast_keys_no_example"))

    def open_project_path(self, rel_path: str) -> None:
        path = ROOT / rel_path
        if not path.exists():
            self.show_toast(tr(self.lang, "toast_path_missing", path=str(path)))
            return
        opener = shutil.which("xdg-open")
        if opener:
            subprocess.Popen([opener, str(path)])

    def confirm_and_flash(self, parent: Gtk.Window | None = None) -> bool:
        dlg = Gtk.MessageDialog(
            transient_for=parent or self.window,
            flags=Gtk.DialogFlags.MODAL,
            message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.YES_NO,
            text=tr(self.lang, "dlg_flash_title"),
        )
        dlg.format_secondary_text(tr(self.lang, "dlg_flash_body"))
        resp = dlg.run()
        dlg.destroy()
        if resp == Gtk.ResponseType.YES:
            self.dock.run_main("./ios6-6plus.sh flash")
            return True
        return False

    def _on_nav_selected(self, _listbox: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
        if row is not None and hasattr(row, "_page_key"):
            self.stack.set_visible_child_name(row._page_key)

    def show_toast(self, msg: str) -> None:
        self.infobar_lbl.set_text(msg)
        self.infobar.show_all()

    def open_ssh_default(self) -> None:
        port = self.usb_port()
        self.dock.run_main(f"./ios6-6plus.sh ssh localhost {shlex.quote(port)}")

    def _app_icon_path(self) -> Path | None:
        for rel in ("gui/icon.png", "gui/icon.svg"):
            p = ROOT / rel
            if p.is_file():
                return p
        return None

    def _install_theme_icon(self) -> None:
        icon_png = ROOT / "gui/icon.png"
        if not icon_png.is_file():
            return
        hicolor = Path.home() / ".local/share/icons/hicolor"
        try:
            pb_src = GdkPixbuf.Pixbuf.new_from_file(str(icon_png))
            for sz in (256, 128, 64, 48):
                dst_dir = hicolor / f"{sz}x{sz}/apps"
                dst_dir.mkdir(parents=True, exist_ok=True)
                scaled = pb_src.scale_simple(sz, sz, GdkPixbuf.InterpType.BILINEAR)
                if scaled is not None:
                    scaled.savev(str(dst_dir / "ios6-6plus-toolkit.png"), "png", [], [])
            pix = Path.home() / ".local/share/pixmaps"
            pix.mkdir(parents=True, exist_ok=True)
            shutil.copy2(icon_png, pix / "ios6-6plus-toolkit.png")
            updater = shutil.which("gtk-update-icon-cache")
            if updater:
                subprocess.run([updater, "-f", "-t", str(hicolor)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=4)
        except Exception:
            pass

    def _trust_desktop_file(self, path: Path) -> None:
        gio = shutil.which("gio")
        if not gio or not path.is_file():
            return
        try:
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            subprocess.run(
                [gio, "set", "-t", "string", str(path), "metadata::xfce-exe-checksum", sha],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=3,
            )
            subprocess.run(
                [gio, "set", str(path), "metadata::trusted", "true"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=3,
            )
        except Exception:
            pass

    def install_desktop_shortcut(self) -> None:
        self._install_theme_icon()
        launcher = ROOT / "ios6-6plus-gui.sh"
        icon_file = self._app_icon_path()
        icon_val = str(icon_file) if icon_file is not None else "ios6-6plus-toolkit"
        content = (
            "[Desktop Entry]\n"
            "Version=1.0\n"
            "Type=Application\n"
            "Name=iOS 6.1.4 Toolkit (iPhone 6 Plus)\n"
            "GenericName=iOS 6.1.4 N56AP Toolkit\n"
            "Comment=Boot, Flash, Cydia 4KB, OpenSSH & 5.5-inch UI Toolkit for N56AP\n"
            f"Exec={launcher}\n"
            f"Path={ROOT}\n"
            f"Icon={icon_val}\n"
            "Terminal=false\n"
            "StartupNotify=true\n"
            "Categories=Utility;\n"
        )
        created: list[str] = []
        # 1. Install in Linux Applications menu (~/.local/share/applications)
        apps_dir = Path.home() / ".local/share/applications"
        try:
            apps_dir.mkdir(parents=True, exist_ok=True)
            menu_entry = apps_dir / "ios6-6plus-toolkit.desktop"
            menu_entry.write_text(content, encoding="utf-8")
            os.chmod(menu_entry, 0o755)
            self._trust_desktop_file(menu_entry)
            created.append(str(menu_entry))
        except OSError:
            pass

        # 2. Trust the in-folder launcher too
        folder_entry = ROOT / "iOS6-6Plus-Toolkit.desktop"
        if folder_entry.is_file():
            try:
                os.chmod(folder_entry, 0o755)
            except OSError:
                pass
            self._trust_desktop_file(folder_entry)

        # 3. Install on ~/Desktop if present
        desktop_dir = Path.home() / "Desktop"
        if not desktop_dir.is_dir():
            if created:
                self.show_toast(tr(self.lang, "toast_shortcut_ok", path=created[0]))
            else:
                self.show_toast(tr(self.lang, "toast_no_desktop"))
            return
        shortcut = desktop_dir / "iOS6-6Plus-Toolkit.desktop"
        try:
            shortcut.write_text(content, encoding="utf-8")
            os.chmod(shortcut, 0o755)
            self._trust_desktop_file(shortcut)
            self.show_toast(tr(self.lang, "toast_shortcut_ok", path=str(shortcut)))
        except OSError as exc:
            self.show_toast(tr(self.lang, "toast_shortcut_err", err=str(exc)))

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

    def _update_header_badge(self, st: WorkspaceStatus) -> None:
        ctx = self.hdr_usb_badge.get_style_context()
        for c in ("badge-ok", "badge-warn", "badge-err", "badge-info"):
            ctx.remove_class(c)
        if st.fastcharge_loaded:
            ctx.add_class("badge-err")
            self.hdr_usb_badge.set_text(tr(self.lang, "hdr_usb_fastcharge"))
        elif st.usbmuxd_no_preflight and st.iproxy_port_open:
            ctx.add_class("badge-ok")
            self.hdr_usb_badge.set_text(tr(self.lang, "hdr_usb_ready", port=self.usb_port()))
        elif st.usbmuxd_no_preflight:
            ctx.add_class("badge-info")
            self.hdr_usb_badge.set_text(tr(self.lang, "hdr_usb_mux"))
        else:
            ctx.add_class("badge-info")
            self.hdr_usb_badge.set_text(f"N56AP • {st.active_layout.upper()}")

    def _apply_status(self, st: WorkspaceStatus) -> bool:
        self._scanning = False
        self._last_st = st
        for key in ("dashboard", "setup", "flash", "maint"):
            page = self._pages.get(key)
            if page is not None and hasattr(page, "refresh"):
                page.refresh(st)
        self._update_header_badge(st)
        return False


def main() -> int:
    app = Ios6ToolkitApp()
    return app.run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
