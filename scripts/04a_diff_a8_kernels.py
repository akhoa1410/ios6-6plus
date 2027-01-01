#!/usr/bin/env python3
"""
scripts/04a_diff_a8_kernels.py
Pha 2.1 — Phan tich Mach-O bang lief + capstone tren kernelcache.release.n56.raw (iPhone 6 Plus, A8 T7000)
doi chieu voi kernelcache.release.n102.raw (iPod touch 6G, A8 T7000) va kernelcache.release.n69.raw (iPhone SE, A9).

Xuat ban do Kext + Core XNU anchors + Code-cave free regions + Phan tich OIS Camera ISP vao:
  work/02_kext_map_n56.json
"""
from __future__ import annotations

import hashlib
import json
import xml.etree.ElementTree as ET
import re
import struct
import sys
from pathlib import Path

import capstone
import lief

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "repos" / "n0ir"))
from n0ir.kernel import arm64, macho  # noqa: E402

N56_RAW = ROOT_DIR / "work" / "orig_n56" / "kernelcache.release.n56.raw"
N102_RAW = ROOT_DIR / "work" / "ref_kernels" / "kernelcache.release.n102.raw"
N69_RAW = ROOT_DIR / "work" / "ref_kernels" / "kernelcache.release.n69.raw"
OUT_JSON = ROOT_DIR / "work" / "02_kext_map_n56.json"


def parse_top_macho_lief(raw_path: Path) -> dict:
    b = lief.parse(str(raw_path))
    if b is None:
        raise RuntimeError(f"LIEF khong doc duoc Mach-O: {raw_path}")
    segs = []
    for s in b.segments:
        segs.append(
            {
                "name": s.name,
                "vmaddr": f"{s.virtual_address:#018x}",
                "vmaddr_int": s.virtual_address,
                "vmsize": s.virtual_size,
                "fileoff": s.file_offset,
                "filesize": s.file_size,
                "init_prot": s.init_protection,
                "max_prot": s.max_protection,
                "sections": [
                    {
                        "name": sec.name,
                        "vmaddr": f"{sec.virtual_address:#018x}",
                        "size": sec.size,
                        "offset": sec.offset,
                    }
                    for sec in s.sections
                ],
            }
        )
    return {
        "path": str(raw_path.relative_to(ROOT_DIR)),
        "size": raw_path.stat().st_size,
        "cpu_type": str(b.header.cpu_type),
        "ncmds": len(b.commands),
        "segments": segs,
    }


def parse_inner_macho_segments(raw: bytes, kc: macho.KernelCache, hdr_fo: int) -> dict[str, dict]:
    if raw[hdr_fo : hdr_fo + 4] != b"\xcf\xfa\xed\xfe":
        return {}
    ncmds = struct.unpack_from("<I", raw, hdr_fo + 16)[0]
    pos = hdr_fo + 32
    out: dict[str, dict] = {}
    for _ in range(ncmds):
        cmd, sz = struct.unpack_from("<II", raw, pos)
        if cmd == 0x19:  # LC_SEGMENT_64
            sname = raw[pos + 8 : pos + 24].rstrip(b"\x00").decode("ascii", "replace")
            vm, vs, _sfo, fs = struct.unpack_from("<QQQQ", raw, pos + 24)
            if vs > 0:
                try:
                    real_fo = kc.va_to_off(vm)
                except Exception:
                    real_fo = None
                out[sname] = {
                    "vmaddr": f"{vm:#018x}",
                    "vmaddr_int": vm,
                    "vmsize": vs,
                    "fileoff": real_fo,
                    "filesize": fs,
                }
        pos += sz
    return out


def _parse_osserialize_xml(xml_str: str) -> dict:
    root = ET.fromstring(xml_str)
    id_map: dict[str, object] = {}

    def decode(el: ET.Element) -> object:
        oid = el.attrib.get("ID")
        tag = el.tag
        if tag == "reference":
            return id_map.get(el.attrib.get("IDREF", ""))
        if tag in ("string", "key"):
            val: object = el.text or ""
        elif tag == "integer":
            t = (el.text or "0").strip()
            val = int(t, 16) if t.startswith(("0x", "0X", "-0x")) else int(t)
        elif tag == "true":
            val = True
        elif tag == "false":
            val = False
        elif tag == "array":
            val = [decode(c) for c in el]
        elif tag == "dict":
            d = {}
            children = list(el)
            idx = 0
            while idx + 1 < len(children):
                if children[idx].tag == "key":
                    k = children[idx].text or ""
                    d[k] = decode(children[idx + 1])
                    idx += 2
                else:
                    idx += 1
            val = d
        else:
            val = el.text or ""
        if oid is not None:
            id_map[oid] = val
        return val

    for child in root:
        res = decode(child)
        if isinstance(res, dict):
            return res
    return {}


