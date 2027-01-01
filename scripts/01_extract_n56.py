#!/usr/bin/env python3
"""
scripts/01_extract_n56.py
Pha 1.2.1 — Trinh sat 4 IPSW, trich xuat thanh phan N56AP + reference kernels (N102AP A8, N69AP SE),
giai nen sang raw Mach-O ARM64 (*.raw) bang pyimg4, va xac minh magic 0xfeedfacf.

Tuan thu AGENTS.md:
- Khoa cung thiet bi iPhone 6 Plus (iPhone7,1 / N56AP, CPID 0x7000, BDID 0x04).
- CAM tuyet doi lay bat ky thanh phan nao mang nhan n66 / n66m / s8000 / s8003 cho n56.
"""
from __future__ import annotations

import hashlib
import json
import os
import plistlib
import shutil
import struct
import sys
import zipfile
from pathlib import Path

import pyimg4

ROOT_DIR = Path(__file__).resolve().parent.parent
IPSW_DIR = ROOT_DIR / "ipsw"
ORIG_N56_DIR = ROOT_DIR / "work" / "orig_n56"
REF_KERNELS_DIR = ROOT_DIR / "work" / "ref_kernels"

FORBIDDEN_N56_TOKENS = ("n66", "n66m", "n66ap", "n66map", "s8000", "s8003", "iphone8,2")
MACHO_MAGIC_64 = 0xFEEDFACF
CPU_TYPE_ARM64 = 0x0100000C


def assert_not_n66(label: str, path_or_text: str) -> None:
    low = path_or_text.lower()
    for tok in FORBIDDEN_N56_TOKENS:
        if tok in low:
            raise RuntimeError(
                f"[FATAL SECURITY GATE] Phat hien chuoi cam '{tok}' trong {label}: {path_or_text!r} "
                "(Vi pham AGENTS.md §1 — CAM dung thanh phan n66/n66m cho N56AP!)"
            )


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def discover_ipsws(ipsw_dir: Path) -> dict[str, dict]:
    """Quet thu muc ipsw/ bang zipfile va xac minh BuildManifest.plist + Restore.plist ben trong."""
    found: dict[str, dict] = {}
    if not ipsw_dir.is_dir():
        raise FileNotFoundError(f"Khong tim thay thu muc IPSW: {ipsw_dir}")

    for p in sorted(ipsw_dir.glob("*.ipsw")):
        if not zipfile.is_zipfile(p):
            continue
        with zipfile.ZipFile(p, "r") as zf:
            names = set(zf.namelist())
            if "BuildManifest.plist" not in names:
                continue
            bm = plistlib.loads(zf.read("BuildManifest.plist"))
            rp = plistlib.loads(zf.read("Restore.plist")) if "Restore.plist" in names else {}

        ver = bm.get("ProductVersion", "")
        build = bm.get("ProductBuildVersion", "")
        prods = list(bm.get("SupportedProductTypes", []))

        info = {
            "ipsw_path": str(p),
            "ipsw_name": p.name,
            "product_version": ver,
            "build_version": build,
            "supported_products": prods,
            "build_manifest": bm,
            "restore_plist": rp,
        }

        if build == "14D27" and "iPhone7,1" in prods:
            found["n56_1021"] = info
        elif build == "14D27" and "iPod7,1" in prods:
            found["n102_1021"] = info
        elif build == "14D27" and "iPhone8,4" in prods:
            found["se_1021"] = info
        elif build == "10B350" and "iPhone5,1" in prods:
            found["ios6_10B350"] = info

    required = ("n56_1021", "n102_1021", "se_1021", "ios6_10B350")
    missing = [k for k in required if k not in found]
    if missing:
        raise RuntimeError(f"Thieu IPSW bat buoc trong {ipsw_dir}: {missing}")
    return found


def get_erase_identity(bm: dict, device_class: str) -> dict:
    want = device_class.lower()
    fallback = None
    for bi in bm.get("BuildIdentities", []):
        info = bi.get("Info", {})
        if info.get("DeviceClass", "").lower() != want:
            continue
        if info.get("RestoreBehavior") == "Erase":
            return bi
        if fallback is None:
            fallback = bi
    if fallback is None:
        raise KeyError(f"Khong tim thay BuildIdentity cho DeviceClass={device_class!r}")
    return fallback


