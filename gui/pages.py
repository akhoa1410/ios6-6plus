"""gui/pages.py — 7 clean, minimalist, light-themed bilingual workflow pages."""
from __future__ import annotations

import shlex
import shutil
import subprocess
from pathlib import Path

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from gui.backend import ROOT, WorkspaceStatus  # noqa: E402
from gui.i18n import tr  # noqa: E402
from gui.terminal_dock import TerminalDock  # noqa: E402


def _set_badge(lbl: Gtk.Label, text: str, kind: str) -> None:
    ctx = lbl.get_style_context()
    for c in ("badge-ok", "badge-warn", "badge-err", "badge-info"):
        ctx.remove_class(c)
    ctx.add_class(f"badge-{kind}")
    lbl.set_text(text)


def _flow_row(widgets: list[Gtk.Widget]) -> Gtk.FlowBox:
    fb = Gtk.FlowBox()
    fb.set_selection_mode(Gtk.SelectionMode.NONE)
    fb.set_row_spacing(8)
    fb.set_column_spacing(8)
    fb.set_homogeneous(False)
    fb.set_max_children_per_line(6)
    for w in widgets:
        fb.add(w)
    return fb


class _PageBase(Gtk.Box):
    """Base class providing clean widgets and instant EN/VI live re-translation."""

    def __init__(self, dock: TerminalDock, app_ctx, title_key: str, sub_key: str) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.dock = dock
        self.app_ctx = app_ctx
        self._lang: str = app_ctx.lang
        self._last_st: WorkspaceStatus | None = None
        self._bindings: list[tuple[Gtk.Widget, str, str]] = []

        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.body.get_style_context().add_class("page-container")
        self.body.pack_start(self._t_lbl(title_key, "page-title"), False, False, 0)
        self.body.pack_start(self._t_lbl(sub_key, "page-subtitle"), False, False, 0)
        sw.add(self.body)
        self.pack_start(sw, True, True, 0)

    def _bind(self, widget: Gtk.Widget, kind: str, key: str) -> Gtk.Widget:
        self._bindings.append((widget, kind, key))
        return widget

    def _t_lbl(self, key: str, css: str = "", xalign: float = 0.0, wrap: bool = True) -> Gtk.Label:
        w = Gtk.Label(label=tr(self._lang, key))
        w.set_xalign(xalign)
        w.set_line_wrap(wrap)
        if css:
            for cls in css.split():
                w.get_style_context().add_class(cls)
        self._bind(w, "text", key)
        return w

    def _raw_lbl(self, text: str, css: str = "", xalign: float = 0.0, wrap: bool = True) -> Gtk.Label:
        w = Gtk.Label(label=text)
        w.set_xalign(xalign)
        w.set_line_wrap(wrap)
        if css:
            for cls in css.split():
                w.get_style_context().add_class(cls)
        return w

    def _t_btn(self, key: str, cb, style: str = "action-btn", tip_key: str = "") -> Gtk.Button:
        b = Gtk.Button(label=tr(self._lang, key))
        b.get_style_context().add_class(style)
        self._bind(b, "label", key)
        if tip_key:
            b.set_tooltip_text(tr(self._lang, tip_key))
            self._bind(b, "tooltip", tip_key)
        b.connect("clicked", cb)
        return b

    def _card(self, title_key: str, desc_key: str = "", variant: str = "card") -> tuple[Gtk.Box, Gtk.Box]:
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        outer.get_style_context().add_class(variant)
        outer.pack_start(self._t_lbl(title_key, "card-title"), False, False, 0)
        if desc_key:
            outer.pack_start(self._t_lbl(desc_key, "card-desc"), False, False, 0)
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        outer.pack_start(inner, False, False, 0)
        return outer, inner

    def _open_path(self, path: Path) -> None:
        if not path.exists():
            self.app_ctx.show_toast(tr(self._lang, "toast_path_missing", path=str(path)))
            return
        opener = shutil.which("xdg-open")
        if opener:
            subprocess.Popen([opener, str(path)])

    def set_language(self, lang: str) -> None:
        self._lang = lang
        for widget, kind, key in self._bindings:
            val = tr(lang, key)
            if kind == "text" and isinstance(widget, Gtk.Label):
                widget.set_text(val)
            elif kind == "label":
                widget.set_label(val)
            elif kind == "tooltip":
                widget.set_tooltip_text(val)
            elif kind == "placeholder" and isinstance(widget, Gtk.Entry):
                widget.set_placeholder_text(val)
            elif kind == "title" and isinstance(widget, Gtk.FileChooserButton):
                widget.set_title(val)
        self._on_language_changed()
        if self._last_st is not None:
            self.refresh(self._last_st)

    def _on_language_changed(self) -> None:
        pass

    def refresh(self, st: WorkspaceStatus) -> None:
        self._last_st = st


# ---------------------------------------------------------------------------
# Page 1: Overview / Dashboard
# ---------------------------------------------------------------------------

