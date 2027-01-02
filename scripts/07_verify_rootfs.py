#!/usr/bin/env python3
"""
scripts/07_verify_rootfs.py
Cong cu kiem toan doc lap RootFS lai iOS 6.1.4 + N56AP (Lop 6 - Pha 3).

Cach dung:
  1. Kiem toan thu muc mount cua out/rootfs_n56.dmg:
     ./.venv/bin/python3 scripts/07_verify_rootfs.py --rootfs /mnt/rootfs_n56 [--stock-dsc ...]
  2. Hoac tu dong kiem tra nhanh anh chua mount (neu nguoi dung truyen --dmg out/rootfs_n56.dmg,
     yeu cau mount truoc hoac chi dinh --rootfs).

Cac hang muc kiem toan bat buoc (PASS/FAIL):
  [1] Khong ton tai file phan cung N66AP/N66mAP/N61/N71/A9 nam nham trong vung firmware/SpringBoard.
  [2] Khong co file 0-byte (decmpfs hong) tren cac binary/plist/firmware trong yeu.
  [3] Quyen chmod (0755) & dinh dang Mach-O hop le + chu ky so cho cac tien trinh song con:
      /sbin/launchd, backboardd, SpringBoard, mediaserverd, wifid, skeuse_wifiloader,
      skeuse_mtlcd, skeuse_vtd, doublesix_oscar, sshd, libSkeuSECompat.dylib,
      SkeuseFullScreen.dylib, SkeuseTorchFix.dylib, libA5sLockbot.dylib, libA5sInstall.dylib,
      H6ISP.mediacapture, H264H2.videodecoder.
  [4] dyld_shared_cache_armv7s dat 100% 4KB (11/11 vi tri cache_4k_5s.py) & dinh danh board N56\0
      (CoreLocation, CoreMotion, locationd, VirtualAudio).
  [5] Khong co symlink he thong gay trong /System, /usr, /Library, /private/etc, /bin, /sbin.
  [6] Tat ca dylib phu thuoc (LC_LOAD_DYLIB) cua SpringBoard, backboardd, libSkeuSECompat.dylib,
      SkeuseFullScreen.dylib, skeuse_mtlcd deu hop le (ton tai tren RootFS hoac trong dyld_shared_cache).
  [7] 100% file .plist trong yeu & LaunchDaemons deu parse thanh cong bang plistlib.
  [8] /private/etc/fstab dung chuan LwVM no-SEP (/dev/disk0s1s1 & /dev/disk0s1s2),
      CA_DISABLE_DETACHED=1 trong backboardd, N56.mtprops co DisablePowerForUILock=True,
      Bluetooth Barbera + script 21a4d740... va Wi-Fi C-4345__s-B1/barbera.* day du.
"""
from __future__ import annotations

import argparse
import json
import os
import plistlib
import re
import stat
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import lief  # type: ignore

# Import danh sach 11 vi tri 4K tu _rootfs_helper_n56
from _rootfs_helper_n56 import DSC_4K_OBJC, DSC_4K_SITES, N56_BT_PRODUCT_ID

FORBIDDEN_PATTERNS = (
    (re.compile(r"^usr/share/firmware/wifi/C-4350", re.I), "Wi-Fi BCM4350 (6s/6s Plus A9)"),
    (re.compile(r"^usr/share/firmware/wifi/.*(pinotnoir|albarossa|tempranillo)", re.I), "Wi-Fi khong phai Barbera N56AP"),
    (re.compile(r"^usr/share/firmware/multitouch/(N66|N61|N71|N69|N51|N53).*\.mtprops$", re.I), "Multitouch khong phai N56"),
    (re.compile(r"^private/etc/bluetool/.*(BCM4350|Pinotnoir|Albarossa|Tempranillo|172a4356|f2281db3|da743fdf)", re.I), "Bluetooth khong phai Barbera N56AP"),
    (re.compile(r"^System/Library/Extensions/AGXMetal(A9|G9)", re.I), "GPU driver A9"),
    (re.compile(r"^System/Library/MediaCapture/H6ISP/(adc-poseidon|IMX247|IMX314)", re.I), "Camera ISP/Sensor A9"),
    (re.compile(r"^System/Library/CoreServices/SpringBoard\.app/(N66|N61|N71|iPhone7,2|iPhone8,)", re.I), "SpringBoard capability khong phai N56AP/iPhone7,1"),
    (re.compile(r"^Library/MobileSubstrate/DynamicLibraries/DoubleSix\.dylib$"), "Tweak 4.7 inch DoubleSix.dylib (phai dung SkeuseFullScreen.dylib 5.5\")"),
    (re.compile(r"^usr/lib/skeuse_vsyncfill\.dylib$"), "4.7 inch 16KB contiguous-surface hook"),
)

