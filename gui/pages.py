"""gui/pages.py — 6 modular workflow pages for ios6-6plus native GTK3 toolkit."""
from __future__ import annotations

import shlex
import shutil
import subprocess
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from gui.backend import ROOT, WorkspaceStatus  # noqa: E402
from gui.terminal_dock import TerminalDock  # noqa: E402


# ---------------------------------------------------------------------------
# UI Helper Builders
# ---------------------------------------------------------------------------

def _lbl(text: str, css: str = "", xalign: float = 0.0, wrap: bool = True) -> Gtk.Label:
    w = Gtk.Label(label=text)
    w.set_xalign(xalign)
    w.set_line_wrap(wrap)
    if css:
        for cls in css.split():
            w.get_style_context().add_class(cls)
    return w


def _btn(label: str, cb, style: str = "action-btn", tooltip: str = "") -> Gtk.Button:
    b = Gtk.Button(label=label)
    b.get_style_context().add_class(style)
    if tooltip:
        b.set_tooltip_text(tooltip)
    b.connect("clicked", cb)
    return b


def _card(title: str, desc: str = "", variant: str = "card") -> tuple[Gtk.Box, Gtk.Box]:
    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    outer.get_style_context().add_class(variant)
    outer.pack_start(_lbl(title, "card-title"), False, False, 0)
    if desc:
        outer.pack_start(_lbl(desc, "card-desc"), False, False, 0)
    body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    outer.pack_start(body, False, False, 0)
    return outer, body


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


def _scroll_page(title: str, subtitle: str) -> tuple[Gtk.ScrolledWindow, Gtk.Box]:
    sw = Gtk.ScrolledWindow()
    sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    box.get_style_context().add_class("page-container")
    box.pack_start(_lbl(title, "page-title"), False, False, 0)
    box.pack_start(_lbl(subtitle, "page-subtitle"), False, False, 0)
    sw.add(box)
    return sw, box


def _set_badge(lbl: Gtk.Label, text: str, kind: str) -> None:
    ctx = lbl.get_style_context()
    for c in ("badge-ok", "badge-warn", "badge-err", "badge-info"):
        ctx.remove_class(c)
    ctx.add_class(f"badge-{kind}")
    lbl.set_text(text)


def _open_path(path: Path) -> None:
    opener = shutil.which("xdg-open")
    if opener and path.exists():
        subprocess.Popen([opener, str(path)])


# ---------------------------------------------------------------------------
# Page 1: Dashboard
# ---------------------------------------------------------------------------