class DashboardPage(_PageBase):
    def __init__(self, dock: TerminalDock, app_ctx) -> None:
        super().__init__(dock, app_ctx, "p1_title", "p1_sub")

        # Compact Beginner Guide Callout Card
        cg = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        cg.get_style_context().add_class("card-info")
        cg_txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        cg_txt.pack_start(self._t_lbl("p1_guide_title", "card-title"), False, False, 0)
        cg_txt.pack_start(self._t_lbl("p1_guide_desc", "card-desc"), False, False, 0)
        cg.pack_start(cg_txt, True, True, 0)
        btn_wiz = self._t_btn("btn_open_guide_wizard", lambda *_: app_ctx.open_guide(0), "btn-primary")
        btn_wiz.set_valign(Gtk.Align.CENTER)
        cg.pack_end(btn_wiz, False, False, 0)
        self.body.pack_start(cg, False, False, 0)

        # Card 1: Status Grid
        c1, b1 = self._card("p1_c1_title", "p1_c1_desc")
        grid = Gtk.Grid(column_spacing=16, row_spacing=8)
        self._badges: dict[str, Gtk.Label] = {}
        rows = [
            ("boot", "row_boot"),
            ("rootfs", "row_rootfs"),
            ("bins", "row_bins"),
            ("ipsw", "row_ipsw"),
            ("keys", "row_keys"),
            ("tools", "row_tools"),
            ("usb", "row_usb"),
        ]
        for idx, (k, lbl_key) in enumerate(rows):
            l_name = self._t_lbl(lbl_key, "card-desc")
            l_name.set_hexpand(True)
            badge = self._raw_lbl(tr(self._lang, "badge_scanning"), "badge-info", xalign=0.5, wrap=False)
            grid.attach(l_name, 0, idx, 1, 1)
            grid.attach(badge, 1, idx, 1, 1)
            self._badges[k] = badge
        b1.pack_start(grid, False, False, 0)
        self.body.pack_start(c1, False, False, 0)

        # Card 2: Daily Quick Actions
        c2, b2 = self._card("p1_c2_title", "p1_c2_desc")
        b2.pack_start(
            _flow_row([
                self._t_btn("btn_boot_full", lambda *_: dock.run_main("./ios6-6plus.sh boot"), "btn-primary"),
                self._t_btn("btn_boot_min", lambda *_: dock.run_main("./ios6-6plus.sh boot-minimal"), "action-btn"),
                self._t_btn("btn_open_ssh", lambda *_: app_ctx.open_ssh_default(), "btn-success"),
                self._t_btn("btn_check_dfu", lambda *_: dock.run_main("./work/tools_bin/irecovery -q"), "action-btn"),
                self._t_btn(
                    "btn_rm_fastcharge",
                    lambda *_: dock.run_main("sudo modprobe -r apple_mfi_fastcharge && echo '[OK] apple_mfi_fastcharge unloaded'"),
                    "action-btn",
                ),
                self._t_btn("btn_cli_status", lambda *_: dock.run_main("./ios6-6plus.sh status"), "action-btn"),
            ]),
            False, False, 0,
        )
        self.body.pack_start(c2, False, False, 0)

        # Card 3: Workspace Shortcuts
        c3, b3 = self._card("p1_c3_title", "p1_c3_desc")
        desktop_guide = Path.home() / "Desktop/HUONG_DAN_CAI_VA_BOOT_IOS6_IPHONE_6PLUS.txt"
        b3.pack_start(
            _flow_row([
                self._t_btn("btn_open_root", lambda *_: self._open_path(ROOT), "action-btn"),
                self._t_btn("btn_open_logs", lambda *_: self._open_path(ROOT / "logs"), "action-btn"),
                self._t_btn("btn_open_guide", lambda *_: self._open_path(desktop_guide), "action-btn"),
                self._t_btn("btn_make_shortcut", lambda *_: app_ctx.install_desktop_shortcut(), "action-btn"),
            ]),
            False, False, 0,
        )
        self.body.pack_start(c3, False, False, 0)

    def refresh(self, st: WorkspaceStatus) -> None:
        super().refresh(st)
        lang = self._lang
        _set_badge(
            self._badges["boot"],
            tr(lang, "badge_boot_fmt", ok=st.boot_ok, total=st.boot_total, layout=st.active_layout.upper()),
            "ok" if st.boot_ok == st.boot_total else "warn",
        )
        if st.rootfs_ok:
            _set_badge(self._badges["rootfs"], tr(lang, "badge_rootfs_ok", mib=st.rootfs_size_mib), "ok")
        else:
            _set_badge(self._badges["rootfs"], tr(lang, "badge_rootfs_no"), "warn")

        _set_badge(
            self._badges["bins"],
            tr(lang, "badge_bins_fmt", ok=st.bins_ok, total=st.bins_total),
            "ok" if st.bins_ok == st.bins_total else "warn",
        )
        ipsw_ok = sum(1 for _, _, ok, _ in st.ipsw_items if ok)
        _set_badge(
            self._badges["ipsw"],
            tr(lang, "badge_ipsw_fmt", ok=ipsw_ok, total=len(st.ipsw_items)),
            "ok" if ipsw_ok == len(st.ipsw_items) else "warn",
        )
        _set_badge(
            self._badges["keys"],
            tr(lang, "badge_keys_fmt", filled=st.keys_filled, im4m=tr(lang, "st_ok" if st.im4m_ok else "st_missing")),
            "ok" if (st.keys_filled >= 5 and st.im4m_ok) else "warn",
        )
        _set_badge(
            self._badges["tools"],
            tr(
                lang,
                "badge_tools_fmt",
                venv=tr(lang, "st_ok" if st.venv_ok else "st_missing"),
                r=st.repos_ok,
                rt=st.repos_total,
                t=st.tools_ok,
                tt=st.tools_total,
            ),
            "ok" if (st.venv_ok and st.repos_ok == st.repos_total and st.tools_ok == st.tools_total) else "warn",
        )

        if st.fastcharge_loaded:
            _set_badge(self._badges["usb"], tr(lang, "usb_fastcharge"), "err")
        elif st.usbmuxd_no_preflight and st.iproxy_port_open:
            _set_badge(self._badges["usb"], tr(lang, "usb_ready"), "ok")
        elif st.usbmuxd_no_preflight:
            _set_badge(self._badges["usb"], tr(lang, "usb_mux_only"), "info")
        elif st.usbmuxd_running:
            _set_badge(self._badges["usb"], tr(lang, "usb_default"), "info")
        else:
            _set_badge(self._badges["usb"], tr(lang, "usb_off"), "warn")