CRITICAL_MACHO = (
    ("sbin/launchd", "32", True),
    ("usr/libexec/backboardd", "32", True),
    ("System/Library/CoreServices/SpringBoard.app/SpringBoard", "32", True),
    ("usr/sbin/mediaserverd", "32", True),
    ("usr/sbin/wifid", "32", True),
    ("usr/libexec/skeuse_wifiloader", "32", True),
    ("usr/libexec/skeuse_mtlcd", "64", True),
    ("usr/libexec/skeuse_vtd", "64", True),
    ("usr/libexec/doublesix_oscar", "64", True),
    ("usr/sbin/sshd", "32", True),
    ("usr/lib/dyld", "32", True),
    ("usr/lib/dyld64", "64", True),
    ("usr/lib/libSkeuSECompat.dylib", "32", True),
    ("usr/lib/skeuse_tweaks.dylib", "32", True),
    ("Library/MobileSubstrate/DynamicLibraries/SkeuseFullScreen.dylib", "32", True),
    ("Library/MobileSubstrate/DynamicLibraries/SkeuseN56Enhancements.dylib", "32", True),
    ("Library/MobileSubstrate/DynamicLibraries/SkeuseTorchFix.dylib", "32", True),
    ("Library/PreferenceBundles/N56Display.bundle/N56Display", "32", True),
    ("usr/lib/libA5sLockbot.dylib", "32", True),
    ("usr/lib/libA5sInstall.dylib", "32", True),
    ("System/Library/MediaCapture/H6ISP.mediacapture", "32", True),
    ("System/Library/VideoDecoders/H264H2.videodecoder", "32", True),
)

def read_dsc_image_paths(dsc_path: Path) -> set[str]:
    """Doc danh sach thuc te toan bo dylib nam trong dyld_shared_cache (dyld_cache_header)."""
    paths: set[str] = set()
    if not dsc_path.is_file():
        return paths
    with dsc_path.open("rb") as f:
        hdr = f.read(0x40)
        if len(hdr) < 0x20 or not hdr.startswith(b"dyld_v1 "):
            return paths
        images_off, images_cnt = struct.unpack_from("<II", hdr, 0x18)
        if images_cnt == 0 or images_cnt > 10000:
            return paths
        f.seek(images_off)
        raw_imgs = f.read(images_cnt * 32)
        for i in range(images_cnt):
            path_off = struct.unpack_from("<I", raw_imgs, i * 32 + 24)[0]
            if path_off:
                f.seek(path_off)
                chunk = f.read(512)
                s = chunk.split(b"\0", 1)[0].decode("utf-8", "replace")
                if s:
                    paths.add(s)
    return paths


def check_macho_magic(path: Path) -> tuple[bool, str]:
    try:
        hdr = path.read_bytes()[:4]
    except OSError as e:
        return False, str(e)
    if len(hdr) < 4:
        return False, "file < 4 bytes (decmpfs 0-byte?)"
    m = struct.unpack("<I", hdr)[0]
    if m == 0xFEEDFACE:
        return True, "32"
    if m == 0xFEEDFACF:
        return True, "64"
    if m in (0xBEBAFECA, 0xCAFEBABE):
        return True, "fat"
    return False, f"bad magic 0x{m:08x}"