class DashboardPage(Gtk.Box):
    def __init__(self, dock: TerminalDock, app_ctx) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.dock = dock
        self.app_ctx = app_ctx
        sw, box = _scroll_page(
            "Tổng quan hệ thống — iPhone 6 Plus (N56AP)",
            "iPhone7,1 • Apple A8 (T7000, CPID 0x7000) • 4 KB Page Size thật • no-SEP • Native Linux Mint x86_64",
        )
        self.pack_start(sw, True, True, 0)

        # Card 1: Status Grid
        c1, b1 = _card(
            "1. Trạng thái thành phần dự án & USB Linux",
            "Tự động quét chỉ-đọc (không gọi sudo hay irecovery nền để tránh nhiễu USB checkm8).",
        )
        grid = Gtk.Grid(column_spacing=16, row_spacing=8)
        self._badges: dict[str, Gtk.Label] = {}
        rows = [
            ("boot", "Bootchain, Ramdisk & Kernels (out/boot/)"),
            ("rootfs", "Ảnh hệ thống Hybrid RootFS (out/rootfs_n56.dmg)"),
            ("bins", "10 Binary N56AP (UI v3.4, 4KB tweaks, BearSSL HTTPS)"),
            ("ipsw", "4 file IPSW gốc Apple (ipsw/)"),
            ("keys", "Khóa giải mã (boot/keys.env) & Ticket (boot/IM4M.n56)"),
            ("tools", "Môi trường .venv, 4 Repos & 10 công cụ Linux"),
            ("usb", "Trạng thái USB Linux (usbmuxd / iproxy / fastcharge)"),
        ]
        for idx, (k, label) in enumerate(rows):
            l_name = _lbl(label, "card-desc")
            l_name.set_hexpand(True)
            badge = _lbl("Đang quét...", "badge-info", xalign=0.5, wrap=False)
            grid.attach(l_name, 0, idx, 1, 1)
            grid.attach(badge, 1, idx, 1, 1)
            self._badges[k] = badge
        b1.pack_start(grid, False, False, 0)
        box.pack_start(c1, False, False, 0)

        # Card 2: Quick Daily Actions
        c2, b2 = _card(
            "2. Thao tác nhanh hay dùng hàng ngày",
            "Mọi lệnh chạy trực tiếp trong Console Chính phía dưới (hỗ trợ đầy đủ mật khẩu sudo & tương tác).",
        )
        b2.pack_start(
            _flow_row([
                _btn("🚀 Boot iOS 6 (FULL)", lambda *_: dock.run_main("./ios6-6plus.sh boot"), "btn-primary"),
                _btn("🛟 Boot Minimal", lambda *_: dock.run_main("./ios6-6plus.sh boot-minimal"), "action-btn"),
                _btn("💻 Mở SSH Root Shell", lambda *_: app_ctx.open_ssh_default(), "btn-success"),
                _btn("🔍 Quét DFU/Recovery", lambda *_: dock.run_main("./work/tools_bin/irecovery -q"), "action-btn"),
                _btn("⚡ Gỡ apple_mfi_fastcharge", lambda *_: dock.run_main("sudo modprobe -r apple_mfi_fastcharge && echo '[OK] Da go module fastcharge'"), "action-btn"),
                _btn("📋 Status chi tiết", lambda *_: dock.run_main("./ios6-6plus.sh status"), "action-btn"),
            ]),
            False, False, 0,
        )
        box.pack_start(c2, False, False, 0)

        # Card 3: Folders, Guides & Shortcut
        c3, b3 = _card(
            "3. Thư mục, Tài liệu & Shortcut Desktop",
            "Mở nhanh các thư mục làm việc hoặc tạo biểu tượng ứng dụng ngay ngoài màn hình chính Linux Mint.",
        )
        desktop_guide = Path.home() / "Desktop/HUONG_DAN_CAI_VA_BOOT_IOS6_IPHONE_6PLUS.txt"
        b3.pack_start(
            _flow_row([
                _btn("📂 Mở thư mục dự án", lambda *_: _open_path(ROOT), "action-btn"),
                _btn("📂 Mở thư mục logs/", lambda *_: _open_path(ROOT / "logs"), "action-btn"),
                _btn("📖 Mở hướng dẫn Desktop (.txt)", lambda *_: _open_path(desktop_guide), "action-btn"),
                _btn("🖥 Tạo Shortcut ngoài Desktop", lambda *_: app_ctx.install_desktop_shortcut(), "action-btn"),
            ]),
            False, False, 0,
        )
        box.pack_start(c3, False, False, 0)

    def refresh(self, st: WorkspaceStatus) -> None:
        _set_badge(self._badges["boot"], f"{st.boot_ok}/{st.boot_total} IMG4 ({st.active_layout.upper()})", "ok" if st.boot_ok == st.boot_total else "warn")
        if st.rootfs_ok:
            _set_badge(self._badges["rootfs"], f"Sẵn sàng ({st.rootfs_size_mib:.0f} MiB)", "ok")
        else:
            _set_badge(self._badges["rootfs"], "Chưa build", "warn")
        _set_badge(self._badges["bins"], f"{st.bins_ok}/{st.bins_total} binaries", "ok" if st.bins_ok == st.bins_total else "warn")
        ipsw_ok = sum(1 for _, _, ok, _ in st.ipsw_items if ok)
        _set_badge(self._badges["ipsw"], f"{ipsw_ok}/{len(st.ipsw_items)} IPSW đầy đủ", "ok" if ipsw_ok == len(st.ipsw_items) else "warn")
        k_txt = f"Keys {st.keys_filled}/5 • IM4M {'OK' if st.im4m_ok else 'Thiếu'}"
        _set_badge(self._badges["keys"], k_txt, "ok" if (st.keys_filled >= 5 and st.im4m_ok) else "warn")
        t_txt = f"venv {'OK' if st.venv_ok else 'Thiếu'} • Repos {st.repos_ok}/{st.repos_total} • Tools {st.tools_ok}/{st.tools_total}"
        _set_badge(self._badges["tools"], t_txt, "ok" if (st.venv_ok and st.repos_ok == st.repos_total and st.tools_ok == st.tools_total) else "warn")

        if st.fastcharge_loaded:
            _set_badge(self._badges["usb"], "CẢNH BÁO: apple_mfi_fastcharge đang bật!", "err")
        elif st.usbmuxd_no_preflight and st.iproxy_port_open:
            _set_badge(self._badges["usb"], "usbmuxd --no-preflight + iproxy SẴN SÀNG", "ok")
        elif st.usbmuxd_no_preflight:
            _set_badge(self._badges["usb"], "usbmuxd --no-preflight đang chạy (chưa mở iproxy)", "info")
        elif st.usbmuxd_running:
            _set_badge(self._badges["usb"], "usbmuxd mặc định (đủ cho Boot; cần --no-preflight cho USB SSH)", "info")
        else:
            _set_badge(self._badges["usb"], "usbmuxd đang tắt", "warn")


# ---------------------------------------------------------------------------
# Page 2: Daily Boot, DFU Timer & SSH
# ---------------------------------------------------------------------------