def extract_member_atomic(ipsw_path: Path, member: str, out_path: Path) -> dict:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_suffix(out_path.suffix + ".tmp")
    h = hashlib.sha256()
    total = 0
    with zipfile.ZipFile(ipsw_path, "r") as zf:
        with zf.open(member, "r") as src, tmp_path.open("wb") as dst:
            while buf := src.read(1 << 20):
                dst.write(buf)
                h.update(buf)
                total += len(buf)
    tmp_path.replace(out_path)
    return {
        "member": member,
        "out_path": str(out_path.relative_to(ROOT_DIR)),
        "size": total,
        "sha256": h.hexdigest(),
    }


def decompress_kernel_im4p(im4p_path: Path, raw_out_path: Path) -> dict:
    blob = im4p_path.read_bytes()
    im4p = pyimg4.IM4P(blob)
    if im4p.payload.encrypted:
        raise RuntimeError(f"Kernelcache {im4p_path.name} bi ma hoa bat thuong (iOS 10.2.1 phai la plaintext)!")

    # Tach trailer/extra (neu co, vi du KPP tren A9 SE) truoc khi decompress
    raw_payload = bytes(im4p.payload.output().data)
    header_dlen = None
    header_clen = None
    raw_trailer = b""
    if raw_payload[:8] == b"complzss":
        _adler, header_dlen, header_clen, _ver = struct.unpack(">IIII", raw_payload[8:24])
        raw_trailer = raw_payload[0x180 + header_clen :]

    extra_from_pyimg4 = bytes(im4p.payload.extra or b"")
    im4p.payload.decompress()
    raw_macho = bytes(im4p.payload.data)

    if header_dlen is not None and len(raw_macho) != header_dlen:
        # Phong truong hop pyimg4 gop trailer vao cuoi luong neu khong tach
        if len(raw_macho) > header_dlen and raw_macho.endswith(raw_trailer) and raw_trailer:
            raw_macho = raw_macho[:header_dlen]
        else:
            raise RuntimeError(
                f"{im4p_path.name}: kich thuoc sau giai nen ({len(raw_macho)}) != complzss dlen ({header_dlen})"
            )

    if len(raw_macho) < 32:
        raise RuntimeError(f"{im4p_path.name}: du lieu giai nen qua ngan ({len(raw_macho)} bytes)")

    magic, cputype, cpusubtype, filetype, ncmds, sizeofcmds, flags, _reserved = struct.unpack_from(
        "<IIIIIIII", raw_macho, 0
    )
    if magic != MACHO_MAGIC_64:
        raise RuntimeError(
            f"[MAGIC FAIL] {im4p_path.name}: magic={magic:#010x} (bat buoc 0xfeedfacf)"
        )
    if cputype != CPU_TYPE_ARM64:
        raise RuntimeError(
            f"[ARCH FAIL] {im4p_path.name}: cputype={cputype:#010x} (bat buoc ARM64 0x0100000c)"
        )

    tmp_raw = raw_out_path.with_suffix(raw_out_path.suffix + ".tmp")
    tmp_raw.write_bytes(raw_macho)
    tmp_raw.replace(raw_out_path)

    trailer_bytes = extra_from_pyimg4 if extra_from_pyimg4 else raw_trailer
    extra_path_rel = None
    if trailer_bytes:
        extra_path = raw_out_path.with_suffix(".extra")
        extra_path.write_bytes(trailer_bytes)
        extra_path_rel = str(extra_path.relative_to(ROOT_DIR))

    return {
        "im4p": str(im4p_path.relative_to(ROOT_DIR)),
        "raw": str(raw_out_path.relative_to(ROOT_DIR)),
        "fourcc": im4p.fourcc,
        "description": im4p.description,
        "raw_size": len(raw_macho),
        "raw_sha256": sha256_bytes(raw_macho),
        "magic": f"{magic:#010x}",
        "cputype": f"{cputype:#010x}",
        "ncmds": ncmds,
        "complzss_dlen": header_dlen,
        "complzss_clen": header_clen,
        "extra_size": len(trailer_bytes),
        "extra_path": extra_path_rel,
    }