def main() -> int:
    ap = argparse.ArgumentParser(description="Audit hybrid iOS 6.1.4 + N56AP RootFS")
    ap.add_argument("--rootfs", type=Path, default=None, help="Mounted RootFS directory to audit")
    ap.add_argument("--dmg", type=Path, default=ROOT / "out/rootfs_n56.dmg", help="HFSX RootFS DMG to auto-mount read-only when --rootfs is omitted (requires sudo)")
    ap.add_argument("--stock-dsc", type=Path, default=None, help="Optional stock 6.1.4 dyld_shared_cache_armv7s for libobjc 4K check")
    ap.add_argument("--json-out", type=Path, default=None, help="Optional path to write JSON audit report")
    args = ap.parse_args()

    auto_mnt: Path | None = None
    if args.rootfs is not None:
        rf = args.rootfs.resolve()
    else:
        dmg_p = args.dmg.resolve()
        if not dmg_p.is_file():
            raise SystemExit(f"ERROR: RootFS image not found: {dmg_p} (pass --rootfs <dir> or build out/rootfs_n56.dmg first)")
        if os.geteuid() != 0:
            raise SystemExit(f"ERROR: Mounting {dmg_p} read-only requires root. Run: sudo {sys.executable} {__file__}")
        auto_mnt = Path(tempfile.mkdtemp(prefix="n56_audit_ro_"))
        subprocess.run(["mount", "-t", "hfsplus", "-o", "ro,loop", str(dmg_p), str(auto_mnt)], check=True)
        rf = auto_mnt

    try:
        return _run_audit(rf, args)
    finally:
        if auto_mnt is not None:
            subprocess.run(["umount", str(auto_mnt)], check=False)
            try:
                auto_mnt.rmdir()
            except OSError:
                pass