# ---------------------------------------------------------------------------
# Page 2: Boot & SSH
# ---------------------------------------------------------------------------

class BootSshPage(_PageBase):
    def __init__(self, dock: TerminalDock, app_ctx) -> None:
        super().__init__(dock, app_ctx, "p2_title", "p2_sub")
        self._dfu_timer_id: int | None = None
        self._dfu_sec = 0
        self._dfu_state = "ready"  # ready | stopped | running | done

        # Section 1: DFU Timer Helper
        c_dfu, b_dfu = self._card("p2_c1_title", "p2_c1_desc")
        self.dfu_label = self._raw_lbl(tr(self._lang, "dfu_ready"), "dfu-timer-big")
        self.dfu_bar = Gtk.ProgressBar()
        self.dfu_bar.set_fraction(0.0)
        b_dfu.pack_start(self.dfu_label, False, False, 0)
        b_dfu.pack_start(self.dfu_bar, False, False, 0)
        b_dfu.pack_start(
            _flow_row([
                self._t_btn("btn_dfu_start", self._start_dfu_timer, "btn-primary"),
                self._t_btn("btn_dfu_stop", self._stop_dfu_timer, "action-btn"),
                self._t_btn("btn_check_dfu", lambda *_: dock.run_main("./work/tools_bin/irecovery -q"), "action-btn"),
            ]),
            False, False, 0,
        )
        self.body.pack_start(c_dfu, False, False, 0)

        # Section 2: Tethered Boot
        c_boot, b_boot = self._card("p2_c2_title", "p2_c2_desc")
        lay_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        lay_row.pack_start(self._t_lbl("lbl_layout", "card-desc", wrap=False), False, False, 0)
        self.layout_combo = Gtk.ComboBoxText()
        self._populate_layout_combo("auto")
        lay_row.pack_start(self.layout_combo, False, False, 0)
        b_boot.pack_start(lay_row, False, False, 0)

        b_boot.pack_start(
            _flow_row([
                self._t_btn("btn_boot_full_long", lambda *_: self._run_boot("boot"), "btn-primary"),
                self._t_btn("btn_boot_min_long", lambda *_: self._run_boot("boot-minimal"), "action-btn"),
                self._t_btn("btn_boot_ramdisk", lambda *_: dock.run_main("./ios6-6plus.sh ramdisk"), "action-btn"),
            ]),
            False, False, 0,
        )
        self.body.pack_start(c_boot, False, False, 0)

        # Section 3: USB Tunnel (Tab 2 & Tab 3) + SSH Shell
        c_ssh, b_ssh = self._card("p2_c3_title", "p2_c3_desc")
        b_ssh.pack_start(
            _flow_row([
                self._t_btn("btn_start_mux", lambda *_: dock.start_usbmuxd_no_preflight(), "btn-primary"),
                self._t_btn("btn_start_iproxy", lambda *_: dock.start_iproxy(self.app_ctx.usb_port()), "btn-primary"),
                self._t_btn("btn_stop_iproxy", lambda *_: dock.stop_iproxy(), "action-btn"),
                self._t_btn("btn_restore_mux", lambda *_: dock.restore_system_usbmuxd(), "action-btn"),
            ]),
            False, False, 0,
        )

        cfg_grid = Gtk.Grid(column_spacing=10, row_spacing=8)
        cfg_grid.attach(self._t_lbl("lbl_usb_port", "card-desc", wrap=False), 0, 0, 1, 1)
        self.usb_port_entry = Gtk.Entry()
        self.usb_port_entry.set_width_chars(8)
        self.usb_port_entry.set_text(app_ctx.prefs.get("usb_port", "2222"))
        self.usb_port_entry.connect("changed", self._on_prefs_changed)
        cfg_grid.attach(self.usb_port_entry, 1, 0, 1, 1)

        cfg_grid.attach(self._t_lbl("lbl_wifi_ip", "card-desc", wrap=False), 2, 0, 1, 1)
        self.wifi_host_entry = Gtk.Entry()
        self.wifi_host_entry.set_placeholder_text(tr(self._lang, "ph_wifi_ip"))
        self._bind(self.wifi_host_entry, "placeholder", "ph_wifi_ip")
        self.wifi_host_entry.set_width_chars(18)
        self.wifi_host_entry.set_text(app_ctx.prefs.get("wifi_host", ""))
        self.wifi_host_entry.connect("changed", self._on_prefs_changed)
        cfg_grid.attach(self.wifi_host_entry, 3, 0, 1, 1)

        cfg_grid.attach(self._t_lbl("lbl_wifi_port", "card-desc", wrap=False), 4, 0, 1, 1)
        self.wifi_port_entry = Gtk.Entry()
        self.wifi_port_entry.set_width_chars(6)
        self.wifi_port_entry.set_text(app_ctx.prefs.get("wifi_port", "22"))
        self.wifi_port_entry.connect("changed", self._on_prefs_changed)
        cfg_grid.attach(self.wifi_port_entry, 5, 0, 1, 1)
        b_ssh.pack_start(cfg_grid, False, False, 0)

        b_ssh.pack_start(
            _flow_row([
                self._t_btn(
                    "btn_ssh_usb",
                    lambda *_: dock.run_main(f"./ios6-6plus.sh ssh localhost {shlex.quote(self.app_ctx.usb_port())}"),
                    "btn-success",
                ),
                self._t_btn("btn_ssh_wifi", self._open_wifi_ssh, "btn-success"),
            ]),
            False, False, 0,
        )
        self.body.pack_start(c_ssh, False, False, 0)

    def _populate_layout_combo(self, active_id: str) -> None:
        self.layout_combo.remove_all()
        self.layout_combo.append("auto", tr(self._lang, "lay_auto"))
        self.layout_combo.append("--gpt", tr(self._lang, "lay_gpt"))
        self.layout_combo.append("--lwvm", tr(self._lang, "lay_lwvm"))
        if not self.layout_combo.set_active_id(active_id):
            self.layout_combo.set_active(0)

    def _on_language_changed(self) -> None:
        active_id = self.layout_combo.get_active_id() or "auto"
        self._populate_layout_combo(active_id)
        if self._dfu_state == "ready":
            self.dfu_label.set_text(tr(self._lang, "dfu_ready"))
        elif self._dfu_state == "stopped":
            self.dfu_label.set_text(tr(self._lang, "dfu_stopped"))
        elif self._dfu_state == "done":
            self.dfu_label.set_text(tr(self._lang, "dfu_done"))

    def _on_prefs_changed(self, *_args) -> None:
        self.app_ctx.update_prefs(
            usb_port=self.usb_port_entry.get_text().strip() or "2222",
            wifi_host=self.wifi_host_entry.get_text().strip(),
            wifi_port=self.wifi_port_entry.get_text().strip() or "22",
        )

    def _run_boot(self, cmd_name: str) -> None:
        lay = self.layout_combo.get_active_id() or "auto"
        extra = "" if lay == "auto" else f" {lay}"
        self.dock.run_main(f"./ios6-6plus.sh {cmd_name}{extra}")

    def _open_wifi_ssh(self, *_args) -> None:
        host = self.wifi_host_entry.get_text().strip()
        port = self.wifi_port_entry.get_text().strip() or "22"
        if not host:
            self.app_ctx.show_toast(tr(self._lang, "toast_need_wifi_ip"))
            self.wifi_host_entry.grab_focus()
            return
        self.dock.run_main(f"./ios6-6plus.sh ssh {shlex.quote(host)} {shlex.quote(port)}")

    def start_dfu_timer(self, *_args) -> None:
        self._stop_dfu_timer()
        self._dfu_sec = 0
        self._dfu_state = "running"
        self._tick_dfu()
        self._dfu_timer_id = GLib.timeout_add_seconds(1, self._tick_dfu)

    def _start_dfu_timer(self, *_args) -> None:
        self.start_dfu_timer()

    def _stop_dfu_timer(self, *_args) -> None:
        if self._dfu_timer_id is not None:
            GLib.source_remove(self._dfu_timer_id)
            self._dfu_timer_id = None
        self._dfu_state = "stopped"
        self.dfu_label.set_text(tr(self._lang, "dfu_stopped"))
        self.dfu_bar.set_fraction(0.0)

    def _tick_dfu(self) -> bool:
        s = self._dfu_sec
        if s < 10:
            self.dfu_label.set_text(tr(self._lang, "dfu_step1", rem=10 - s))
            self.dfu_bar.set_fraction(s / 20.0)
        elif s < 20:
            self.dfu_label.set_text(tr(self._lang, "dfu_step2", rem=20 - s))
            self.dfu_bar.set_fraction(s / 20.0)
        else:
            self._dfu_state = "done"
            self.dfu_label.set_text(tr(self._lang, "dfu_done"))
            self.dfu_bar.set_fraction(1.0)
            self._dfu_timer_id = None
            return False
        self._dfu_sec += 1
        return True