class BootSshPage(Gtk.Box):
    def __init__(self, dock: TerminalDock, app_ctx) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.dock = dock
        self.app_ctx = app_ctx
        self._dfu_timer_id: int | None = None
        self._dfu_sec = 0

        sw, box = _scroll_page(
            "Boot Tethered hàng ngày, DFU & Kết nối SSH",
            "Boot lại iOS 6 sau mỗi lần tắt nguồn (~20 giây, không mất dữ liệu) và quản lý cầu nối USB/Wi-Fi SSH.",
        )
        self.pack_start(sw, True, True, 0)

        # Section 1: DFU Timer Helper
        c_dfu, b_dfu = _card(
            "1. Trợ lý đếm giờ vào DFU (iPhone 6 Plus: 10s Nguồn+Home → 10s Home)",
            "Cắm cáp USB-A → Lightning trực tiếp vào máy tính trước khi bấm bắt đầu.",
        )
        dfu_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.dfu_label = _lbl("Sẵn sàng đếm ngược DFU", "dfu-timer-big")
        self.dfu_bar = Gtk.ProgressBar()
        self.dfu_bar.set_fraction(0.0)
        b_dfu.pack_start(self.dfu_label, False, False, 0)
        b_dfu.pack_start(self.dfu_bar, False, False, 0)
        dfu_row.pack_start(_btn("⏱ Bắt đầu đếm DFU (20s)", self._start_dfu_timer, "btn-primary"), False, False, 0)
        dfu_row.pack_start(_btn("⏹ Dừng đếm", self._stop_dfu_timer, "action-btn"), False, False, 0)
        dfu_row.pack_start(_btn("🔍 Kiểm tra máy đã vào DFU chưa (irecovery -q)", lambda *_: dock.run_main("./work/tools_bin/irecovery -q"), "action-btn"), False, False, 0)
        b_dfu.pack_start(dfu_row, False, False, 0)
        box.pack_start(c_dfu, False, False, 0)

        # Section 2: Tethered Boot
        c_boot, b_boot = _card(
            "2. Nạp chuỗi Boot Tethered (DFU → iOS 6.1.4 / SSH Ramdisk)",
            "Bản FULL bật đủ GPU, Wi-Fi, Bluetooth, Cảm ứng Sleep/Wake, Camera trước/sau, H.264, Cydia & OpenSSH.",
        )
        lay_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        lay_row.pack_start(_lbl("Layout phân vùng:", "card-desc", wrap=False), False, False, 0)
        self.layout_combo = Gtk.ComboBoxText()
        self.layout_combo.append("auto", "Tự động (theo work/flash_n56/active_layout)")
        self.layout_combo.append("--gpt", "Clean GPT (rd=disk0s2)")
        self.layout_combo.append("--lwvm", "LwVM iOS 10 (rd=disk0s1s1)")
        self.layout_combo.set_active(0)
        lay_row.pack_start(self.layout_combo, False, False, 0)
        b_boot.pack_start(lay_row, False, False, 0)

        b_boot.pack_start(
            _flow_row([
                _btn("🚀 Boot iOS 6 — FULL (Hàng ngày)", lambda *_: self._run_boot("boot"), "btn-primary"),
                _btn("🛟 Boot iOS 6 — MINIMAL (Cứu hộ)", lambda *_: self._run_boot("boot-minimal"), "action-btn"),
                _btn("🧪 Boot SSH Ramdisk (chạy RAM, không ghi NAND)", lambda *_: dock.run_main("./ios6-6plus.sh ramdisk"), "action-btn"),
            ]),
            False, False, 0,
        )
        box.pack_start(c_boot, False, False, 0)

        # Section 3: USB Tunnel (Tab 2 & Tab 3) + SSH Shell
        c_ssh, b_ssh = _card(
            "3. Quản lý Cầu nối USB (Tab 2 usbmuxd / Tab 3 iproxy) & Mở SSH",
            "Không cần mở 3 cửa sổ Terminal thủ công nữa — bấm nút để chạy thẳng trong Tab 2 và Tab 3 bên dưới!",
        )
        b_ssh.pack_start(
            _flow_row([
                _btn("▶ Tab 2: Bật usbmuxd --no-preflight", lambda *_: dock.start_usbmuxd_no_preflight(), "btn-primary"),
                _btn("▶ Tab 3: Bật iproxy", lambda *_: dock.start_iproxy(self.app_ctx.usb_port()), "btn-primary"),
                _btn("⏹ Dừng iproxy", lambda *_: dock.stop_iproxy(), "action-btn"),
                _btn("♻ Khôi phục usbmuxd hệ thống", lambda *_: dock.restore_system_usbmuxd(), "action-btn"),
            ]),
            False, False, 0,
        )

        # USB / Wi-Fi Target Config
        cfg_grid = Gtk.Grid(column_spacing=10, row_spacing=8)
        cfg_grid.attach(_lbl("Cổng USB iproxy:", "card-desc", wrap=False), 0, 0, 1, 1)
        self.usb_port_entry = Gtk.Entry()
        self.usb_port_entry.set_width_chars(8)
        self.usb_port_entry.set_text(app_ctx.prefs.get("usb_port", "2222"))
        self.usb_port_entry.connect("changed", self._on_prefs_changed)
        cfg_grid.attach(self.usb_port_entry, 1, 0, 1, 1)

        cfg_grid.attach(_lbl("IP Wi-Fi iPhone (tùy chọn):", "card-desc", wrap=False), 2, 0, 1, 1)
        self.wifi_host_entry = Gtk.Entry()
        self.wifi_host_entry.set_placeholder_text("VD: 192.168.1.50")
        self.wifi_host_entry.set_width_chars(18)
        self.wifi_host_entry.set_text(app_ctx.prefs.get("wifi_host", ""))
        self.wifi_host_entry.connect("changed", self._on_prefs_changed)
        cfg_grid.attach(self.wifi_host_entry, 3, 0, 1, 1)

        cfg_grid.attach(_lbl("Cổng Wi-Fi:", "card-desc", wrap=False), 4, 0, 1, 1)
        self.wifi_port_entry = Gtk.Entry()
        self.wifi_port_entry.set_width_chars(6)
        self.wifi_port_entry.set_text(app_ctx.prefs.get("wifi_port", "22"))
        self.wifi_port_entry.connect("changed", self._on_prefs_changed)
        cfg_grid.attach(self.wifi_port_entry, 5, 0, 1, 1)
        b_ssh.pack_start(cfg_grid, False, False, 0)

        b_ssh.pack_start(
            _flow_row([
                _btn("💻 Mở SSH Shell qua USB (localhost)", lambda *_: dock.run_main(f"./ios6-6plus.sh ssh localhost {shlex.quote(self.app_ctx.usb_port())}"), "btn-success"),
                _btn("📡 Mở SSH Shell qua Wi-Fi", self._open_wifi_ssh, "btn-success"),
            ]),
            False, False, 0,
        )
        box.pack_start(c_ssh, False, False, 0)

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
            self.app_ctx.show_toast("Vui lòng nhập IP Wi-Fi của iPhone (xem trong Cài đặt → Wi-Fi → chữ i).")
            self.wifi_host_entry.grab_focus()
            return
        self.dock.run_main(f"./ios6-6plus.sh ssh {shlex.quote(host)} {shlex.quote(port)}")

    def _start_dfu_timer(self, *_args) -> None:
        self._stop_dfu_timer()
        self._dfu_sec = 0
        self._tick_dfu()
        self._dfu_timer_id = GLib.timeout_add_seconds(1, self._tick_dfu)

    def _stop_dfu_timer(self, *_args) -> None:
        if self._dfu_timer_id is not None:
            GLib.source_remove(self._dfu_timer_id)
            self._dfu_timer_id = None
        self.dfu_label.set_text("Đã dừng bộ đếm DFU")
        self.dfu_bar.set_fraction(0.0)

    def _tick_dfu(self) -> bool:
        s = self._dfu_sec
        if s < 10:
            self.dfu_label.set_text(f"BƯỚC 1 ({10 - s}s): GIỮ CẢ NÚT NGUỒN + HOME")
            self.dfu_bar.set_fraction(s / 20.0)
        elif s < 20:
            self.dfu_label.set_text(f"BƯỚC 2 ({20 - s}s): THẢ NGUỒN — VẪN GIỮ HOME!")
            self.dfu_bar.set_fraction(s / 20.0)
        else:
            self.dfu_label.set_text("XONG! Màn hình đen hoàn toàn → Bấm Boot ngay!")
            self.dfu_bar.set_fraction(1.0)
            self._dfu_timer_id = None
            return False
        self._dfu_sec += 1
        return True