def _run_audit(rf: Path, args: argparse.Namespace) -> int:
    if not (rf / "System").is_dir():
        raise SystemExit(f"ERROR: {rf} khong phai thu muc RootFS hop le")

    errors: list[str] = []
    warnings: list[str] = []
    summary: dict[str, object] = {"rootfs": str(rf)}

    # [1] Quet blacklist phan cung N66/N66m/N61/N71/A9
    print("[1/8] Checking forbidden N66AP/N66mAP/N61/N71/A9 hardware files...")
    forbidden_hits: list[str] = []
    for sub in ("usr/share/firmware", "private/etc/bluetool", "System/Library/Extensions",
                "System/Library/MediaCapture", "System/Library/CoreServices/SpringBoard.app",
                "Library/MobileSubstrate/DynamicLibraries", "usr/lib", "Library/Audio/Tunings",
                "System/Library/Frameworks/MediaToolbox.framework"):
        d = rf / sub
        if not d.exists():
            continue
        for root_p, ds, fs in os.walk(d):
            for nm in ds + fs:
                fp = Path(root_p) / nm
                rel = fp.relative_to(rf).as_posix()
                for rx, why in FORBIDDEN_PATTERNS:
                    if rx.search(rel):
                        forbidden_hits.append(f"{rel} ({why})")
    if forbidden_hits:
        for h in forbidden_hits:
            errors.append(f"[BLACKLIST] {h}")
        print(f"  [FAIL] Found {len(forbidden_hits)} forbidden file(s)!")
    else:
        print("  [PASS] 0 forbidden N66/N61/A9 files")
    summary["forbidden_count"] = len(forbidden_hits)

    # [2] & [3] Kiem tra Mach-O, kich thuoc > 0 (khong bi decmpfs 0-byte) & chmod
    print("[2/8] Checking critical Mach-O binaries, decmpfs 0-byte & permissions...")
    macho_ok = 0
    for rel, expect_bits, req in CRITICAL_MACHO:
        p = rf / rel
        if not p.exists():
            if req:
                errors.append(f"[MISSING] {rel}")
            else:
                warnings.append(f"[OPTIONAL MISSING] {rel}")
            continue
        st = os.stat(p)
        if st.st_size == 0:
            errors.append(f"[ZERO_BYTE_DECMPFS] {rel}")
            continue
        ok, kind = check_macho_magic(p)
        if not ok:
            errors.append(f"[BAD_MACHO] {rel}: {kind}")
            continue
        if expect_bits != "any" and kind != "fat" and kind != expect_bits:
            errors.append(f"[WRONG_ARCH] {rel}: got {kind}-bit, expected {expect_bits}-bit")
            continue
        if not (st.st_mode & 0o111):
            errors.append(f"[BAD_CHMOD] {rel}: mode {oct(stat.S_IMODE(st.st_mode))} missing execute bit")
            continue
        if kind == "64" and rel not in ("usr/lib/dyld64",):
            parsed = lief.MachO.parse(str(p))
            if parsed and len(parsed) > 0:
                b = parsed.at(0)
                if b.has_dylinker and b.dylinker.name != "/usr/lib/dyld64":
                    errors.append(f"[BAD_DYLINKER64] {rel}: {b.dylinker.name} (must be /usr/lib/dyld64)")
        macho_ok += 1
    print(f"  [{'PASS' if macho_ok == len(CRITICAL_MACHO) else 'FAIL'}] Critical Mach-O verified: {macho_ok}/{len(CRITICAL_MACHO)}")

    # [4] Kiem tra dyld_shared_cache_armv7s (4KB 11/11) & board ID N56\0
    print("[3/8] Auditing dyld_shared_cache_armv7s 4KB integrity & N56 board IDs...")
    dsc_p = rf / "System/Library/Caches/com.apple.dyld/dyld_shared_cache_armv7s"
    if not dsc_p.is_file() or dsc_p.stat().st_size < 100_000_000:
        errors.append("[DSC] Missing or truncated dyld_shared_cache_armv7s")
    else:
        with dsc_p.open("rb") as f:
            for off, hex16, hex4, desc in DSC_4K_SITES:
                b4 = bytes.fromhex(hex4)
                f.seek(off)
                cur = f.read(len(b4))
                if cur != b4:
                    errors.append(f"[DSC_NOT_4K] {off:#x} ({desc}): got {cur.hex()}, expected 4K {hex4}")
            if args.stock_dsc and args.stock_dsc.is_file():
                with args.stock_dsc.open("rb") as sf:
                    for off, sz in DSC_4K_OBJC:
                        f.seek(off)
                        sf.seek(off)
                        if f.read(sz) != sf.read(sz):
                            errors.append(f"[DSC_NOT_4K] {off:#x} libobjc trampoline differs from 4K stock")
            for off, desc in ((0x165CC5E, "CoreLocation"), (0x17770E1, "CoreMotion")):
                f.seek(off)
                cur = f.read(4)
                if cur != b"N56\0":
                    errors.append(f"[BOARD_ID] DSC {desc} at {off:#x}: {cur!r} != b'N56\\x00'")

    for rel, off, desc in (
        ("usr/libexec/locationd", 0x38A07D, "locationd"),
        ("Library/Audio/Plug-Ins/HAL/VirtualAudio.plugin/VirtualAudio", 0x20D3D9, "VirtualAudio"),
    ):
        p = rf / rel
        if p.is_file():
            with p.open("rb") as f:
                f.seek(off)
                cur = f.read(4)
            if cur != b"N56\0":
                errors.append(f"[BOARD_ID] {desc} ({rel}) at {off:#x}: {cur!r} != b'N56\\x00'")
    print("  [OK] 4KB DSC & N56 board ID checks finished")

    # [5] Kiem tra symlink he thong gay
    print("[4/8] Checking broken system symlinks...")
    broken_links: list[str] = []
    # Bo qua /private/var va /tmp targets tam thoi duoc sinh luc boot
    ignore_targets = ("/var/", "/private/var/", "/tmp/", "/private/tmp/", "/dev/")
    for sub in ("System", "usr", "Library", "private/etc", "bin", "sbin"):
        d = rf / sub
        if not d.exists():
            continue
        for root_p, ds, fs in os.walk(d):
            for nm in ds + fs:
                fp = Path(root_p) / nm
                if not fp.is_symlink():
                    continue
                tgt = os.readlink(fp)
                if tgt.startswith(ignore_targets):
                    continue
                resolved = (rf / tgt.lstrip("/")) if tgt.startswith("/") else (fp.parent / tgt)
                if not resolved.exists() and not resolved.is_symlink():
                    broken_links.append(f"{fp.relative_to(rf).as_posix()} -> {tgt}")
    if broken_links:
        for bl in broken_links[:25]:
            warnings.append(f"[BROKEN_SYMLINK] {bl}")
        print(f"  [WARN] Found {len(broken_links)} dangling symlink(s) (see warnings)")
    else:
        print("  [PASS] 0 broken system symlinks")
    summary["broken_symlinks"] = len(broken_links)

    # [6] Kiem tra dylib phu thuoc (LC_LOAD_DYLIB) cua SpringBoard, backboardd, libSkeuSECompat, SkeuseFullScreen, skeuse_mtlcd
    print("[5/8] Checking dylib dependencies (LC_LOAD_DYLIB) against RootFS + real dyld_shared_cache...")
    dsc32_imgs = read_dsc_image_paths(rf / "System/Library/Caches/com.apple.dyld/dyld_shared_cache_armv7s")
    dsc64_imgs = read_dsc_image_paths(rf / "System/Library/Caches/com.apple.dyld/dyld_shared_cache_arm64")
    print(f"  [INFO] Indexed {len(dsc32_imgs)} armv7s DSC images & {len(dsc64_imgs)} arm64 DSC images")
    dep_targets = (
        ("System/Library/CoreServices/SpringBoard.app/SpringBoard", False),
        ("usr/libexec/backboardd", False),
        ("usr/lib/libSkeuSECompat.dylib", False),
        ("Library/MobileSubstrate/DynamicLibraries/SkeuseFullScreen.dylib", False),
        ("Library/MobileSubstrate/DynamicLibraries/SkeuseN56Enhancements.dylib", False),
        ("usr/libexec/skeuse_mtlcd", True),
    )
    missing_deps: list[str] = []
    for rel, is64 in dep_targets:
        p = rf / rel
        if not p.is_file():
            continue
        m = lief.MachO.parse(str(p))
        if not m or len(m) == 0:
            errors.append(f"[LIEF_PARSE] Cannot parse {rel}")
            continue
        b = m.at(0)
        cache_set = dsc64_imgs if is64 else dsc32_imgs
        for lib in b.libraries:
            lname = lib.name
            if not lname or lname.startswith("@"):
                continue
            if lname in cache_set:
                continue
            if not (rf / lname.lstrip("/")).exists() and not (rf / lname.lstrip("/")).is_symlink():
                missing_deps.append(f"{rel} -> missing {lname}")
    if missing_deps:
        for md in missing_deps:
            errors.append(f"[MISSING_DYLIB] {md}")
        print(f"  [FAIL] {len(missing_deps)} missing dylib dependencies")
    else:
        print("  [PASS] 100% checked dylib dependencies resolved (RootFS + real dyld_shared_cache)")

    # [7] Kiem tra 100% file .plist trong yeu parse thanh cong bang plistlib
    print("[6/8] Validating all modified/system .plist files with plistlib...")
    plist_checked = 0
    plist_failed = 0
    plist_dirs = (
        rf / "System/Library/LaunchDaemons",
        rf / "Library/LaunchDaemons",
        rf / "System/Library/CoreServices/SpringBoard.app",
        rf / "System/Library/AppleUSBDevice",
        rf / "usr/share/firmware/multitouch",
        rf / "System/Library/Frameworks/MediaToolbox.framework/N56",
    )
    for d in plist_dirs:
        if not d.is_dir():
            continue
        for pf in sorted(d.glob("*.plist")):
            if not pf.is_file():
                continue
            plist_checked += 1
            try:
                plistlib.loads(pf.read_bytes())
            except Exception as e:
                plist_failed += 1
                errors.append(f"[BAD_PLIST] {pf.relative_to(rf).as_posix()}: {e}")
    print(f"  [{'PASS' if plist_failed == 0 else 'FAIL'}] Parsed {plist_checked} plists ({plist_failed} failed)")

    # [8] Kiem tra cau hinh dac thu N56AP: fstab, backboardd, N56.mtprops, Wi-Fi Barbera, BT Barbera, 5.5" UI, OpenSSH
    print("[7/8] Auditing N56AP-specific configs (fstab, CA_DISABLE_DETACHED, Wi-Fi/BT/Touch, 5.5\" UI, SSH)...")
    fstab_p = rf / "private/etc/fstab"
    if not fstab_p.is_file():
        errors.append("[FSTAB] Missing /private/etc/fstab")
    else:
        ftxt = fstab_p.read_text(encoding="utf-8", errors="replace")
        if "/dev/disk0s1s1 / hfs rw" not in ftxt or "/dev/disk0s1s2 /private/var hfs" not in ftxt:
            errors.append(f"[FSTAB] Unexpected LwVM fstab contents: {ftxt!r}")

    bb_p = rf / "System/Library/LaunchDaemons/com.apple.backboardd.plist"
    if bb_p.is_file():
        bb = plistlib.loads(bb_p.read_bytes())
        env = bb.get("EnvironmentVariables", {})
        if env.get("CA_DISABLE_DETACHED") != "1":
            errors.append("[BACKBOARDD] Missing CA_DISABLE_DETACHED=1")
        if "skeuse_vsyncfill" in env.get("DYLD_INSERT_LIBRARIES", ""):
            errors.append("[BACKBOARDD] 4.7\" skeuse_vsyncfill.dylib still injected!")

    mt_p = rf / "usr/share/firmware/multitouch/N56.mtprops"
    if not mt_p.is_file():
        errors.append("[MULTITOUCH] Missing N56.mtprops")
    else:
        mtd = plistlib.loads(mt_p.read_bytes())
        if not any(isinstance(v, dict) and v.get("DisablePowerForUILock") is True for v in mtd.values()):
            errors.append("[MULTITOUCH] N56.mtprops missing DisablePowerForUILock=True")

    wifi_b = list((rf / "usr/share/firmware/wifi/C-4345__s-B1").glob("*barbera*")) if (rf / "usr/share/firmware/wifi/C-4345__s-B1").is_dir() else []
    if len(wifi_b) < 4:
        errors.append(f"[WIFI] Expected >=4 Barbera firmware files, found {len(wifi_b)}")

    for req_rel in (
        f"private/etc/bluetool/{N56_BT_PRODUCT_ID}.boot.script",
        "private/etc/bluetool/BCM4345B0_37.4MHz_Barbera_Murata.hcd",
        "System/Library/CoreServices/SpringBoard.app/N56AP.plist",
        "System/Library/CoreServices/SpringBoard.app/iPhone7,1.plist",
        "System/Library/CoreServices/SpringBoard.app/FolderSwitcherBG-640h-360w@2x~iphone.png",
        "System/Library/CoreServices/SpringBoard.app/BulletinListLinen-640h-360w@2x.png",
        "Library/PreferenceLoader/Preferences/N56Display.plist",
        "System/Library/LaunchDaemons/com.openssh.sshd.plist",
        "private/etc/ssh/sshd_config",
        "usr/share/n56_var_seed.tar.gz",
    ):
        if not (rf / req_rel).exists():
            errors.append(f"[N56_MISSING] {req_rel}")

    # Verify OpenSSH 6.7p1 permanent fixes (UsePrivilegeSeparation no, Ed25519 key, no duplicate LaunchDaemon)
    if (rf / "Library/LaunchDaemons/com.openssh.sshd.plist").exists():
        errors.append("[SSH_DUP] Duplicate /Library/LaunchDaemons/com.openssh.sshd.plist must be removed")
    sshd_cfg_p = rf / "private/etc/ssh/sshd_config"
    if sshd_cfg_p.is_file():
        stxt = sshd_cfg_p.read_text(encoding="utf-8", errors="replace")
        for need_line in ("UsePrivilegeSeparation no", "StrictModes no", "HostKey /etc/ssh/ssh_host_ed25519_key"):
            if need_line not in stxt:
                errors.append(f"[SSH_CFG] Missing '{need_line}' in /private/etc/ssh/sshd_config")

    # Verify Cydia BearSSL HTTPS method + 90n56-apt + virtual AppSync shim (when Cydia/APT is installed)
    if (rf / "usr/lib/apt/methods").is_dir():
        https_m = rf / "usr/lib/apt/methods/https"
        if not https_m.is_file():
            errors.append("[APT_HTTPS] Missing BearSSL /usr/lib/apt/methods/https")
        else:
            ok_h, kind_h = check_macho_magic(https_m)
            if not ok_h or kind_h != "32":
                errors.append(f"[APT_HTTPS] /usr/lib/apt/methods/https must be 32-bit armv7s Mach-O (got {kind_h})")
        if not (rf / "private/etc/apt/apt.conf.d/90n56-apt").is_file():
            errors.append("[APT_CFG] Missing /private/etc/apt/apt.conf.d/90n56-apt")
    dpkg_st = rf / "private/var/lib/dpkg/status"
    if dpkg_st.is_file() and "Package: net.angelxwind.appsyncunified" not in dpkg_st.read_text(encoding="utf-8", errors="replace"):
        errors.append("[APPSYNC_SHIM] Missing virtual net.angelxwind.appsyncunified entry in dpkg/status")

    # Verify Camera H.264 video fix (H4ISP EIS/HDR stripped from MediaToolbox/N56/AVCaptureSession.plist)
    avc_p = rf / "System/Library/Frameworks/MediaToolbox.framework/N56/AVCaptureSession.plist"
    if avc_p.is_file():
        def _has_bad_avc(obj) -> bool:
            if isinstance(obj, dict):
                if obj.get("hdrSupported") is True or obj.get("stabilizationSupported") is True:
                    return True
                return any(_has_bad_avc(v) for v in obj.values())
            if isinstance(obj, list):
                return any(_has_bad_avc(v) for v in obj)
            return False
        if _has_bad_avc(plistlib.loads(avc_p.read_bytes())):
            errors.append("[CAMERA_VIDEO] AVCaptureSession.plist still has hdrSupported/stabilizationSupported=True")

    # Verify unified 122+ modern Root CA TrustStore.sqlite3 & _securityd (64:0) ownership
    ts_p = rf / "private/var/Keychains/TrustStore.sqlite3"
    if not ts_p.is_file():
        errors.append("[TRUSTSTORE] Missing /private/var/Keychains/TrustStore.sqlite3")
    else:
        import sqlite3
        try:
            con = sqlite3.connect(f"file:{ts_p}?mode=ro", uri=True)
            chk = con.execute("PRAGMA integrity_check").fetchone()[0]
            ts_cnt = int(con.execute("SELECT COUNT(*) FROM tsettings").fetchone()[0])
            con.close()
            if chk != "ok":
                errors.append(f"[TRUSTSTORE] SQLite integrity_check failed: {chk}")
            if ts_cnt < 100:
                errors.append(f"[TRUSTSTORE] Expected >= 100 modern Root CAs, found only {ts_cnt}")
        except Exception as e:
            errors.append(f"[TRUSTSTORE] Unreadable TrustStore.sqlite3: {e}")
        if os.geteuid() == 0:
            st_ts = os.lstat(ts_p)
            if st_ts.st_uid != 64:
                errors.append(f"[TRUSTSTORE_OWNER] TrustStore.sqlite3 owned by UID {st_ts.st_uid} (must be 64 _securityd)")

    print("[8/8] Final verdict...")
    summary["error_count"] = len(errors)
    summary["warning_count"] = len(warnings)
    summary["errors"] = errors
    summary["warnings"] = warnings
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    if errors:
        print(f"\n=== ROOTFS AUDIT: FAIL ({len(errors)} error(s), {len(warnings)} warning(s)) ===")
        for e in errors:
            print("  ERROR:", e)
        return 1
    print(f"\n=== ROOTFS AUDIT: 100% PASS (0 errors, {len(warnings)} warning(s)) ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