# ---------------------------------------------------------------------------
# Page 3: Setup, IPSWs, Keys & IM4M
# ---------------------------------------------------------------------------

class SetupPage(_PageBase):
    def __init__(self, dock: TerminalDock, app_ctx) -> None:
        super().__init__(dock, app_ctx, "p3_title", "p3_sub")

        # Section 1: Env & Tools
        c1, b1 = self._card("p3_c1_title", "p3_c1_desc")
        apt_cmd = (
            "sudo apt update && sudo apt install -y git python3 python3-venv python3-pil python3-numpy "
            "clang lld p7zip-full dmg2img hfsprogs libplist-utils zstd curl sshpass libimobiledevice-utils usbmuxd pv openssl"
        )
        b1.pack_start(
            _flow_row([
                self._t_btn("btn_apt_deps", lambda *_: dock.run_main(apt_cmd), "action-btn"),
                self._t_btn("btn_run_setup", lambda *_: dock.run_main("./ios6-6plus.sh setup"), "btn-primary"),
                self._t_btn("btn_link_tools", lambda *_: dock.run_main("bash scripts/00_setup_missing_tools.sh"), "action-btn"),
            ]),
            False, False, 0,
        )
        self.body.pack_start(c1, False, False, 0)

        # Section 2: 4 Official Apple IPSWs
        c2, b2 = self._card("p3_c2_title", "p3_c2_desc")
        self.ipsw_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        b2.pack_start(self.ipsw_box, False, False, 0)
        b2.pack_start(
            _flow_row([
                self._t_btn("btn_dl_ipsw", lambda *_: dock.run_main("./ios6-6plus.sh download-ipsw"), "btn-primary"),
                self._t_btn("btn_open_ipsw", lambda *_: self._open_path(ROOT / "ipsw"), "action-btn"),
            ]),
            False, False, 0,
        )
        self.body.pack_start(c2, False, False, 0)

        # Section 3: Keys & IM4M
        c3, b3 = self._card("p3_c3_title", "p3_c3_desc")
        b3.pack_start(
            _flow_row([
                self._t_btn("btn_create_keys", self._create_keys_env, "action-btn"),
                self._t_btn("btn_edit_keys", lambda *_: self._open_path(ROOT / "boot/keys.env"), "action-btn"),
            ]),
            False, False, 0,
        )
        shsh_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        shsh_row.pack_start(self._t_lbl("lbl_shsh_opt", "card-desc", wrap=False), False, False, 0)
        self.shsh_chooser = Gtk.FileChooserButton(
            title=tr(self._lang, "shsh_dialog_title"),
            action=Gtk.FileChooserAction.OPEN,
        )
        self._bind(self.shsh_chooser, "title", "shsh_dialog_title")
        shsh_row.pack_start(self.shsh_chooser, True, True, 0)
        shsh_row.pack_start(self._t_btn("btn_fetch_im4m", self._run_fetch_im4m, "btn-primary"), False, False, 0)
        b3.pack_start(shsh_row, False, False, 0)
        self.body.pack_start(c3, False, False, 0)

    def _create_keys_env(self, *_args) -> None:
        self.app_ctx.create_keys_env()

    def _run_fetch_im4m(self, *_args) -> None:
        f = self.shsh_chooser.get_filename()
        if f:
            self.dock.run_main(f"./ios6-6plus.sh fetch-im4m {shlex.quote(f)}")
        else:
            self.dock.run_main("./ios6-6plus.sh fetch-im4m")

    def refresh(self, st: WorkspaceStatus) -> None:
        super().refresh(st)
        for ch in self.ipsw_box.get_children():
            self.ipsw_box.remove(ch)
        for fname, desc, ok, size_val in st.ipsw_items:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row.pack_start(self._raw_lbl(f"{fname}  ({desc})", "mono"), True, True, 0)
            if ok:
                txt = f"{size_val:.2f} GB"
            elif size_val >= 0:
                txt = tr(self._lang, "ipsw_partial", mb=size_val)
            else:
                txt = tr(self._lang, "ipsw_missing")
            row.pack_end(self._raw_lbl(txt, "badge-ok" if ok else "badge-warn", xalign=0.5, wrap=False), False, False, 0)
            self.ipsw_box.pack_start(row, False, False, 0)
        self.ipsw_box.show_all()