# ---------------------------------------------------------------------------
# Page 3: Setup, IPSW, Keys & IM4M
# ---------------------------------------------------------------------------

class SetupPage(Gtk.Box):
    def __init__(self, dock: TerminalDock, app_ctx) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.dock = dock
        self.app_ctx = app_ctx
        sw, box = _scroll_page(
            "Chuẩn bị môi trường, Tải 4 IPSW, Keys & IM4M",
            "Chỉ cần làm 1 lần trên máy tính Linux mới (bỏ qua nếu bạn đã build xong thư mục out/).",
        )
        self.pack_start(sw, True, True, 0)

        # Section 1: Env & Tools
        c1, b1 = _card(
            "Đoạn 1 — Môi trường Python .venv, 4 Repo tham chiếu & Công cụ Linux",
            "Clone đúng commit đã khóa (DoubleSix, ios6-iphone5s, n0ir, Skeuse) & liên kết gaster/irecovery/img4/ldid.",
        )
        apt_cmd = (
            "sudo apt update && sudo apt install -y git python3 python3-venv python3-pil python3-numpy "
            "clang lld p7zip-full dmg2img hfsprogs libplist-utils zstd curl sshpass libimobiledevice-utils usbmuxd pv openssl"
        )
        b1.pack_start(
            _flow_row([
                _btn("📦 Cài gói hệ thống Linux (apt)", lambda *_: dock.run_main(apt_cmd), "action-btn"),
                _btn("⚙ Chạy Setup (.venv + Repos + Tools)", lambda *_: dock.run_main("./ios6-6plus.sh setup"), "btn-primary"),
                _btn("🔗 Liên kết lại công cụ (00_setup_missing_tools.sh)", lambda *_: dock.run_main("bash scripts/00_setup_missing_tools.sh"), "action-btn"),
            ]),
            False, False, 0,
        )
        box.pack_start(c1, False, False, 0)

        # Section 2: 4 Apple IPSWs
        c2, b2 = _card(
            "Đoạn 2 — Tải 4 file IPSW gốc của Apple (tự xác minh SHA256)",
            "Cảnh báo: chỉ trích xuất N56AP từ IPSW 10.2.1 chung, cấm tuyệt đối file của N66/N66m.",
        )
        self.ipsw_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        b2.pack_start(self.ipsw_box, False, False, 0)
        b2.pack_start(
            _flow_row([
                _btn("⬇ Tải & kiểm tra SHA256 đủ 4 IPSW", lambda *_: dock.run_main("./ios6-6plus.sh download-ipsw"), "btn-primary"),
                _btn("📂 Mở thư mục ipsw/", lambda *_: _open_path(ROOT / "ipsw"), "action-btn"),
            ]),
            False, False, 0,
        )
        box.pack_start(c2, False, False, 0)

        # Section 3: Keys & IM4M
        c3, b3 = _card(
            "Đoạn 3 — Cấu hình 5 key giải mã (boot/keys.env) & Ticket boot/IM4M.n56",
            "Không commit boot/keys.env và boot/IM4M.n56 lên GitHub (đã tự động chặn trong .gitignore).",
        )
        b3.pack_start(
            _flow_row([
                _btn("📄 Tạo boot/keys.env từ mẫu", self._create_keys_env, "action-btn"),
                _btn("✏ Mở boot/keys.env để nhập key", lambda *_: _open_path(ROOT / "boot/keys.env"), "action-btn"),
            ]),
            False, False, 0,
        )
        shsh_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        shsh_row.pack_start(_lbl("File .shsh2 có sẵn (để trống để tự fetch):", "card-desc", wrap=False), False, False, 0)
        self.shsh_chooser = Gtk.FileChooserButton(title="Chọn file iPhone7,1 .shsh2 (tùy chọn)", action=Gtk.FileChooserAction.OPEN)
        shsh_row.pack_start(self.shsh_chooser, True, True, 0)
        shsh_row.pack_start(_btn("🎫 Tạo / Lấy boot/IM4M.n56", self._run_fetch_im4m, "btn-primary"), False, False, 0)
        b3.pack_start(shsh_row, False, False, 0)
        box.pack_start(c3, False, False, 0)

    def _create_keys_env(self, *_args) -> None:
        dst = ROOT / "boot/keys.env"
        src = ROOT / "boot/keys.env.example"
        if dst.exists():
            self.app_ctx.show_toast("boot/keys.env đã tồn tại — mở để kiểm tra hoặc chỉnh sửa.")
        elif src.exists():
            shutil.copy2(src, dst)
            self.app_ctx.show_toast("Đã tạo boot/keys.env từ boot/keys.env.example!")
            self.app_ctx.trigger_refresh()

    def _run_fetch_im4m(self, *_args) -> None:
        f = self.shsh_chooser.get_filename()
        if f:
            self.dock.run_main(f"./ios6-6plus.sh fetch-im4m {shlex.quote(f)}")
        else:
            self.dock.run_main("./ios6-6plus.sh fetch-im4m")

    def refresh(self, st: WorkspaceStatus) -> None:
        for ch in self.ipsw_box.get_children():
            self.ipsw_box.remove(ch)
        for fname, desc, ok, size_txt in st.ipsw_items:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row.pack_start(_lbl(f"{fname}  ({desc})", "mono"), True, True, 0)
            row.pack_end(_lbl(size_txt, "badge-ok" if ok else "badge-warn", xalign=0.5, wrap=False), False, False, 0)
            self.ipsw_box.pack_start(row, False, False, 0)
        self.ipsw_box.show_all()