def extract_prelink_kexts(raw: bytes, kc: macho.KernelCache) -> dict[str, dict]:
    pi_seg = next((s for s in kc.segments if s.name == "__PRELINK_INFO"), None)
    if pi_seg is None:
        raise RuntimeError("Khong tim thay __PRELINK_INFO trong kernelcache")
    xml_bytes = bytes(raw[pi_seg.fileoff : pi_seg.fileoff + pi_seg.filesize]).split(b"\x00", 1)[0]
    pl = _parse_osserialize_xml("<osserialize>" + xml_bytes.decode("utf-8", "replace") + "</osserialize>")
    items = pl.get("_PrelinkInfoDictionary", [])
    kexts: dict[str, dict] = {}
    for item in items:
        bid = item.get("CFBundleIdentifier")
        if not bid:
            continue
        load_addr = item.get("_PrelinkExecutableLoadAddr")
        exec_size = item.get("_PrelinkExecutableSize", 0)
        kmod_info = item.get("_PrelinkKmodInfo", 0)
        if isinstance(load_addr, int) and load_addr != 0:
            load_va = load_addr & 0xFFFFFFFFFFFFFFFF
            try:
                fo = kc.va_to_off(load_va)
            except Exception:
                fo = None
        else:
            load_va = None
            fo = None

        inner_segs = parse_inner_macho_segments(raw, kc, fo) if fo is not None else {}
        te = inner_segs.get("__TEXT_EXEC")
        te_sha256 = None
        if te and te["fileoff"] is not None and te["filesize"] > 0:
            t_fo = te["fileoff"]
            te_sha256 = hashlib.sha256(raw[t_fo : t_fo + te["filesize"]]).hexdigest()

        kexts[bid] = {
            "bundle_id": bid,
            "version": item.get("CFBundleVersion", ""),
            "executable_name": item.get("CFBundleExecutable", ""),
            "load_va": f"{load_va:#018x}" if load_va else None,
            "load_fileoff": fo,
            "executable_size": exec_size,
            "kmod_info_va": f"{(kmod_info & 0xFFFFFFFFFFFFFFFF):#018x}" if kmod_info else None,
            "segments": {
                k: {kk: vv for kk, vv in v.items() if kk != "vmaddr_int"}
                for k, v in inner_segs.items()
            },
            "text_exec_sha256": te_sha256,
        }
    return kexts


def find_zero_caves(raw: bytes, kc: macho.KernelCache, min_bytes: int = 256) -> list[dict]:
    """Tim cac vung padding zero o cuoi __TEXT_EXEC va __PLK_TEXT_EXEC de dat code-cave an toan."""
    caves = []
    for s in kc.segments:
        if s.name not in ("__TEXT_EXEC", "__PLK_TEXT_EXEC"):
            continue
        blob = raw[s.fileoff : s.fileoff + s.filesize]
        # Quet cac day 0x00 dai >= min_bytes can chinh 16-byte
        i = 0
        n = len(blob)
        while i < n:
            if blob[i : i + 16] != b"\x00" * 16:
                i += 16
                continue
            start = i
            while i + 16 <= n and blob[i : i + 16] == b"\x00" * 16:
                i += 16
            length = i - start
            if length >= min_bytes:
                va_start = s.vmaddr + start
                caves.append(
                    {
                        "segment": s.name,
                        "va_start": f"{va_start:#018x}",
                        "va_end": f"{(va_start + length):#018x}",
                        "fileoff_start": s.fileoff + start,
                        "size": length,
                    }
                )
    return caves