# ---------------------------------------------------------------------------
# Page 4: Build Bootchain, Kernel & RootFS
# ---------------------------------------------------------------------------

class BuildPage(_PageBase):
    def __init__(self, dock: TerminalDock, app_ctx) -> None:
        super().__init__(dock, app_ctx, "p4_title", "p4_sub")

        # Section 1: Full Build Pipelines
        c1, b1 = self._card("p4_c1_title", "p4_c1_desc")
        b1.pack_start(
            _flow_row([
                self._t_btn("btn_build_boot", lambda *_: dock.run_main("./ios6-6plus.sh build-boot"), "btn-primary"),
                self._t_btn("btn_build_rootfs", lambda *_: dock.run_main("./ios6-6plus.sh build-rootfs"), "btn-success"),
                self._t_btn("btn_build_rootfs_off", lambda *_: dock.run_main("./ios6-6plus.sh build-rootfs --offline"), "action-btn"),
            ]),
            False, False, 0,
        )
        self.body.pack_start(c1, False, False, 0)

        # Section 2: Individual Phases
        c2, b2 = self._card("p4_c2_title", "p4_c2_desc")
        b2.pack_start(
            _flow_row([
                self._t_btn("btn_s01", lambda *_: dock.run_main("./.venv/bin/python3 scripts/01_extract_n56.py"), "action-btn"),
                self._t_btn("btn_s02", lambda *_: dock.run_main("./.venv/bin/python3 scripts/02_build_bootchain_n56.py"), "action-btn"),
                self._t_btn("btn_s03", lambda *_: dock.run_main("bash scripts/03_build_ramdisk_n56.sh"), "action-btn"),
                self._t_btn("btn_s04a", lambda *_: dock.run_main("./.venv/bin/python3 scripts/04a_diff_a8_kernels.py"), "action-btn"),
                self._t_btn("btn_s04m", lambda *_: dock.run_main("./.venv/bin/python3 scripts/04_patch_kernel_n56.py --profile minimal"), "action-btn"),
                self._t_btn("btn_s04f", lambda *_: dock.run_main("./.venv/bin/python3 scripts/04_patch_kernel_n56.py --profile full --with-camera"), "action-btn"),
                self._t_btn("btn_s05", lambda *_: dock.run_main("./.venv/bin/python3 scripts/05_audit_kernel_n56.py --profile all"), "btn-primary"),
                self._t_btn("btn_bins", lambda *_: dock.run_main("./.venv/bin/python3 scripts/_build_n56_bins.py"), "btn-primary"),
            ]),
            False, False, 0,
        )
        self.body.pack_start(c2, False, False, 0)

        # Section 3: Independent RootFS Audit
        c3, b3 = self._card("p4_c3_title", "p4_c3_desc")
        b3.pack_start(
            _flow_row([
                self._t_btn("btn_s07", lambda *_: dock.run_main("sudo ./.venv/bin/python3 scripts/07_verify_rootfs.py"), "action-btn"),
            ]),
            False, False, 0,
        )
        self.body.pack_start(c3, False, False, 0)