# ---------------------------------------------------------------------------
# Page 4: Build System (Full + Granular Steps)
# ---------------------------------------------------------------------------

class BuildPage(Gtk.Box):
    def __init__(self, dock: TerminalDock, app_ctx) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.dock = dock
        sw, box = _scroll_page(
            "Build Bootchain, Kernel 4 KB, 10 Binary & RootFS 3 GB",
            "Hỗ trợ chạy trọn gói 1 nút hoặc tách lẻ từng pha để dễ kiểm toán và tái biên dịch nhanh.",
        )
        self.pack_start(sw, True, True, 0)

        # Section 1: One-click Pipelines
        c1, b1 = _card(
            "Đoạn 1 — Build Trọn Gói (Khuyên dùng)",
            "Mọi kernel và RootFS đều tự kiểm toán 0 errors trước khi hoàn tất.",
        )
        b1.pack_start(
            _flow_row([
                _btn("⚡ Build Boot + Ramdisk + Kernels + 10 Bins", lambda *_: dock.run_main("./ios6-6plus.sh build-boot"), "btn-primary"),
                _btn("💿 Build RootFS 3 GB (có Cydia + OpenSSH, sudo)", lambda *_: dock.run_main("./ios6-6plus.sh build-rootfs"), "btn-success"),
                _btn("📦 Build RootFS Offline (--offline, sudo)", lambda *_: dock.run_main("./ios6-6plus.sh build-rootfs --offline"), "action-btn"),
            ]),
            False, False, 0,
        )
        box.pack_start(c1, False, False, 0)

        # Section 2: Granular Bootchain / Kernel / Bins
        c2, b2 = _card(
            "Đoạn 2 — Chạy lẻ từng pha Bootchain, Kernel & Binary N56AP",
            "Dùng khi bạn chỉnh sửa 1 thành phần và chỉ muốn build/audit lại đúng phần đó (~5–60 giây).",
        )
        b2.pack_start(
            _flow_row([
                _btn("01. Trích xuất N56AP", lambda *_: dock.run_main("./.venv/bin/python3 scripts/01_extract_n56.py"), "action-btn"),
                _btn("02. Build Bootchain IMG4", lambda *_: dock.run_main("./.venv/bin/python3 scripts/02_build_bootchain_n56.py"), "action-btn"),
                _btn("03. Build SSH Ramdisk", lambda *_: dock.run_main("bash scripts/03_build_ramdisk_n56.sh"), "action-btn"),
                _btn("04a. Diff Kernel A8", lambda *_: dock.run_main("./.venv/bin/python3 scripts/04a_diff_a8_kernels.py"), "action-btn"),
                _btn("04. Vá Kernel Minimal", lambda *_: dock.run_main("./.venv/bin/python3 scripts/04_patch_kernel_n56.py --profile minimal"), "action-btn"),
                _btn("04. Vá Kernel Full (+Camera)", lambda *_: dock.run_main("./.venv/bin/python3 scripts/04_patch_kernel_n56.py --profile full --with-camera"), "action-btn"),
                _btn("05. Kiểm toán Kernel (0 lỗi)", lambda *_: dock.run_main("./.venv/bin/python3 scripts/05_audit_kernel_n56.py --profile all"), "btn-primary"),
                _btn("⚙ Build & Audit 10 Binary N56AP", lambda *_: dock.run_main("./.venv/bin/python3 scripts/_build_n56_bins.py"), "btn-primary"),
            ]),
            False, False, 0,
        )
        box.pack_start(c2, False, False, 0)

        # Section 3: RootFS Verification
        c3, b3 = _card(
            "Đoạn 3 — Kiểm toán độc lập RootFS (8 hạng mục, 0 errors)",
            "Kiểm tra 0 file N66/N61/A9, 11/11 vị trí 4 KB DSC, board ID N56, 100% dylib deps, 208/208 plists.",
        )
        b3.pack_start(
            _flow_row([
                _btn("🛡 Chạy 07_verify_rootfs.py (sudo)", lambda *_: dock.run_main("sudo ./.venv/bin/python3 scripts/07_verify_rootfs.py"), "action-btn"),
            ]),
            False, False, 0,
        )
        box.pack_start(c3, False, False, 0)