def verify_im4p_basic(im4p_path: Path, expected_fourcc: str, expect_encrypted: bool) -> dict:
    im4p = pyimg4.IM4P(im4p_path.read_bytes())
    if im4p.fourcc != expected_fourcc:
        raise RuntimeError(
            f"{im4p_path.name}: fourcc={im4p.fourcc!r} != mong doi {expected_fourcc!r}"
        )
    if bool(im4p.payload.encrypted) != expect_encrypted:
        raise RuntimeError(
            f"{im4p_path.name}: encrypted={im4p.payload.encrypted} != mong doi {expect_encrypted}"
        )
    return {
        "fourcc": im4p.fourcc,
        "description": im4p.description,
        "encrypted": bool(im4p.payload.encrypted),
        "kbag_count": len(im4p.payload.keybags),
    }


def main() -> int:
    print("=== [Pha 1.2.1] Trinh sat 4 IPSW & Trich xuat N56AP + Reference Kernels ===")
    ipsws = discover_ipsws(IPSW_DIR)
    for k, v in ipsws.items():
        print(f"  [IPSW] {k:12s}: {v['ipsw_name']} (iOS {v['product_version']} / {v['build_version']}, {v['supported_products']})")

    # 1. Xac minh BuildIdentity N56AP (iPhone 6 Plus)
    n56_info = ipsws["n56_1021"]
    bi_n56 = get_erase_identity(n56_info["build_manifest"], "n56ap")
    chip_id = int(str(bi_n56.get("ApChipID", "0x0")), 16)
    board_id = int(str(bi_n56.get("ApBoardID", "0x0")), 16)
    if (chip_id, board_id) != (0x7000, 0x04):
        raise RuntimeError(f"Sai ApChipID/ApBoardID cho n56ap: ({chip_id:#x}, {board_id:#x}) != (0x7000, 0x04)")

    m_n56 = bi_n56["Manifest"]
    n56_paths = {
        "iBSS": m_n56["iBSS"]["Info"]["Path"],
        "iBEC": m_n56["iBEC"]["Info"]["Path"],
        "DeviceTree": m_n56["DeviceTree"]["Info"]["Path"],
        "KernelCache": m_n56["KernelCache"]["Info"]["Path"],
        "RestoreRamDisk": m_n56["RestoreRamDisk"]["Info"]["Path"],
        "OS": m_n56["OS"]["Info"]["Path"],
    }

    # HARD ASSERT chan n66 / n66m tren MOI duong dan n56
    for comp_key, rel_member in n56_paths.items():
        assert_not_n66(f"n56.{comp_key}", rel_member)

    ORIG_N56_DIR.mkdir(parents=True, exist_ok=True)
    REF_KERNELS_DIR.mkdir(parents=True, exist_ok=True)

    # Kiem tra khong ton tai file n66 rac trong work/orig_n56
    for existing in ORIG_N56_DIR.iterdir():
        assert_not_n66("work/orig_n56 existing file", existing.name)

    extracted_n56 = {}
    print("\n--- Trich xuat 4 thanh phan N56AP vao work/orig_n56/ ---")
    for comp_key, expected_name in (
        ("iBSS", "iBSS.n56.RELEASE.im4p"),
        ("iBEC", "iBEC.n56.RELEASE.im4p"),
        ("DeviceTree", "DeviceTree.n56ap.im4p"),
        ("KernelCache", "kernelcache.release.n56"),
    ):
        member = n56_paths[comp_key]
        assert_not_n66(comp_key, member)
        if Path(member).name != expected_name:
            raise RuntimeError(f"Ten file trong BuildManifest ({Path(member).name}) != {expected_name}")
        out_file = ORIG_N56_DIR / expected_name
        assert_not_n66(comp_key, str(out_file))
        rec = extract_member_atomic(Path(n56_info["ipsw_path"]), member, out_file)
        extracted_n56[comp_key] = rec
        print(f"  [OK] {expected_name:28s} ({rec['size']:10d} B) sha256={rec['sha256'][:16]}...")

    # Xac minh IM4P metadata cho iBSS, iBEC, DeviceTree
    extracted_n56["iBSS"]["im4p_meta"] = verify_im4p_basic(ORIG_N56_DIR / "iBSS.n56.RELEASE.im4p", "ibss", True)
    extracted_n56["iBEC"]["im4p_meta"] = verify_im4p_basic(ORIG_N56_DIR / "iBEC.n56.RELEASE.im4p", "ibec", True)
    extracted_n56["DeviceTree"]["im4p_meta"] = verify_im4p_basic(ORIG_N56_DIR / "DeviceTree.n56ap.im4p", "dtre", False)

    # 2. Trich xuat reference kernels: n102 (iPod7,1 A8) va SE (n69 + n69u)
    print("\n--- Trich xuat Reference Kernels vao work/ref_kernels/ ---")
    n102_info = ipsws["n102_1021"]
    bi_n102 = get_erase_identity(n102_info["build_manifest"], "n102ap")
    kc_n102_member = bi_n102["Manifest"]["KernelCache"]["Info"]["Path"]
    rec_n102 = extract_member_atomic(
        Path(n102_info["ipsw_path"]), kc_n102_member, REF_KERNELS_DIR / Path(kc_n102_member).name
    )
    print(f"  [OK] {Path(kc_n102_member).name:28s} ({rec_n102['size']:10d} B) sha256={rec_n102['sha256'][:16]}...")

    se_info = ipsws["se_1021"]
    bi_n69 = get_erase_identity(se_info["build_manifest"], "n69ap")
    kc_n69_member = bi_n69["Manifest"]["KernelCache"]["Info"]["Path"]
    rec_n69 = extract_member_atomic(
        Path(se_info["ipsw_path"]), kc_n69_member, REF_KERNELS_DIR / Path(kc_n69_member).name
    )
    print(f"  [OK] {Path(kc_n69_member).name:28s} ({rec_n69['size']:10d} B) sha256={rec_n69['sha256'][:16]}...")

    bi_n69u = get_erase_identity(se_info["build_manifest"], "n69uap")
    kc_n69u_member = bi_n69u["Manifest"]["KernelCache"]["Info"]["Path"]
    rec_n69u = extract_member_atomic(
        Path(se_info["ipsw_path"]), kc_n69u_member, REF_KERNELS_DIR / Path(kc_n69u_member).name
    )
    print(f"  [OK] {Path(kc_n69u_member).name:28s} ({rec_n69u['size']:10d} B) sha256={rec_n69u['sha256'][:16]}...")

    # 3. Giai nen sang raw Mach-O ARM64 (*.raw) va kiem tra magic 0xfeedfacf
    print("\n--- Giai nen Kernelcache -> Raw Mach-O ARM64 & Kiem tra Magic 0xfeedfacf ---")
    decompressed = {}
    for tag, im4p_file in (
        ("n56", ORIG_N56_DIR / "kernelcache.release.n56"),
        ("n102", REF_KERNELS_DIR / "kernelcache.release.n102"),
        ("n69", REF_KERNELS_DIR / "kernelcache.release.n69"),
        ("n69u", REF_KERNELS_DIR / "kernelcache.release.n69u"),
    ):
        raw_out = im4p_file.with_name(im4p_file.name + ".raw")
        meta = decompress_kernel_im4p(im4p_file, raw_out)
        decompressed[tag] = meta
        print(
            f"  [OK] {raw_out.name:32s} magic={meta['magic']} cpu={meta['cputype']} "
            f"size={meta['raw_size']:10d} extra={meta['extra_size']:6d} sha256={meta['raw_sha256'][:16]}..."
        )

    # 4. Xac minh IPSW iOS 6.1.4 (10B350)
    ios6_info = ipsws["ios6_10B350"]
    bi_n41 = get_erase_identity(ios6_info["build_manifest"], "n41ap")
    ios6_rootfs_dmg = bi_n41["Manifest"]["OS"]["Info"]["Path"]

    manifest_out = {
        "target": {
            "model": "iPhone7,1",
            "board": "n56ap",
            "cpid": "0x7000",
            "bdid": "0x04",
            "page_size": 4096,
        },
        "ipsws": {
            k: {
                "name": v["ipsw_name"],
                "path": v["ipsw_path"],
                "version": v["product_version"],
                "build": v["build_version"],
                "products": v["supported_products"],
            }
            for k, v in ipsws.items()
        },
        "n56_manifest_paths": n56_paths,
        "ios6_10B350_rootfs_dmg": ios6_rootfs_dmg,
        "extracted_n56": extracted_n56,
        "ref_kernels": {"n102": rec_n102, "n69": rec_n69, "n69u": rec_n69u},
        "decompressed_kernels": decompressed,
    }
    manifest_json_path = ORIG_N56_DIR / "extract_manifest.json"
    manifest_json_path.write_text(json.dumps(manifest_out, indent=2) + "\n", encoding="utf-8")
    print(f"\n[PASS] Da ghi manifest chi tiet tai {manifest_json_path.relative_to(ROOT_DIR)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