# ---------------------------------------------------------------------------
# Page 5: Flash NAND
# ---------------------------------------------------------------------------

class FlashPage(_PageBase):
    def __init__(self, dock: TerminalDock, app_ctx) -> None:
        super().__init__(dock, app_ctx, "p5_title", "p5_sub")

        # Warning card
        cw, bw = self._card("p5_warn_title", "p5_warn_desc", variant="card-danger")
        self.flash_ready_lbl = self._raw_lbl(tr(self._lang, "badge_scanning"), "badge-info", xalign=0.5, wrap=False)
        bw.pack_start(self.flash_ready_lbl, False, False, 0)
        self.body.pack_start(cw, False, False, 0)

        # Guided 4-step workflow
        c1, b1 = self._card("p5_steps_title", "p5_steps_desc")
        b1.pack_start(
            _flow_row([
                self._t_btn("btn_f1", lambda *_: dock.run_main("./ios6-6plus.sh ramdisk"), "btn-primary"),
                self._t_btn("btn_f2", lambda *_: dock.start_usbmuxd_no_preflight(), "action-btn"),
                self._t_btn("btn_f3", lambda *_: dock.start_iproxy(self.app_ctx.usb_port()), "action-btn"),
                self._t_btn("btn_f4", self._confirm_and_flash, "btn-danger"),
            ]),
            False, False, 0,
        )
        b1.pack_start(
            _flow_row([
                self._t_btn("btn_f_fin", lambda *_: dock.run_main("bash scripts/08_flash_n56.sh --finalize-only"), "action-btn"),
                self._t_btn("btn_f_boot", lambda *_: dock.run_main("./ios6-6plus.sh boot"), "btn-success"),
            ]),
            False, False, 0,
        )
        self.body.pack_start(c1, False, False, 0)

    def _confirm_and_flash(self, *_args) -> None:
        self.app_ctx.confirm_and_flash(parent=self.app_ctx.window)

    def refresh(self, st: WorkspaceStatus) -> None:
        super().refresh(st)
        if st.rootfs_ok and st.boot_ok == st.boot_total:
            _set_badge(self.flash_ready_lbl, tr(self._lang, "flash_ready_ok", mib=st.rootfs_size_mib), "ok")
        else:
            _set_badge(self.flash_ready_lbl, tr(self._lang, "flash_ready_no"), "warn")


