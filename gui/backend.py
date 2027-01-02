"""gui/backend.py — Read-only workspace, artifact, and Linux USB daemon status inspector.

Strictly read-only: NEVER invokes sudo, mount, gaster, irecovery, or SSH automatically.
"""
from __future__ import annotations

import json
import os
import re
import socket
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

IPSW_SPECS = [
    ("iPhone5,1_6.1.4_10B350_Restore.ipsw", 1037550400, "iOS 6.1.4 (iPhone 5)"),
    ("iPhone_5.5_10.2.1_14D27_Restore.ipsw", 2683716466, "iOS 10.2.1 (iPhone 6 Plus N56AP)"),
    ("iPodtouch_10.2.1_14D27_Restore.ipsw", 2206939384, "iOS 10.2.1 (iPod touch 6G A8 ref)"),
    ("iPhoneSE_10.2.1_14D27_Restore.ipsw", 2355627938, "iOS 10.2.1 (iPhone SE 14D27 ref)"),
]

BOOT_ARTIFACTS = [
    "out/boot/iBSS.n56.img4",
    "out/boot/iBEC.n56.ramdisk.img4",
    "out/boot/iBEC.n56.ios6.img4",
    "out/boot/iBEC.n56.ios6_gpt.img4",
    "out/boot/DeviceTree.n56ap.img4",
    "out/boot/ramdisk.n56.img4",
    "out/boot/kernelcache.n56.minimal.img4",
    "out/boot/kernelcache.n56.full.img4",
]

N56_BINS = [
    "work/n56_bins/SkeuseFullScreen.dylib",
    "work/n56_bins/SkeuseN56Enhancements.dylib",
    "work/n56_bins/SkeuseTorchFix.dylib",
    "work/n56_bins/libA5sLockbot.dylib",
    "work/n56_bins/libA5sInstall.dylib",
    "work/n56_bins/a5s_wifi_link",
    "work/n56_bins/skeuse_tlsd",
    "work/n56_bins/n56_apt_http",
    "work/n56_bins/skeuse_tweaks.dylib",
    "work/n56_bins/N56Display.bundle/N56Display",
]

REPOS = ["DoubleSix", "ios6-iphone5s", "n0ir", "Skeuse"]
TOOLS = [
    "gaster", "irecovery", "img4", "img4tool", "iBoot64Patcher",
    "hfsplus", "ldid", "KPlooshFinder", "kerneldiff", "vfdecrypt",
]


@dataclass
class WorkspaceStatus:
    venv_ok: bool = False
    keys_present: bool = False
    keys_filled: int = 0
    im4m_ok: bool = False
    repos_ok: int = 0
    repos_total: int = len(REPOS)
    tools_ok: int = 0
    tools_total: int = len(TOOLS)
    ipsw_items: list[tuple[str, str, bool, str]] = field(default_factory=list)
    boot_ok: int = 0
    boot_total: int = len(BOOT_ARTIFACTS)
    rootfs_ok: bool = False
    rootfs_size_mib: float = 0.0
    bins_ok: int = 0
    bins_total: int = len(N56_BINS)
    active_layout: str = "gpt"
    fastcharge_loaded: bool = False
    usbmuxd_running: bool = False
    usbmuxd_no_preflight: bool = False
    iproxy_port_open: bool = False
    recent_logs: list[str] = field(default_factory=list)


def _check_tcp_localhost(port: int) -> bool:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(0.15)
    try:
        return s.connect_ex(("127.0.0.1", port)) == 0
    except OSError:
        return False
    finally:
        s.close()


def _count_filled_keys(keys_path: Path) -> int:
    if not keys_path.is_file():
        return 0
    filled = 0
    try:
        for line in keys_path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k.endswith("_KEY") and re.fullmatch(r"[0-9a-fA-F]{64,128}", v):
                filled += 1
            elif k.endswith("_IV") and re.fullmatch(r"[0-9a-fA-F]{32}", v):
                filled += 1
    except OSError:
        return 0
    return filled


def _proc_running(pattern: str, full: bool = False) -> bool:
    args = ["pgrep", "-f", pattern] if full else ["pgrep", "-x", pattern]
    try:
        r = subprocess.run(args, capture_output=True, timeout=1.5)
        return r.returncode == 0
    except Exception:
        return False


def _fastcharge_loaded() -> bool:
    try:
        txt = Path("/proc/modules").read_text(encoding="utf-8", errors="replace")
        return any(ln.startswith("apple_mfi_fastcharge ") for ln in txt.splitlines())
    except OSError:
        return False


def scan_workspace(iproxy_port: int = 2222) -> WorkspaceStatus:
    st = WorkspaceStatus()
    st.venv_ok = (ROOT / ".venv/bin/python3").is_file()
    keys_p = ROOT / "boot/keys.env"
    st.keys_present = keys_p.is_file()
    st.keys_filled = _count_filled_keys(keys_p)
    st.im4m_ok = (ROOT / "boot/IM4M.n56").is_file() and (ROOT / "boot/IM4M.n56").stat().st_size > 100

    st.repos_ok = sum(1 for r in REPOS if (ROOT / "repos" / r).is_dir())
    st.tools_ok = sum(
        1 for t in TOOLS if (ROOT / "work/tools_bin" / t).exists() and os.access(ROOT / "work/tools_bin" / t, os.X_OK)
    )

    for fname, want_sz, desc in IPSW_SPECS:
        p = ROOT / "ipsw" / fname
        if p.is_file():
            sz = p.stat().st_size
            if sz == want_sz:
                st.ipsw_items.append((fname, desc, True, f"{sz / (1024**3):.2f} GB"))
            else:
                st.ipsw_items.append((fname, desc, False, f"Chưa đủ ({sz / (1024**2):.0f} MB)"))
        else:
            st.ipsw_items.append((fname, desc, False, "Chưa tải"))

    st.boot_ok = sum(1 for rel in BOOT_ARTIFACTS if (ROOT / rel).is_file() and (ROOT / rel).stat().st_size > 0)
    rf = ROOT / "out/rootfs_n56.dmg"
    if rf.is_file() and rf.stat().st_size > 0:
        st.rootfs_ok = True
        st.rootfs_size_mib = rf.stat().st_size / (1024 * 1024)

    st.bins_ok = sum(1 for rel in N56_BINS if (ROOT / rel).is_file() and (ROOT / rel).stat().st_size > 0)

    lay_p = ROOT / "work/flash_n56/active_layout"
    if lay_p.is_file():
        st.active_layout = lay_p.read_text(encoding="utf-8", errors="replace").strip() or "gpt"

    st.fastcharge_loaded = _fastcharge_loaded()
    st.usbmuxd_running = _proc_running("usbmuxd", full=False)
    st.usbmuxd_no_preflight = _proc_running(r"usbmuxd.*--no-preflight", full=True)
    st.iproxy_port_open = _check_tcp_localhost(iproxy_port)

    logs_dir = ROOT / "logs"
    if logs_dir.is_dir():
        st.recent_logs = sorted(
            [p.name for p in logs_dir.iterdir() if p.is_dir()],
            reverse=True,
        )[:10]

    return st


def load_gui_prefs() -> dict:
    p = ROOT / "work/gui_prefs.json"
    if p.is_file():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"wifi_host": "", "wifi_port": "22", "usb_port": "2222"}


def save_gui_prefs(prefs: dict) -> None:
    p = ROOT / "work/gui_prefs.json"
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(prefs, indent=2), encoding="utf-8")
    except OSError:
        pass