# ---------------------------------------------------------------------------
# Page 5: Flash NAND
# ---------------------------------------------------------------------------

class FlashPage(Gtk.Box):
    def __init__(self, dock: TerminalDock, app_ctx) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.dock = dock
        self.app_ctx = app_ctx
        sw, box = _scroll_page(
            "Flash iOS 6.1.4 xuống bộ nhớ NAND iPhone 6 Plus",
            "Tự động hỗ trợ cả Clean GPT (máy đang ở iOS 12 APFS, 2 lượt) và LwVM (iOS 10), tự repack HFSX native.",
        )
        self.pack_start(sw, True, True, 0)

        # Danger warning
        cw, bw = _card(
            "⚠ CẢNH BÁO AN TOÀN TRƯỚC KHI FLASH",
            "Thao tác Flash sẽ XÓA SẠCH toàn bộ dữ liệu trên iPhone 6 Plus!\n"
            "• BẮT BUỘC tắt Tìm iPhone (Find My iPhone) và sao lưu dữ liệu trước.\n"
            "• Máy đang ở iOS 12 APFS sẽ chạy 2 lượt: Lượt 1 tạo Clean GPT (~5s) rồi tự reboot → vào lại DFU + Ramdisk → Lượt 2 đổ 3 GB RootFS (~5–7 phút).\n"
            "• Khi chạy Bước 4, bạn sẽ tự xác nhận gõ 'FLASH-N56AP' trong Console Chính phía dưới.",
            variant="card-danger",
        )
        self.flash_ready_lbl = _lbl("Đang kiểm tra out/rootfs_n56.dmg...", "badge-info", xalign=0.5, wrap=False)
        bw.pack_start(self.flash_ready_lbl, False, False, 0)
        box.pack_start(cw, False, False, 0)

        # Guided 4 steps
        c1, b1 = _card(
            "Quy trình Flash chuẩn 4 bước (tất cả chạy ngay trong 3 Tab Terminal bên dưới)",
            "Đưa máy vào DFU trước (dùng bộ đếm DFU ở trang 'Boot & SSH' nếu cần), rồi bấm lần lượt từ Bước 1 → Bước 4:",
        )
        b1.pack_start(
            _flow_row([
                _btn("1️⃣ Boot SSH Ramdisk (DFU)", lambda *_: dock.run_main("./ios6-6plus.sh ramdisk"), "btn-primary"),
                _btn("2️⃣ Bật usbmuxd --no-preflight (Tab 2)", lambda *_: dock.start_usbmuxd_no_preflight(), "action-btn"),
                _btn("3️⃣ Bật iproxy 2222 22 (Tab 3)", lambda *_: dock.start_iproxy(self.app_ctx.usb_port()), "action-btn"),
                _btn("4️⃣ FLASH XUỐNG NAND (Xóa dữ liệu!)", self._confirm_and_flash, "btn-danger"),
            ]),
            False, False, 0,
        )
        b1.pack_start(
            _flow_row([
                _btn("🔧 Chỉ chạy bước hoàn tất (--finalize-only)", lambda *_: dock.run_main("bash scripts/08_flash_n56.sh --finalize-only"), "action-btn"),
                _btn("🚀 Boot iOS 6 sau khi Flash xong", lambda *_: dock.run_main("./ios6-6plus.sh boot"), "btn-success"),
            ]),
            False, False, 0,
        )
        box.pack_start(c1, False, False, 0)

    def _confirm_and_flash(self, *_args) -> None:
        dlg = Gtk.MessageDialog(
            transient_for=self.app_ctx.window,
            flags=Gtk.DialogFlags.MODAL,
            message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.YES_NO,
            text="Xác nhận bắt đầu Flash iOS 6.1.4 xuống iPhone 6 Plus?",
        )
        dlg.format_secondary_text(
            "Quá trình Flash sẽ XÓA SẠCH dữ liệu trên NAND.\n"
            "Hãy chắc chắn iPhone đang ở SSH Ramdisk và Tab 2 (usbmuxd) + Tab 3 (iproxy) đang chạy.\n"
            "Sau khi bấm Yes, bạn vẫn cần gõ 'FLASH-N56AP' trong Console để xác nhận lần cuối."
        )
        resp = dlg.run()
        dlg.destroy()
        if resp == Gtk.ResponseType.YES:
            self.dock.run_main("./ios6-6plus.sh flash")

    def refresh(self, st: WorkspaceStatus) -> None:
        if st.rootfs_ok and st.boot_ok == st.boot_total:
            _set_badge(self.flash_ready_lbl, f"Sẵn sàng Flash: rootfs_n56.dmg ({st.rootfs_size_mib:.0f} MiB) + đủ 8/8 file boot", "ok")
        else:
            _set_badge(self.flash_ready_lbl, "Chưa đủ file build (cần build-boot & build-rootfs trước khi Flash)", "warn")