# ---------------------------------------------------------------------------
# Page 6: Maintenance, Tweaks, Cydia, SSH & Rescue
# ---------------------------------------------------------------------------

class MaintenancePage(_PageBase):
    def __init__(self, dock: TerminalDock, app_ctx) -> None:
        super().__init__(dock, app_ctx, "p6_title", "p6_sub")

        # Connection Target Bar
        ct, bt = self._card("p6_target_title", "p6_target_desc")
        trow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        self.rb_usb = Gtk.RadioButton.new_with_label_from_widget(None, tr(self._lang, "rb_usb"))
        self._bind(self.rb_usb, "label", "rb_usb")
        self.rb_wifi = Gtk.RadioButton.new_with_label_from_widget(self.rb_usb, tr(self._lang, "rb_wifi"))
        self._bind(self.rb_wifi, "label", "rb_wifi")
        trow.pack_start(self.rb_usb, False, False, 0)
        trow.pack_start(self.rb_wifi, False, False, 0)
        bt.pack_start(trow, False, False, 0)
        self.body.pack_start(ct, False, False, 0)

        # Section 1: UI v3.7, Native AppSync v2 & Video
        c1, b1 = self._card("p6_c1_title", "p6_c1_desc")
        b1.pack_start(
            _flow_row([
                self._t_btn("btn_ui_live", lambda *_: self._run_target("./ios6-6plus.sh ui-fix"), "btn-primary"),
                self._t_btn("btn_ui_rd", lambda *_: dock.run_main("./ios6-6plus.sh ui-fix --ramdisk"), "action-btn"),
                self._t_btn("btn_appsync", lambda *_: self._run_target("./ios6-6plus.sh install-appsync"), "btn-success"),
                self._t_btn("btn_fix_vid", lambda *_: self._run_target("./ios6-6plus.sh fix-video"), "action-btn"),
                self._t_btn("btn_chk_vid", lambda *_: dock.run_main("bash scripts/12_rescue_cydia_n56.sh --check-video"), "action-btn"),
            ]),
            False, False, 0,
        )
        self.body.pack_start(c1, False, False, 0)

        # Section 2: Cydia & 4 KB Tweaks
        c2, b2 = self._card("p6_c2_title", "p6_c2_desc")
        b2.pack_start(
            _flow_row([
                self._t_btn("btn_cydia_live", lambda *_: self._run_target("./ios6-6plus.sh fix-cydia"), "btn-primary"),
                self._t_btn("btn_cydia_dfu", lambda *_: dock.run_main("./ios6-6plus.sh fix-cydia --dfu"), "btn-primary"),
                self._t_btn("btn_cydia_insp", lambda *_: self._run_target("./ios6-6plus.sh fix-cydia --inspect"), "action-btn"),
                self._t_btn("btn_cydia_rev", lambda *_: self._run_target("./ios6-6plus.sh fix-cydia --revert"), "action-btn"),
            ]),
            False, False, 0,
        )
        self.body.pack_start(c2, False, False, 0)

        # Section 3: OpenSSH 6.7p1
        c3, b3 = self._card("p6_c3_title", "p6_c3_desc")
        b3.pack_start(
            _flow_row([
                self._t_btn("btn_ssh_fix", lambda *_: self._run_target("./ios6-6plus.sh fix-ssh"), "btn-primary"),
                self._t_btn("btn_ssh_dfu", lambda *_: dock.run_main("./ios6-6plus.sh fix-ssh --dfu"), "btn-primary"),
                self._t_btn("btn_ssh_insp", lambda *_: self._run_target("./ios6-6plus.sh fix-ssh --inspect"), "action-btn"),
            ]),
            False, False, 0,
        )
        self.body.pack_start(c3, False, False, 0)

        # Section 4: Modern Root CA Certificates & Profile Installer (tlsroot fix)
        c3b, b3b = self._card("p6_c3b_title", "p6_c3b_desc")
        b3b.pack_start(
            _flow_row([
                self._t_btn("btn_certs_live", lambda *_: self._run_target("./ios6-6plus.sh fix-certs"), "btn-success"),
                self._t_btn("btn_certs_dfu", lambda *_: dock.run_main("./ios6-6plus.sh fix-certs --dfu"), "btn-primary"),
                self._t_btn("btn_certs_insp", lambda *_: self._run_target("./ios6-6plus.sh fix-certs --inspect"), "action-btn"),
            ]),
            False, False, 0,
        )
        self.body.pack_start(c3b, False, False, 0)

        # Section 5: Ramdisk Rescue & Debug Logs
        c4, b4 = self._card("p6_c4_title", "p6_c4_desc", variant="card-warn")
        b4.pack_start(
            _flow_row([
                self._t_btn("btn_res_insp", lambda *_: dock.run_main("./ios6-6plus.sh rescue --inspect"), "action-btn"),
                self._t_btn("btn_res_fix", lambda *_: dock.run_main("./ios6-6plus.sh rescue --fix"), "btn-primary"),
                self._t_btn("btn_res_all", lambda *_: dock.run_main("./ios6-6plus.sh rescue --fix-all"), "btn-danger"),
                self._t_btn("btn_res_dpkg", lambda *_: self._run_target("./ios6-6plus.sh rescue --restore-dpkg"), "action-btn"),
                self._t_btn("btn_logs", lambda *_: dock.run_main("./ios6-6plus.sh logs"), "btn-success"),
                self._t_btn("btn_open_logs", lambda *_: self._open_path(ROOT / "logs"), "action-btn"),
            ]),
            False, False, 0,
        )
        self.logs_label = self._raw_lbl(tr(self._lang, "logs_empty"), "mono")
        b4.pack_start(self.logs_label, False, False, 0)
        self.body.pack_start(c4, False, False, 0)

    def _run_target(self, base_cmd: str) -> None:
        if self.rb_wifi.get_active():
            host = self.app_ctx.wifi_host()
            port = self.app_ctx.wifi_port()
            if not host:
                self.app_ctx.show_toast(tr(self._lang, "toast_need_wifi_ip"))
                return
            self.dock.run_main(f"{base_cmd} --host {shlex.quote(host)} --port {shlex.quote(port)}")
        else:
            port = self.app_ctx.usb_port()
            if port and port != "2222":
                self.dock.run_main(f"{base_cmd} --host localhost --port {shlex.quote(port)}")
            else:
                self.dock.run_main(base_cmd)

    def refresh(self, st: WorkspaceStatus) -> None:
        super().refresh(st)
        if st.recent_logs:
            self.logs_label.set_text(tr(self._lang, "logs_recent", items=", ".join(st.recent_logs[:5])))
        else:
            self.logs_label.set_text(tr(self._lang, "logs_empty"))


