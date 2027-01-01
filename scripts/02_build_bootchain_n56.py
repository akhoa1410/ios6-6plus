#!/usr/bin/env python3
"""
scripts/02_build_bootchain_n56.py
Pha 1.2.2 — Giai ma iBSS.n56 & iBEC.n56 bang key tu boot/keys.env, xac minh header iBoot ARM64,
va bang iBoot64Patcher, va dong goi IMG4 kem IM4M N56AP (CPID 0x7000, BDID 0x04) vao out/boot/.

Xuat ra:
  - out/boot/iBSS.n56.img4
  - out/boot/DeviceTree.n56ap.img4
  - out/boot/iBEC.n56.ramdisk.img4  (boot-args: -v rd=md0 nand-enable-reformat=1 -restore debug=0x2014e wdt=-1 amfi_get_out_of_my_way=1 cs_enforcement_disable=1)
  - out/boot/iBEC.n56.ios6.img4     (boot-args: -v radar_20804515=0 -use_hwpagesize rd=disk0s1s1 debug=0x14e wdt=-1 amfi_get_out_of_my_way=1 cs_enforcement_disable=1)
  - out/boot/iBEC.n56.ios6_gpt.img4 (boot-args tuong tu voi rd=disk0s2 phong truong hop clean GPT khong LwVM)
  - out/boot/kernelcache.n56.stock.img4   (Kernel 10.2.1 goc 100% dong goi IMG4)
  - out/boot/kernelcache.n56.ramdisk.img4 (Kernel 10.2.1 goc + 2-word AMFI ramdisk bpatch theo ios6-iphone5s/tools/sshrd.sh de dropbear SSH ramdisk chay duoc)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

from Crypto.Cipher import AES
import capstone
import pyimg4

ROOT_DIR = Path(__file__).resolve().parent.parent
KEYS_ENV_PATH = ROOT_DIR / "boot" / "keys.env"
ORIG_DIR = ROOT_DIR / "work" / "orig_n56"
WORK_BOOT_DIR = ROOT_DIR / "work" / "bootchain_n56"
OUT_BOOT_DIR = ROOT_DIR / "out" / "boot"
TOOLS_BIN = ROOT_DIR / "work" / "tools_bin"
SURREAL_DIR = Path.home() / "Desktop" / "surrealra1n"

FORBIDDEN_TOKENS = ("n66", "n66m", "n66ap", "n66map", "s8000", "s8003", "iphone8,2")

BOOTARGS_RAMDISK = (
    "-v rd=md0 nand-enable-reformat=1 -restore debug=0x2014e wdt=-1 "
    "amfi_get_out_of_my_way=1 cs_enforcement_disable=1"
)
BOOTARGS_IOS6_LWVM = (
    "-v radar_20804515=0 -use_hwpagesize rd=disk0s1s1 debug=0x14e wdt=-1 "
    "amfi_get_out_of_my_way=1 cs_enforcement_disable=1"
)
BOOTARGS_IOS6_GPT = (
    "-v radar_20804515=0 -use_hwpagesize rd=disk0s2 debug=0x14e wdt=-1 "
    "amfi_get_out_of_my_way=1 cs_enforcement_disable=1"
)


def assert_not_n66(label: str, text: str) -> None:
    low = text.lower()
    for tok in FORBIDDEN_TOKENS:
        if tok in low:
            raise RuntimeError(f"[FATAL] Phat hien chuoi cam '{tok}' trong {label}: {text!r}")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def find_tool(name: str) -> str:
    for cand in (
        TOOLS_BIN / name,
        SURREAL_DIR / "bin" / name,
    ):
        if cand.is_file() and os.access(cand, os.X_OK):
            return str(cand)
    w = shutil.which(name)
    if w:
        return w
    raise FileNotFoundError(f"Khong tim thay binary cong cu '{name}'. Hay chay ./scripts/00_setup_missing_tools.sh")


def load_and_verify_keys(env_path: Path) -> dict[str, str]:
    if not env_path.is_file():
        raise FileNotFoundError(f"Khong tim thay file key: {env_path}")
    vals: dict[str, str] = {}
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r'^([A-Z0-9_]+)\s*=\s*"?([^"\s#]*)"?\s*$', line)
        if m:
            vals[m.group(1)] = m.group(2).lower()

    expected_lens = {
        "N56_IBSS_IV": 32,
        "N56_IBSS_KEY": 64,
        "N56_IBEC_IV": 32,
        "N56_IBEC_KEY": 64,
        "IOS6_ROOTFS_KEY": 72,
    }
    for k, want_len in expected_lens.items():
        v = vals.get(k, "")
        if len(v) != want_len or not re.fullmatch(r"[0-9a-f]+", v):
            raise RuntimeError(
                f"Key '{k}' trong {env_path} khong hop le (do dai={len(v)}, can {want_len} ky tu hex)!"
            )
    return vals


def resolve_im4m() -> Path:
    """Tim va xac minh IM4M hop le cho chip A8 (CPID 0x7000), uu tien IM4M cua N56AP (BDID 0x04)."""
    dst_im4m = ROOT_DIR / "boot" / "IM4M.n56"
    candidates = [
        dst_im4m,
        *sorted((ROOT_DIR / "boot").glob("*.shsh*")),
        SURREAL_DIR / "iPhone7,1-im4m",
        ROOT_DIR / "work" / "sshrd_cache" / "IM4M8",
    ]
    # Ho tro trich ApImg4Ticket tu .shsh2 neu can
    shsh_dir = SURREAL_DIR / "shsh"
    if shsh_dir.is_dir():
        candidates.extend(sorted(shsh_dir.glob("*iPhone7,1*.shsh*")))

    for cand in candidates:
        if not cand.is_file():
            continue
        raw = cand.read_bytes()
        if raw.lstrip()[:1] in (b"<", b"b"):
            import plistlib

            pl = plistlib.loads(raw)
            raw = bytes(pl["ApImg4Ticket"])
        im4m = pyimg4.IM4M(raw)
        if im4m.chip_id != 0x7000:
            continue
        if im4m.board_id is not None and im4m.board_id != 0x04:
            # Chi chap nhan board_id == 0x04 neu co IM4M cua 6 Plus
            continue
        if cand != dst_im4m:
            dst_im4m.write_bytes(raw)
        print(
            f"  [OK] IM4M: {cand} -> chip_id={im4m.chip_id:#06x}, "
            f"board_id={im4m.board_id:#04x}, ecid={im4m.ecid:#x}"
        )
        return dst_im4m

    raise RuntimeError("Khong tim thay IM4M hop le cho iPhone7,1 (CPID 0x7000, BDID 0x04)!")


def decrypt_and_verify_iboot(
    img4_bin: str,
    im4p_path: Path,
    iv_hex: str,
    key_hex: str,
    out_dec: Path,
    stage_name: str,
) -> dict:
    assert_not_n66(stage_name, str(im4p_path))
    subprocess.run(
        [img4_bin, "-i", str(im4p_path), "-o", str(out_dec), "-k", iv_hex + key_hex],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    dec = out_dec.read_bytes()
    if len(dec) < 0x400:
        raise RuntimeError(f"{stage_name}: file sau giai ma qua nho ({len(dec)} bytes)")

    # Doi chieu doc lap voi AES-CBC cua Python de dam bao img4 giai ma chinh xac
    im4p = pyimg4.IM4P(im4p_path.read_bytes())
    ct = bytes(im4p.payload._data)
    py_dec = AES.new(bytes.fromhex(key_hex), AES.MODE_CBC, bytes.fromhex(iv_hex)).decrypt(
        ct[: (len(ct) // 16) * 16]
    )
    if dec[:0x400] != py_dec[:0x400]:
        raise RuntimeError(f"{stage_name}: ket qua giai ma giua img4 va PyCryptodome khong khop!")

    # Xac minh header iBoot ARM64:
    # 1. Entry stub ARM64 tai 0x00..0x3c (adrp x0,#0 = 0x90000000 hoac B = 0x14xxxxxx, va 16 lenh ARM64 hop le)
    word0 = struct.unpack_from("<I", dec, 0)[0]
    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
    insns = list(md.disasm(dec[:64], 0))
    if len(insns) != 16 or (word0 != 0x90000000 and (word0 & 0xFC000000) != 0x14000000):
        raise RuntimeError(
            f"[HEADER FAIL] {stage_name}: word0={word0:#010x}, decoded={len(insns)}/16 lenh ARM64! Sai key?"
        )

    # 2. Banner tai 0x200 ("iBoot* for n56, Copyright...") va version tai 0x280 ("iBoot-3406.42.5")
    stage_banner = dec[0x200:0x240].split(b"\x00", 1)[0].decode("ascii", errors="replace")
    if "for n56," not in stage_banner:
        raise RuntimeError(
            f"[HEADER FAIL] {stage_name}: banner @0x200 ({stage_banner!r}) khong phai 'for n56,'! Sai thiet bi hoac sai key?"
        )
    banner_region = dec[0x180:0x380]
    m_ver = re.search(rb"iBoot-[0-9.]+", banner_region)
    if not m_ver:
        raise RuntimeError(f"[HEADER FAIL] {stage_name}: khong tim thay banner 'iBoot-*' tai 0x180..0x380! Sai key?")
    iboot_ver = m_ver.group(0).decode("ascii")

    # Kiem tra chan tuyet doi n66
    dec_lower = dec.lower()
    if b"n66" in dec_lower:
        raise RuntimeError(f"[FATAL] {stage_name} sau giai ma chua chuoi n66!")

    print(
        f"  [OK] {stage_name:6s} decrypted: size={len(dec):7d} B, banner={stage_banner!r}, version={iboot_ver}"
    )
    return {
        "dec_path": str(out_dec.relative_to(ROOT_DIR)),
        "size": len(dec),
        "word0": f"{word0:#010x}",
        "stage_banner": stage_banner,
        "iboot_version": iboot_ver,
        "sha256": sha256_file(out_dec),
    }


def patch_iboot_and_pack_img4(
    patcher_bin: str,
    img4_bin: str,
    im4m_path: Path,
    dec_path: Path,
    patched_path: Path,
    out_img4: Path,
    fourcc: str,
    boot_args: str | None,
) -> dict:
    cmd = [patcher_bin, str(dec_path), str(patched_path)]
    if boot_args is not None:
        cmd.extend(["-b", boot_args])
    proc = subprocess.run(cmd, check=True, capture_output=True, text=True)

    dec_bytes = dec_path.read_bytes()
    pat_bytes = patched_path.read_bytes()
    if len(dec_bytes) != len(pat_bytes):
        raise RuntimeError(f"iBoot64Patcher lam thay doi kich thuoc {patched_path.name}")

    words_changed = sum(
        dec_bytes[i : i + 4] != pat_bytes[i : i + 4] for i in range(0, len(dec_bytes) & ~3, 4)
    )
    if words_changed == 0:
        raise RuntimeError(f"iBoot64Patcher khong thay doi bat ky word nao trong {patched_path.name}!")

    bootargs_offset = None
    if boot_args is not None:
        needle = boot_args.encode("ascii") + b"\x00"
        idx = pat_bytes.find(needle)
        if idx < 0:
            raise RuntimeError(
                f"Khong tim thay chuoi boot-args ({boot_args!r}) trong {patched_path.name}!\n"
                f"Output iBoot64Patcher:\n{proc.stdout}\n{proc.stderr}"
            )
        bootargs_offset = f"{idx:#x}"

    out_img4.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            img4_bin,
            "-i",
            str(patched_path),
            "-o",
            str(out_img4),
            "-M",
            str(im4m_path),
            "-A",
            "-T",
            fourcc,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )

    # Xac minh cau truc ASN.1 IMG4 bang pyimg4
    parsed_img4 = pyimg4.IMG4(out_img4.read_bytes())
    if parsed_img4.im4p.fourcc != fourcc:
        raise RuntimeError(f"{out_img4.name}: fourcc={parsed_img4.im4p.fourcc!r} != {fourcc!r}")
    if parsed_img4.im4m is None or parsed_img4.im4m.chip_id != 0x7000:
        raise RuntimeError(f"{out_img4.name}: thieu IM4M hoac sai chip_id!")

    print(
        f"  [OK] {out_img4.name:28s} fourcc={fourcc} words_changed={words_changed:3d}"
        + (f" bootargs@{bootargs_offset}" if bootargs_offset else "")
    )
    return {
        "img4_path": str(out_img4.relative_to(ROOT_DIR)),
        "size": out_img4.stat().st_size,
        "sha256": sha256_file(out_img4),
        "fourcc": fourcc,
        "words_changed": words_changed,
        "boot_args": boot_args,
        "boot_args_offset": bootargs_offset,
    }


def pack_devicetree_img4(im4m_path: Path, dt_im4p: Path, out_img4: Path) -> dict:
    assert_not_n66("DeviceTree", str(dt_im4p))
    orig_im4p = pyimg4.IM4P(dt_im4p.read_bytes())
    dt_raw = bytes(orig_im4p.payload.output().data)
    if b"n66ap" in dt_raw.lower() or b"n66map" in dt_raw.lower():
        raise RuntimeError("[FATAL] DeviceTree chua chuoi n66ap/n66map!")
    if b"n56ap" not in dt_raw.lower() and b"iphone7,1" not in dt_raw.lower():
        raise RuntimeError("[HEADER FAIL] DeviceTree khong chua chuoi dinh danh n56ap / iPhone7,1!")

    # Doi watch-companion (=1, khong dung tren iOS 6) trong /product sang camera-panorama (=1)
    # theo mo hinh DoubleSix (n61.py:panorama), vi iOS 10 chuyen camera-panorama sang /product/camera
    # khien Camera.app iOS 6 an che do Panorama tren iPhone7,x neu khong khoi phuc property nay.
    old_prop = b"watch-companion".ljust(32, b"\x00") + b"\x04\x00\x00\x00\x01\x00\x00\x00"
    new_prop = b"camera-panorama".ljust(32, b"\x00") + b"\x04\x00\x00\x00\x01\x00\x00\x00"
    if dt_raw.count(old_prop) != 1 or new_prop in dt_raw:
        raise RuntimeError(
            f"[FATAL] DeviceTree.n56ap property watch-companion/camera-panorama khong dung dinh dang "
            f"(old={dt_raw.count(old_prop)}, new={dt_raw.count(new_prop)})!"
        )
    dt_patched = dt_raw.replace(old_prop, new_prop, 1)
    patched_im4p_obj = pyimg4.IM4P(fourcc="rdtr", description=orig_im4p.description, payload=dt_patched)
    im4m_obj = pyimg4.IM4M(im4m_path.read_bytes())
    out_img4.write_bytes(pyimg4.IMG4(im4p=patched_im4p_obj, im4m=im4m_obj).output())

    parsed = pyimg4.IMG4(out_img4.read_bytes())
    if parsed.im4p.fourcc != "rdtr" or parsed.im4m.chip_id != 0x7000:
        raise RuntimeError(f"Loi xac minh IMG4 cho {out_img4.name}")
    if parsed.im4p.payload.output().data != dt_patched:
        raise RuntimeError(f"Round-trip payload mismatch tren {out_img4.name}")
    print(
        f"  [OK] {out_img4.name:28s} fourcc=rdtr "
        f"(verified n56ap/iPhone7,1 + camera-panorama=1 in /product)"
    )
    return {
        "img4_path": str(out_img4.relative_to(ROOT_DIR)),
        "size": out_img4.stat().st_size,
        "sha256": sha256_file(out_img4),
        "fourcc": "rdtr",
        "camera_panorama_patched": True,
    }


def pack_ramdisk_test_kernels(
    img4_bin: str,
    kpf_bin: str,
    kdiff_bin: str,
    im4m_path: Path,
    kc_im4p: Path,
    kc_raw: Path,
    out_stock_img4: Path,
    out_rd_img4: Path,
) -> dict:
    assert_not_n66("KernelCache", str(kc_im4p))
    # 1. Stock kernelcache IMG4 (nguyen ban 100%, fourcc rkrn)
    subprocess.run(
        [img4_bin, "-i", str(kc_im4p), "-o", str(out_stock_img4), "-M", str(im4m_path), "-T", "rkrn"],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    p_stock = pyimg4.IMG4(out_stock_img4.read_bytes())
    if p_stock.im4p.fourcc != "rkrn":
        raise RuntimeError("Sai fourcc tren kernelcache.n56.stock.img4")
    print(f"  [OK] {out_stock_img4.name:28s} fourcc=rkrn (100% unmodified stock 10.2.1 kernel)")

    # 2. Ramdisk SSH test kernelcache IMG4 (stock 10.2.1 + KPlooshFinder 2-word AMFI ramdisk bpatch,
    #    theo dung mo hinh ios6-iphone5s/tools/sshrd.sh de unsigned dropbear tren SSH ramdisk khong bi AMFI SIGKILL)
    kpf_raw = WORK_BOOT_DIR / "kc.n56.kpf.raw"
    kpf_bpatch = WORK_BOOT_DIR / "kc.n56.kpf.bpatch"
    subprocess.run([kpf_bin, str(kc_raw), str(kpf_raw)], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(
        [kdiff_bin, str(kc_raw), str(kpf_raw), str(kpf_bpatch)],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    subprocess.run(
        [
            img4_bin,
            "-i",
            str(kc_im4p),
            "-o",
            str(out_rd_img4),
            "-M",
            str(im4m_path),
            "-T",
            "rkrn",
            "-P",
            str(kpf_bpatch),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    p_rd = pyimg4.IMG4(out_rd_img4.read_bytes())
    if p_rd.im4p.fourcc != "rkrn":
        raise RuntimeError("Sai fourcc tren kernelcache.n56.ramdisk.img4")
    print(f"  [OK] {out_rd_img4.name:28s} fourcc=rkrn (stock 10.2.1 + AMFI bpatch cho SSH dropbear)")

    return {
        "stock_kernel_img4": {
            "img4_path": str(out_stock_img4.relative_to(ROOT_DIR)),
            "size": out_stock_img4.stat().st_size,
            "sha256": sha256_file(out_stock_img4),
        },
        "ramdisk_kernel_img4": {
            "img4_path": str(out_rd_img4.relative_to(ROOT_DIR)),
            "size": out_rd_img4.stat().st_size,
            "sha256": sha256_file(out_rd_img4),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build N56AP bootchain IMG4s (iBSS, iBEC, DeviceTree)")
    parser.add_argument(
        "--ios6-root-dev",
        default="disk0s1s1",
        choices=("disk0s1s1", "disk0s2"),
        help="Root device cho iBEC.n56.ios6.img4 (mac dinh: disk0s1s1 theo MASTER_PROMPT §3.1.5/§4.1)",
    )
    parser.add_argument(
        "--devicetree-only",
        action="store_true",
        help="Chi dong goi lai out/boot/DeviceTree.n56ap.img4 bang pyimg4 (khong can binary img4/iBoot64Patcher)",
    )
    args = parser.parse_args()

    print("=== [Pha 1.2.2] Giai ma, Va & Dong goi Bootchain N56AP (iOS 10.2.1 / 14D27) ===")
    keys = load_and_verify_keys(KEYS_ENV_PATH)
    print("  [OK] Da doc va xac minh 5 key tu boot/keys.env")

    im4m_path = resolve_im4m()
    WORK_BOOT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_BOOT_DIR.mkdir(parents=True, exist_ok=True)
    dt_im4p = ORIG_DIR / "DeviceTree.n56ap.im4p"
    if args.devicetree_only:
        if not dt_im4p.is_file():
            raise FileNotFoundError(f"Thieu {dt_im4p}. Hay chay scripts/01_extract_n56.py truoc!")
        meta_dt_img4 = pack_devicetree_img4(im4m_path, dt_im4p, OUT_BOOT_DIR / "DeviceTree.n56ap.img4")
        report_path = WORK_BOOT_DIR / "bootchain_manifest.json"
        if report_path.is_file():
            rep = json.loads(report_path.read_text(encoding="utf-8"))
            rep.setdefault("outputs", {})["DeviceTree"] = meta_dt_img4
            report_path.write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")
        print(f"\n[PASS] DeviceTree.n56ap.img4 da cap nhat (sha256={meta_dt_img4['sha256']})")
        return 0

    img4_bin = find_tool("img4")
    patcher_bin = find_tool("iBoot64Patcher")
    kpf_bin = find_tool("KPlooshFinder")
    kdiff_bin = find_tool("kerneldiff")

    ibss_im4p = ORIG_DIR / "iBSS.n56.RELEASE.im4p"
    ibec_im4p = ORIG_DIR / "iBEC.n56.RELEASE.im4p"
    dt_im4p = ORIG_DIR / "DeviceTree.n56ap.im4p"
    kc_im4p = ORIG_DIR / "kernelcache.release.n56"
    kc_raw = ORIG_DIR / "kernelcache.release.n56.raw"
    for req in (ibss_im4p, ibec_im4p, dt_im4p, kc_im4p, kc_raw):
        if not req.is_file():
            raise FileNotFoundError(f"Thieu {req}. Hay chay scripts/01_extract_n56.py truoc!")

    ibss_dec = WORK_BOOT_DIR / "iBSS.n56.dec"
    ibec_dec = WORK_BOOT_DIR / "iBEC.n56.dec"

    print("\n--- Giai ma & Xac minh Header iBoot ARM64 ---")
    meta_ibss_dec = decrypt_and_verify_iboot(
        img4_bin, ibss_im4p, keys["N56_IBSS_IV"], keys["N56_IBSS_KEY"], ibss_dec, "iBSS"
    )
    meta_ibec_dec = decrypt_and_verify_iboot(
        img4_bin, ibec_im4p, keys["N56_IBEC_IV"], keys["N56_IBEC_KEY"], ibec_dec, "iBEC"
    )

    print("\n--- Va iBoot64Patcher & Dong goi IMG4 vao out/boot/ ---")
    meta_ibss_img4 = patch_iboot_and_pack_img4(
        patcher_bin,
        img4_bin,
        im4m_path,
        ibss_dec,
        WORK_BOOT_DIR / "iBSS.n56.patched",
        OUT_BOOT_DIR / "iBSS.n56.img4",
        "ibss",
        None,
    )

    meta_dt_img4 = pack_devicetree_img4(
        im4m_path,
        dt_im4p,
        OUT_BOOT_DIR / "DeviceTree.n56ap.img4",
    )

    meta_ibec_rd = patch_iboot_and_pack_img4(
        patcher_bin,
        img4_bin,
        im4m_path,
        ibec_dec,
        WORK_BOOT_DIR / "iBEC.n56.ramdisk.patched",
        OUT_BOOT_DIR / "iBEC.n56.ramdisk.img4",
        "ibec",
        BOOTARGS_RAMDISK,
    )

    primary_ios6_args = BOOTARGS_IOS6_LWVM if args.ios6_root_dev == "disk0s1s1" else BOOTARGS_IOS6_GPT
    meta_ibec_ios6 = patch_iboot_and_pack_img4(
        patcher_bin,
        img4_bin,
        im4m_path,
        ibec_dec,
        WORK_BOOT_DIR / "iBEC.n56.ios6.patched",
        OUT_BOOT_DIR / "iBEC.n56.ios6.img4",
        "ibec",
        primary_ios6_args,
    )

    meta_ibec_ios6_gpt = patch_iboot_and_pack_img4(
        patcher_bin,
        img4_bin,
        im4m_path,
        ibec_dec,
        WORK_BOOT_DIR / "iBEC.n56.ios6_gpt.patched",
        OUT_BOOT_DIR / "iBEC.n56.ios6_gpt.img4",
        "ibec",
        BOOTARGS_IOS6_GPT,
    )

    meta_kernels = pack_ramdisk_test_kernels(
        img4_bin,
        kpf_bin,
        kdiff_bin,
        im4m_path,
        kc_im4p,
        kc_raw,
        OUT_BOOT_DIR / "kernelcache.n56.stock.img4",
        OUT_BOOT_DIR / "kernelcache.n56.ramdisk.img4",
    )

    report = {
        "im4m": str(im4m_path.relative_to(ROOT_DIR)),
        "im4m_sha256": sha256_file(im4m_path),
        "decrypted": {"iBSS": meta_ibss_dec, "iBEC": meta_ibec_dec},
        "outputs": {
            "iBSS": meta_ibss_img4,
            "DeviceTree": meta_dt_img4,
            "iBEC_ramdisk": meta_ibec_rd,
            "iBEC_ios6": meta_ibec_ios6,
            "iBEC_ios6_gpt": meta_ibec_ios6_gpt,
            **meta_kernels,
        },
    }
    report_path = WORK_BOOT_DIR / "bootchain_manifest.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"\n[PASS] Bootchain N56AP da san sang tai out/boot/ (manifest: {report_path.relative_to(ROOT_DIR)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