# ---------------------------------------------------------------------------
# Page 6: Maintenance, Tweaks, Cydia, SSH & Rescue
# ---------------------------------------------------------------------------

class MaintenancePage(Gtk.Box):
    def __init__(self, dock: TerminalDock, app_ctx) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.dock = dock
        self.app_ctx = app_ctx
        sw, box = _scroll_page(
            "Bảo trì, Tweak Cydia, OpenSSH & Cứu hộ",
            "Tất cả bản vá sau khi cài đặt đều chạy KHÔNG MẤT DỮ LIỆU qua Live iOS 6 (USB/Wi-Fi) hoặc SSH Ramdisk/DFU.",
        )
        self.pack_start(sw, True, True, 0)

        # Target selector bar
        ct, bt = _card(
            "Kênh kết nối cho các lệnh Live bên dưới",
            "Chọn USB (localhost:2222 qua iproxy) hoặc Wi-Fi (dùng IP đã nhập ở trang Boot & SSH).",
        )
        trow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.rb_usb = Gtk.RadioButton.new_with_label_from_widget(None, "Qua USB (localhost:2222)")
        self.rb_wifi = Gtk.RadioButton.new_with_label_from_widget(self.rb_usb, "Qua Wi-Fi (IP đã cấu hình)")
        trow.pack_start(self.rb_usb, False, False, 0)
        trow.pack_start(self.rb_wifi, False, False, 0)
        bt.pack_start(trow, False, False, 0)
        box.pack_start(ct, False, False, 0)

        # Section 1: UI 5.5", AppSync v2, Video
        c1, b1 = _card(
            "Đoạn 1 — Giao diện 5.5\" v3.4, Native AppSync v2 & Camera Video",
            "Retina HD @2x game scaler + Settings → N56AP Display + 60 FPS GL + xóa app 0ms + quay video H.264.",
        )
        b1.pack_start(
            _flow_row([
                _btn("✨ Cập nhật UI 5.5\" v3.4 (Live)", lambda *_: self._run_target("./ios6-6plus.sh ui-fix"), "btn-primary"),
                _btn("✨ Cập nhật UI 5.5\" qua Ramdisk", lambda *_: dock.run_main("./ios6-6plus.sh ui-fix --ramdisk"), "action-btn"),
                _btn("📦 Cài Native AppSync v2 + Shim Veteris", lambda *_: self._run_target("./ios6-6plus.sh install-appsync"), "btn-success"),
                _btn("🎥 Vá quay video Camera (fix-video)", lambda *_: self._run_target("./ios6-6plus.sh fix-video"), "action-btn"),
                _btn("🔍 Kiểm tra log quay video (Ramdisk)", lambda *_: dock.run_main("bash scripts/12_rescue_cydia_n56.sh --check-video"), "action-btn"),
            ]),
            False, False, 0,
        )
        box.pack_start(c1, False, False, 0)

        # Section 2: Cydia & 4KB Tweaks
        c2, b2 = _card(
            "Đoạn 2 — Cydia & Tweaks 4 KB (WinterBoard, Activator, RocketBootstrap, HTTPS TLS 1.2)",
            "Cài skeuse_tweaks.dylib chuẩn 4 KB (dứt điểm SIGBUS MSHookFunction), BearSSL TLS 1.2 HTTPS, 90n56-apt & dọn repo chết.",
        )
        b2.pack_start(
            _flow_row([
                _btn("🔧 Fix Cydia (Live / Ramdisk đang mở)", lambda *_: self._run_target("./ios6-6plus.sh fix-cydia"), "btn-primary"),
                _btn("🚀 Fix Cydia trọn gói từ DFU (--dfu)", lambda *_: dock.run_main("./ios6-6plus.sh fix-cydia --dfu"), "btn-primary"),
                _btn("🔍 Chẩn đoán Cydia (--inspect)", lambda *_: self._run_target("./ios6-6plus.sh fix-cydia --inspect"), "action-btn"),
                _btn("↩ Hoàn tác file APT/tweak gốc (--revert)", lambda *_: self._run_target("./ios6-6plus.sh fix-cydia --revert"), "action-btn"),
            ]),
            False, False, 0,
        )
        box.pack_start(c2, False, False, 0)

        # Section 3: OpenSSH 6.7p1
        c3, b3 = _card(
            "Đoạn 3 — OpenSSH 6.7p1 trên Live iOS 6 (ED25519 + UsePrivilegeSeparation no)",
            "Sửa lỗi nhận cổng 22 nhưng ngắt kết nối ngay, tự nạp public key máy Linux để SSH không cần mật khẩu.",
        )
        b3.pack_start(
            _flow_row([
                _btn("🔑 Fix OpenSSH (Live / Ramdisk đang mở)", lambda *_: self._run_target("./ios6-6plus.sh fix-ssh"), "btn-primary"),
                _btn("🚀 Fix OpenSSH trọn gói từ DFU (--dfu)", lambda *_: dock.run_main("./ios6-6plus.sh fix-ssh --dfu"), "btn-primary"),
                _btn("🔍 Kiểm tra OpenSSH & sshd.log (--inspect)", lambda *_: self._run_target("./ios6-6plus.sh fix-ssh --inspect"), "action-btn"),
            ]),
            False, False, 0,
        )
        box.pack_start(c3, False, False, 0)

        # Section 4: Rescue & Debug Logs
        c4, b4 = _card(
            "Đoạn 4 — Cứu hộ màn hình đen (SSH Ramdisk) & Thu thập Debug/Crash Logs",
            "An toàn không xóa dữ liệu cá nhân — tự chạy fsck_hfs -fy, xem skeuse_tweaks.log và cách ly tweak lỗi.",
            variant="card-warn",
        )
        b4.pack_start(
            _flow_row([
                _btn("🔍 Chẩn đoán Ramdisk (rescue --inspect)", lambda *_: dock.run_main("./ios6-6plus.sh rescue --inspect"), "action-btn"),
                _btn("🩹 Cứu xung đột AppSync (rescue --fix)", lambda *_: dock.run_main("./ios6-6plus.sh rescue --fix"), "btn-primary"),
                _btn("☢ Cách ly TẤT CẢ tweak ngoài (--fix-all)", lambda *_: dock.run_main("./ios6-6plus.sh rescue --fix-all"), "btn-danger"),
                _btn("♻ Khôi phục dpkg/status (--restore-dpkg)", lambda *_: self._run_target("./ios6-6plus.sh rescue --restore-dpkg"), "action-btn"),
                _btn("📋 Thu thập Debug & 10 Crash Logs (logs)", lambda *_: dock.run_main("./ios6-6plus.sh logs"), "btn-success"),
                _btn("📂 Mở thư mục logs/", lambda *_: _open_path(ROOT / "logs"), "action-btn"),
            ]),
            False, False, 0,
        )
        self.logs_label = _lbl("Log gần đây: (chưa có)", "mono")
        b4.pack_start(self.logs_label, False, False, 0)
        box.pack_start(c4, False, False, 0)

    def _run_target(self, base_cmd: str) -> None:
        if self.rb_wifi.get_active():
            host = self.app_ctx.wifi_host()
            port = self.app_ctx.wifi_port()
            if not host:
                self.app_ctx.show_toast("Bạn đang chọn Wi-Fi nhưng chưa nhập IP ở trang 'Boot & SSH'!")
                return
            self.dock.run_main(f"{base_cmd} --host {shlex.quote(host)} --port {shlex.quote(port)}")
        else:
            port = self.app_ctx.usb_port()
            if port and port != "2222":
                self.dock.run_main(f"{base_cmd} --host localhost --port {shlex.quote(port)}")
            else:
                self.dock.run_main(base_cmd)

    def refresh(self, st: WorkspaceStatus) -> None:
        if st.recent_logs:
            self.logs_label.set_text("Thư mục log gần đây: " + ", ".join(st.recent_logs[:5]))
        else:
            self.logs_label.set_text("Thư mục log gần đây: (trống)")