def locate_core_xnu_anchors(raw: bytes, kc: macho.KernelCache) -> dict[str, dict]:
    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)

    def dis_preview(va: int, count: int = 6) -> list[str]:
        fo = kc.va_to_off(va)
        return [
            f"{ins.address:#x}: {ins.mnemonic} {ins.op_str}".strip()
            for ins in md.disasm(raw[fo : fo + count * 4], va)
        ]

    anchors: dict[str, dict] = {}
    probe_strings = {
        "vm_page_4k_radar_20804515": b"radar_20804515",
        "vm_page_4k_use_hwpagesize": b"-use_hwpagesize",
        "bsd_init_mount_common": b'"mount_common(): mount of',
        "exec_mach_imgact_apple0": b"executable_path=",
        "amfi_bootarg_gate": b"amfi_get_out_of_my_way",
        "cs_enforcement_bootarg_gate": b"cs_enforcement_disable",
        "task_for_pid_posix_check": b"task_for_pid",
    }
    for key, needle in probe_strings.items():
        if key == "bsd_init_mount_common":
            sva = arm64.find_cstring_prefix(kc, needle)
        else:
            sva = arm64.find_cstring(kc, needle)
        refs = arm64.xrefs_to_va(kc, sva, limit=4) if sva else []
        anchors[key] = {
            "string": needle.decode("ascii", "replace"),
            "string_va": f"{sva:#018x}" if sva else None,
            "string_fileoff": kc.va_to_off(sva) if sva else None,
            "xrefs_va": [f"{r:#018x}" for r in refs],
            "xrefs_fileoff": [kc.va_to_off(r) for r in refs],
            "disasm_at_first_xref": dis_preview(refs[0]) if refs else [],
        }

    # Tim exec_fat_imgact & vm_map / shared_region_base_arm bang chu ky lenh
    exec_Blob = b"".join(
        bytes(raw[s.fileoff : s.fileoff + s.filesize]) for s in kc.segments if s.name == "__TEXT_EXEC"
    )
    te_seg = next(s for s in kc.segments if s.name == "__TEXT_EXEC")

    for label, sig_words in (
        ("exec_fat_imgact_arm32_grade", (0xB9409102, 0x32081FE3)),
        ("vm_shared_region_base_arm", (0x52A3401B, 0x52A4C01A)),
        ("commpage_populate_arm32", (0x1297FFE1,)),
        ("task_for_pid_port_to_task_anchor", (0xB9401A68, 0x340000A8)),
    ):
        pat = struct.pack(f"<{len(sig_words)}I", *sig_words)
        idx = exec_Blob.find(pat)
        if idx >= 0 and idx % 4 == 0:
            va = te_seg.vmaddr + idx
            anchors[label] = {
                "va": f"{va:#018x}",
                "fileoff": te_seg.fileoff + idx,
                "disasm": dis_preview(va, 5),
            }
    return anchors


def inspect_ois_and_camera_strings(raw: bytes, kext_entry: dict) -> dict:
    segs = kext_entry.get("segments", {})
    t_seg = segs.get("__TEXT")
    if not t_seg or t_seg["fileoff"] is None:
        return {}
    blob = raw[t_seg["fileoff"] : t_seg["fileoff"] + t_seg["filesize"]]
    ois_hits = sorted(
        {
            m.group(0).decode("ascii", "replace")
            for m in re.finditer(rb"[A-Za-z0-9_:/.-]*(?:OIS|ois|Flicker|Gyro|Actuator|Tele|ISP|Cam)[A-Za-z0-9_:/.-]*", blob)
            if 4 <= len(m.group(0)) <= 64
        }
    )
    return {
        "ois_related_symbol_count": sum(1 for s in ois_hits if "ois" in s.lower()),
        "ois_samples": [s for s in ois_hits if "ois" in s.lower()][:25],
        "actuator_samples": [s for s in ois_hits if "actuator" in s.lower()][:15],
    }