# ---------------------------------------------------------------------------
# Page 7: Credits & About
# ---------------------------------------------------------------------------

class CreditsPage(_PageBase):
    REPO_URL = "https://github.com/akhoa1410/ios6-6plus"

    def __init__(self, dock: TerminalDock, app_ctx) -> None:
        super().__init__(dock, app_ctx, "p7_title", "p7_sub")

        # Card 1: Project Owner (akhoa1410) & Antigravity Assistance
        c1, b1 = self._card("p7_c1_title", variant="card-info")
        l1 = self._t_lbl("p7_c1_body", "guide-body")
        l1.set_selectable(True)
        b1.pack_start(l1, False, False, 0)
        b1.pack_start(
            _flow_row([
                self._t_btn("btn_open_github", lambda *_: self._open_url(self.REPO_URL), "btn-primary"),
                self._t_btn("btn_open_readme", lambda *_: self._open_path(ROOT / "README.md"), "action-btn"),
                self._t_btn("btn_open_license", lambda *_: self._open_path(ROOT / "LICENSE"), "action-btn"),
            ]),
            False, False, 0,
        )
        self.body.pack_start(c1, False, False, 0)

        # Card 2: Upstream iOS 6 / A8 Projects
        c2, b2 = self._card("p7_c2_title")
        l2 = self._t_lbl("p7_c2_body", "guide-body")
        l2.set_selectable(True)
        b2.pack_start(l2, False, False, 0)
        self.body.pack_start(c2, False, False, 0)

        # Card 3: Core Exploit, Crypto, Jailbreak & Linux Tooling
        c3, b3 = self._card("p7_c3_title")
        l3 = self._t_lbl("p7_c3_body", "guide-body")
        l3.set_selectable(True)
        b3.pack_start(l3, False, False, 0)
        self.body.pack_start(c3, False, False, 0)

        # Card 4: Original N56AP Engineering & License
        c4, b4 = self._card("p7_c4_title")
        l4 = self._t_lbl("p7_c4_body", "guide-body")
        l4.set_selectable(True)
        b4.pack_start(l4, False, False, 0)
        self.body.pack_start(c4, False, False, 0)

    def _open_url(self, url: str) -> None:
        opener = shutil.which("xdg-open")
        if opener:
            subprocess.Popen([opener, url])