def main() -> int:
    print("=== [Pha 2.1] Phan tich Mach-O & Doi chieu Kernel A8 (n56 vs n102) va SE (n69) ===")
    for p in (N56_RAW, N102_RAW, N69_RAW):
        if not p.is_file():
            raise FileNotFoundError(f"Thieu raw kernel: {p}")

    lief_n56 = parse_top_macho_lief(N56_RAW)
    lief_n102 = parse_top_macho_lief(N102_RAW)
    lief_n69 = parse_top_macho_lief(N69_RAW)

    raw56 = N56_RAW.read_bytes()
    raw102 = N102_RAW.read_bytes()
    raw69 = N69_RAW.read_bytes()

    kc56 = macho.KernelCache(raw56)
    kc102 = macho.KernelCache(raw102)
    kc69 = macho.KernelCache(raw69)

    kexts56 = extract_prelink_kexts(raw56, kc56)
    kexts102 = extract_prelink_kexts(raw102, kc102)
    kexts69 = extract_prelink_kexts(raw69, kc69)

    print(f"  [OK] Tong so Kext: n56={len(kexts56)}, n102={len(kexts102)}, n69={len(kexts69)}")

    # Phan loai cac nhom kext trong yeu theo MASTER_PROMPT §2.1
    categories = {
        "keystore_sep": ("AppleKeyStore", "SEP", "IOAESAccelerator"),
        "amfi_sandbox": ("AppleMobileFileIntegrity", "sandbox", "pthread"),
        "display_iomfb_iosurface": ("IOMobileFramebuffer", "MobileGraphics", "M2Scaler", "IOSurface", "DisplayPipe", "CLCD", "JPEG"),
        "gpu_powervr_gx6450": ("AGX", "IMG", "SGX", "IOAccelerator", "GPUPower"),
        "multitouch": ("Multitouch", "HID"),
        "camera_isp": ("CamIn", "ISP", "Pearl", "Camera"),
        "wifi_wlan": ("80211", "BCMWLAN", "WiFi"),
        "battery_pmu_aop": ("GasGauge", "PMU", "Oscar", "SPU", "RTBuddy"),
    }

    critical_kexts: dict[str, list[dict]] = {cat: [] for cat in categories}
    for bid, info in sorted(kexts56.items()):
        for cat, keywords in categories.items():
            if any(kw.lower() in bid.lower() for kw in keywords):
                in_102 = kexts102.get(bid)
                in_69 = kexts69.get(bid)
                entry = {
                    **info,
                    "present_in_n102": in_102 is not None,
                    "present_in_n69": in_69 is not None,
                    "byte_identical_text_exec_vs_n102": bool(
                        in_102 and info["text_exec_sha256"] and info["text_exec_sha256"] == in_102["text_exec_sha256"]
                    ),
                    "byte_identical_text_exec_vs_n69": bool(
                        in_69 and info["text_exec_sha256"] and info["text_exec_sha256"] == in_69["text_exec_sha256"]
                    ),
                    "n102_load_va": in_102["load_va"] if in_102 else None,
                    "n69_load_va": in_69["load_va"] if in_69 else None,
                }
                if cat == "camera_isp":
                    entry["n56_ois_inspection"] = inspect_ois_and_camera_strings(raw56, info)
                    if in_102:
                        entry["n102_ois_inspection"] = inspect_ois_and_camera_strings(raw102, in_102)
                critical_kexts[cat].append(entry)

    # Kext chi co tren n56 ma khong co tren n102 (dac trung iPhone 6 Plus: Baseband, GasGauge, OIS, Barometer, NFC...)
    only_n56_vs_n102 = sorted(set(kexts56.keys()) - set(kexts102.keys()))
    only_n102_vs_n56 = sorted(set(kexts102.keys()) - set(kexts56.keys()))

    core_anchors_n56 = locate_core_xnu_anchors(raw56, kc56)
    caves_n56 = find_zero_caves(raw56, kc56, min_bytes=512)

    # Kiem tra DisablePowerForUILock / AppleMultitouchSPI tren n56
    mt_strings = {}
    for s_probe in (
        b"AppleMultitouchSPI",
        b"AppleMultitouchN1SPI",
        b"AppleEmbeddedMultitouch",
        b"DisablePowerForUILock",
        b"bootload",
    ):
        pos = raw56.find(s_probe)
        mt_strings[s_probe.decode()] = f"{kc56.off_to_va(pos):#018x}" if pos >= 0 else None

    out_doc = {
        "summary": {
            "n56_total_kexts": len(kexts56),
            "n102_total_kexts": len(kexts102),
            "n69_total_kexts": len(kexts69),
            "shared_n56_n102": len(set(kexts56) & set(kexts102)),
            "only_in_n56_vs_n102": only_n56_vs_n102,
            "only_in_n102_vs_n56": only_n102_vs_n56,
        },
        "top_macho": {
            "n56": lief_n56,
            "n102": lief_n102,
            "n69": lief_n69,
        },
        "core_xnu_anchors_n56": core_anchors_n56,
        "multitouch_probe_n56": mt_strings,
        "zero_code_caves_n56": caves_n56,
        "critical_kexts_n56": critical_kexts,
        "all_kexts_n56": kexts56,
    }

    OUT_JSON.write_text(json.dumps(out_doc, indent=2) + "\n", encoding="utf-8")

    print("\n--- Tom tat Kext trong yeu tren N56AP (doi chieu A8 N102AP) ---")
    for cat, entries in critical_kexts.items():
        print(f"  [{cat}] ({len(entries)} kexts):")
        for e in entries:
            te = e["segments"].get("__TEXT_EXEC", {})
            print(
                f"    - {e['bundle_id']:48s} VA={te.get('vmaddr','N/A')} "
                f"FO={str(te.get('fileoff','N/A')):8s} eq_n102={str(e['byte_identical_text_exec_vs_n102']):5s}"
            )
            if cat == "camera_isp" and e.get("n56_ois_inspection"):
                ois_i = e["n56_ois_inspection"]
                print(
                    f"        -> OIS symbols in n56: {ois_i.get('ois_related_symbol_count', 0)} "
                    f"samples={ois_i.get('ois_samples', [])[:5]}"
                )

    print("\n--- Vung Code-Cave Zero Padding (>= 512 B) trong N56AP ---")
    for c in caves_n56[-6:]:
        print(f"    - {c['segment']:16s} {c['va_start']} .. {c['va_end']} (FO={c['fileoff_start']:#x}, {c['size']} B)")

    print("\n--- Multitouch Probe Strings tren N56AP ---")
    for k, v in mt_strings.items():
        print(f"    - {k:28s}: {v}")

    print(f"\n[PASS] Da ghi ban do Kext day du tai {OUT_JSON.relative_to(ROOT_DIR)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
