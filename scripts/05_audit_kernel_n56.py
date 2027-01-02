#!/usr/bin/env python3
"""
scripts/05_audit_kernel_n56.py
Pha 2.3 — Kiem toan Disassembly & Toan ven Kernel N56AP (ke thua va mo rong repos/ios6-iphone5s/tools/audit_refs.py).

Kiem tra bat buoc dat 0 errors:
  1. Toan ven Mach-O 64-bit header & load commands (lief + struct).
  2. Doi chieu 100% byte thay doi giua stock_raw va patched_raw (khong co byte la ngoai danh sach patch),
     disassemble toan bo vung sua doi & code-cave bang capstone.
  3. Xac minh 100% dich nhay cua B, BL, B.cond, CBZ/CBNZ, TBZ/TBNZ: can chinh 4-byte, nam trong segment
     thuc thi (__TEXT_EXEC / __PLK_TEXT_EXEC), khac 0x00000000 va decode thanh lenh ARM64 hop le.
  4. Xac minh 100% lenh ADR va cap ADRP+ADD / ADRP+LDR/STR tro vao segment hop le trong Mach-O.
  5. Xac minh cac con tro ham 64-bit sua trong __DATA_CONST / __PLK_DATA_CONST tro vao code thuc thi hop le.
  6. Giai nen nguoc file .img4 xuat ra (kiem tra IM4M CPID 0x7000/BDID 0x04, complzss header, Adler32,
     28672-byte A8 extra trailer) va so khop byte-by-byte voi file .patched.raw.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
import zlib
from pathlib import Path

import capstone
import lief
import lzss
import pyimg4

ROOT_DIR = Path(__file__).resolve().parent.parent
EXEC_SEG_NAMES = {"__TEXT_EXEC", "__PLK_TEXT_EXEC"}


def sign_extend(val: int, bits: int) -> int:
    if val & (1 << (bits - 1)):
        return val - (1 << bits)
    return val


def parse_segments_raw(buf: bytes) -> list[dict]:
    magic, cputype, _sub, _ft, ncmds, sizeofcmds, _flags, _res = struct.unpack_from("<8I", buf, 0)
    if magic != 0xFEEDFACF or cputype != 0x0100000C:
        raise ValueError(f"Invalid ARM64 Mach-O header: magic={magic:#x}, cputype={cputype:#x}")
    pos = 32
    segs = []
    for _ in range(ncmds):
        cmd, sz = struct.unpack_from("<II", buf, pos)
        if cmd == 0x19:  # LC_SEGMENT_64
            name = buf[pos + 8 : pos + 24].rstrip(b"\x00").decode("ascii", "replace")
            vm, vs, fo, fs, maxp, initp, nsects, flg = struct.unpack_from("<QQQQiiII", buf, pos + 24)
            segs.append(
                {
                    "name": name,
                    "vmaddr": vm,
                    "vmsize": vs,
                    "fileoff": fo,
                    "filesize": fs,
                    "maxprot": maxp,
                    "initprot": initp,
                }
            )
        pos += sz
    return segs


def va_to_fo(segs: list[dict], va: int) -> tuple[int | None, str | None]:
    for s in segs:
        if s["name"] != "__TEXT" and s["filesize"] and s["vmaddr"] <= va < s["vmaddr"] + s["filesize"]:
            return s["fileoff"] + (va - s["vmaddr"]), s["name"]
    for s in segs:
        if s["filesize"] and s["vmaddr"] <= va < s["vmaddr"] + s["filesize"]:
            return s["fileoff"] + (va - s["vmaddr"]), s["name"]
    return None, None


def va_is_mapped(segs: list[dict], va: int) -> str | None:
    for s in segs:
        if s["name"] != "__PAGEZERO" and s["vmsize"] and s["vmaddr"] <= va < s["vmaddr"] + s["vmsize"]:
            return s["name"]
    return None


def fo_to_va(segs: list[dict], fo: int) -> tuple[int | None, str | None]:
    for s in segs:
        if s["name"] != "__TEXT" and s["filesize"] and s["fileoff"] <= fo < s["fileoff"] + s["filesize"]:
            return s["vmaddr"] + (fo - s["fileoff"]), s["name"]
    for s in segs:
        if s["filesize"] and s["fileoff"] <= fo < s["fileoff"] + s["filesize"]:
            return s["vmaddr"] + (fo - s["fileoff"]), s["name"]
    return None, None


def decode_branch(w: int, pc: int) -> tuple[str, int] | None:
    if (w & 0xFC000000) == 0x14000000:
        return ("B", pc + sign_extend(w & 0x03FFFFFF, 26) * 4)
    if (w & 0xFC000000) == 0x94000000:
        return ("BL", pc + sign_extend(w & 0x03FFFFFF, 26) * 4)
    if (w & 0xFF000010) == 0x54000000:
        return ("B.cond", pc + sign_extend((w >> 5) & 0x7FFFF, 19) * 4)
    if (w & 0x7E000000) == 0x34000000:
        op = "CBNZ" if (w & 0x01000000) else "CBZ"
        return (op, pc + sign_extend((w >> 5) & 0x7FFFF, 19) * 4)
    if (w & 0x7E000000) == 0x36000000:
        op = "TBNZ" if (w & 0x01000000) else "TBZ"
        return (op, pc + sign_extend((w >> 5) & 0x3FFF, 14) * 4)
    return None


def decode_adr_or_adrp(w: int, pc: int) -> tuple[str, int, int] | None:
    if (w & 0x9F000000) == 0x10000000:
        rd = w & 0x1F
        imm = sign_extend((((w >> 5) & 0x7FFFF) << 2) | ((w >> 29) & 0x3), 21)
        return ("ADR", rd, pc + imm)
    if (w & 0x9F000000) == 0x90000000:
        rd = w & 0x1F
        imm = sign_extend((((w >> 5) & 0x7FFFF) << 2) | ((w >> 29) & 0x3), 21) << 12
        return ("ADRP", rd, (pc & ~0xFFF) + imm)
    return None


def decode_add_or_mem_unsigned(w: int) -> tuple[str, int, int, int] | None:
    """Decode ADD Xd, Xn, #imm12 or unsigned-offset LDR/STR Rt, [Xn, #pimm]."""
    if (w & 0xFF800000) == 0x91000000:
        rd = w & 0x1F
        rn = (w >> 5) & 0x1F
        imm = (w >> 10) & 0xFFF
        if ((w >> 22) & 0x3) == 1:
            imm <<= 12
        return ("ADD", rd, rn, imm)
    # Unsigned immediate LDR/STR (size = bits 31:30, V = bit 26 == 0, opc = bits 23:22, bits 29:27 == 111, bits 25:24 == 01)
    if (w & 0x3B000000) == 0x39000000:
        size = (w >> 30) & 0x3
        opc = (w >> 22) & 0x3
        rt = w & 0x1F
        rn = (w >> 5) & 0x1F
        imm12 = (w >> 10) & 0xFFF
        byte_off = imm12 << size
        kind = "STR" if opc == 0 else "LDR"
        return (kind, rt, rn, byte_off)
    return None


def verify_img4_roundtrip(
    img4_path: Path,
    patched_raw: bytes,
    extra_path: Path | None,
    errors: list[str],
) -> dict:
    blob = img4_path.read_bytes()
    try:
        parsed = pyimg4.IMG4(blob)
    except Exception as exc:
        errors.append(f"IMG4 parse error on {img4_path}: {exc}")
        return {"ok": False}

    if parsed.im4p.fourcc != "rkrn":
        errors.append(f"IMG4 fourcc={parsed.im4p.fourcc!r}, expected 'rkrn'")
    if parsed.im4m is None:
        errors.append("IMG4 missing IM4M ticket")
    else:
        if parsed.im4m.chip_id != 0x7000:
            errors.append(f"IMG4 IM4M chip_id={parsed.im4m.chip_id:#x} != 0x7000 (A8)")
        if parsed.im4m.board_id is not None and parsed.im4m.board_id != 0x04:
            errors.append(f"IMG4 IM4M board_id={parsed.im4m.board_id:#x} != 0x04 (N56AP)")

    raw_payload = bytes(parsed.im4p.payload.output().data)
    if raw_payload[:8] != b"complzss":
        errors.append("IMG4 IM4P payload does not start with 'complzss' header")
        return {"ok": False}

    adler_hdr, dlen, clen, ver = struct.unpack_from(">IIII", raw_payload, 8)
    want_adler = zlib.adler32(patched_raw) & 0xFFFFFFFF
    if dlen != len(patched_raw):
        errors.append(f"complzss dlen={dlen} != patched_raw len={len(patched_raw)}")
    if adler_hdr != want_adler:
        errors.append(f"complzss adler32={adler_hdr:#010x} != expected {want_adler:#010x}")
    if ver != 1:
        errors.append(f"complzss version={ver} != 1")

    stream = raw_payload[0x180 : 0x180 + clen]
    trailer = raw_payload[0x180 + clen :]
    dec = lzss.decompress(stream)[:dlen]
    if dec != patched_raw:
        errors.append("IMG4 decompressed LZSS stream DOES NOT match patched_raw byte-for-byte!")

    if extra_path and extra_path.is_file():
        want_extra = extra_path.read_bytes()
        if trailer != want_extra:
            errors.append(
                f"IMG4 A8 extra trailer mismatch: got {len(trailer)} B, expected {len(want_extra)} B verbatim"
            )

    return {
        "ok": len(errors) == 0,
        "img4_size": len(blob),
        "img4_sha256": hashlib.sha256(blob).hexdigest(),
        "complzss_dlen": dlen,
        "complzss_clen": clen,
        "complzss_adler32": f"{adler_hdr:#010x}",
        "trailer_size": len(trailer),
        "byte_exact_roundtrip": dec == patched_raw,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Audit patched N56AP kernelcache (0-error gate)")
    ap.add_argument("--profile", choices=["minimal", "full", "all"], default=None,
                    help="Convenience profile mode (auto-resolves stock/patched/img4/meta paths)")
    ap.add_argument("--stock-raw", default=None)
    ap.add_argument("--patched-raw", default=None)
    ap.add_argument("--img4", default=None)
    ap.add_argument("--extra", default=str(ROOT_DIR / "work" / "orig_n56" / "kernelcache.release.n56.extra"))
    ap.add_argument("--meta-json", default=None)
    ap.add_argument("--out-json", default=None)
    args = ap.parse_args()

    if args.profile is not None:
        profiles = ["minimal", "full"] if args.profile == "all" else [args.profile]
        stock_default = str(ROOT_DIR / "work" / "orig_n56" / "kernelcache.release.n56.raw")
        overall_rc = 0
        for prof in profiles:
            sub_args = argparse.Namespace(
                stock_raw=args.stock_raw or stock_default,
                patched_raw=str(ROOT_DIR / "work" / "kernel_n56" / f"kernelcache.n56.{prof}.patched.raw"),
                img4=str(ROOT_DIR / "out" / "boot" / f"kernelcache.n56.{prof}.img4"),
                extra=args.extra,
                meta_json=str(ROOT_DIR / "work" / "kernel_n56" / f"patch_log_{prof}.json"),
                out_json=args.out_json if len(profiles) == 1 else None,
            )
            rc = _audit_one(sub_args)
            if rc != 0:
                overall_rc = rc
        return overall_rc

    if not args.stock_raw or not args.patched_raw:
        ap.error("Either --profile {minimal,full,all} or both --stock-raw and --patched-raw are required.")
    return _audit_one(args)


def _audit_one(args: argparse.Namespace) -> int:
    stock_path = Path(args.stock_raw)
    patched_path = Path(args.patched_raw)
    stock = stock_path.read_bytes()
    patched = patched_path.read_bytes()

    errors: list[str] = []
    warnings: list[str] = []

    print(f"=== [Pha 2.3] Kiem toan Kernel N56AP: {patched_path.name} ===")

    # 1. Mach-O header & load commands check
    if len(stock) != len(patched):
        errors.append(f"Size mismatch: stock={len(stock)} vs patched={len(patched)}")

    segs_stock = parse_segments_raw(stock)
    segs_patched = parse_segments_raw(patched)
    if segs_stock != segs_patched:
        errors.append("Mach-O LC_SEGMENT_64 table changed unexpectedly between stock and patched!")

    # Kiem tra header + toan bo load commands (offset 0 .. 32+sizeofcmds) khong bi sua doi
    sizeofcmds = struct.unpack_from("<I", stock, 20)[0]
    if stock[: 32 + sizeofcmds] != patched[: 32 + sizeofcmds]:
        errors.append("Mach-O header/load commands bytes [0 .. 32+sizeofcmds) were modified!")

    lief_bin = lief.parse(str(patched_path))
    if lief_bin is None or len(lief_bin.segments) != len(segs_patched):
        errors.append("LIEF failed to validate patched Mach-O load commands!")
    else:
        print(f"  [OK] Mach-O 64-bit Header & {len(lief_bin.commands)} Load Commands intact")

    # Doc metadata (neu co) de biet cac vung inline data/string trong cave va doi chieu 100% byte sua doi
    inline_data_vas: set[int] = set()
    declared_edits: dict[int, tuple[int, int]] = {}
    meta = None
    if args.meta_json:
        meta = json.loads(Path(args.meta_json).read_text(encoding="utf-8"))
        for d_range in meta.get("inline_data_ranges", []):
            v0 = int(d_range["va_start"], 16)
            v1 = int(d_range["va_end"], 16)
            for va in range(v0, v1, 4):
                inline_data_vas.add(va)
        for p_rec in meta.get("patches", []):
            for ed in p_rec.get("edits", []):
                fo_ed = int(ed["fileoff"])
                old_w = int(ed["old_word"], 16)
                new_w = int(ed["new_word"], 16)
                declared_edits[fo_ed] = (old_w, new_w)

    # 2. Quet toan bo word thay doi
    changed_fos: list[int] = []
    n_limit = min(len(stock), len(patched)) & ~3
    for fo in range(0, n_limit, 4):
        if stock[fo : fo + 4] != patched[fo : fo + 4]:
            changed_fos.append(fo)
    if len(stock) == len(patched) and stock[n_limit:] != patched[n_limit:]:
        errors.append("Trailing non-word-aligned bytes changed at end of file")

    if not changed_fos:
        errors.append("No bytes changed between stock and patched kernel!")

    if meta is not None:
        expected_changed_fos = {fo for fo, (ow, nw) in declared_edits.items() if ow != nw}
        unaccounted = sorted(set(changed_fos) - expected_changed_fos)
        unapplied = []
        for fo, (ow, nw) in sorted(declared_edits.items()):
            got_old = struct.unpack_from("<I", stock, fo)[0]
            got_new = struct.unpack_from("<I", patched, fo)[0]
            if got_old != ow or got_new != nw:
                unapplied.append(fo)
        if unaccounted:
            errors.append(f"Unaccounted modified words at file offsets: {[hex(x) for x in unaccounted[:10]]}")
        if unapplied:
            errors.append(f"Declared edits not reflected in binary at file offsets: {[hex(x) for x in unapplied[:10]]}")

    # Gom cac word thay doi thanh clusters lien tiep de disassemble va theo doi cap ADRP+ADD/LDR
    clusters: list[list[int]] = []
    for fo in changed_fos:
        if clusters and fo - clusters[-1][-1] <= 8:
            # Dien day cac word o giua neu cach 4 byte de giu lien mach ADRP -> ADD/LDR
            prev = clusters[-1][-1]
            for mid in range(prev + 4, fo + 4, 4):
                clusters[-1].append(mid)
        else:
            clusters.append([fo])

    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)

    branches_checked = 0
    adrp_pairs_checked = 0
    adr_checked = 0
    data_ptrs_checked = 0
    code_words_disassembled = 0

    for cl in clusters:
        va0, seg_name = fo_to_va(segs_patched, cl[0])
        if va0 is None or seg_name is None:
            errors.append(f"Modified word at unmapped file offset {cl[0]:#x}")
            continue

        if seg_name in EXEC_SEG_NAMES:
            adrp_state: dict[int, tuple[int, int]] = {}  # reg -> (page_va, adrp_pc)
            for fo in cl:
                va, sname = fo_to_va(segs_patched, fo)
                if va is None or sname not in EXEC_SEG_NAMES:
                    errors.append(f"Cluster crosses out of executable segment at FO {fo:#x}")
                    continue
                if va in inline_data_vas:
                    adrp_state.clear()
                    continue

                w_new = struct.unpack_from("<I", patched, fo)[0]
                w_old = struct.unpack_from("<I", stock, fo)[0]
                if w_new == 0 and w_old == 0:
                    continue

                # Capstone decode check
                ins_list = list(md.disasm(patched[fo : fo + 4], va))
                if len(ins_list) != 1:
                    errors.append(f"Invalid ARM64 instruction @ VA {va:#x} (FO {fo:#x}): word={w_new:#010x}")
                    continue
                code_words_disassembled += 1

                # Branch check (B, BL, B.cond, CBZ/CBNZ, TBZ/TBNZ)
                br = decode_branch(w_new, va)
                if br is not None:
                    b_kind, tgt_va = br
                    branches_checked += 1
                    if (tgt_va & 3) != 0:
                        errors.append(f"{b_kind} @ {va:#x} -> unaligned target {tgt_va:#x}")
                    else:
                        tgt_fo, tgt_seg = va_to_fo(segs_patched, tgt_va)
                        if tgt_fo is None or tgt_seg not in EXEC_SEG_NAMES:
                            errors.append(
                                f"{b_kind} @ {va:#x} -> target {tgt_va:#x} outside executable segments (seg={tgt_seg})"
                            )
                        elif tgt_va in inline_data_vas:
                            errors.append(f"{b_kind} @ {va:#x} -> lands inside inline data @ {tgt_va:#x}")
                        else:
                            tgt_w = struct.unpack_from("<I", patched, tgt_fo)[0]
                            if tgt_w == 0:
                                errors.append(f"{b_kind} @ {va:#x} -> lands on zero word @ {tgt_va:#x}")
                            elif len(list(md.disasm(patched[tgt_fo : tgt_fo + 4], tgt_va))) != 1:
                                errors.append(
                                    f"{b_kind} @ {va:#x} -> target {tgt_va:#x} ({tgt_w:#010x}) is not valid ARM64"
                                )

                # ADR / ADRP + ADD/LDR check
                a_info = decode_adr_or_adrp(w_new, va)
                if a_info is not None:
                    akind, rd, aval = a_info
                    if akind == "ADR":
                        adr_checked += 1
                        adrp_state.pop(rd, None)
                        mseg = va_is_mapped(segs_patched, aval)
                        if mseg is None:
                            errors.append(f"ADR x{rd} @ {va:#x} -> unmapped target {aval:#x}")
                    else:
                        mseg = va_is_mapped(segs_patched, aval)
                        if mseg is None:
                            errors.append(f"ADRP x{rd} @ {va:#x} -> unmapped page {aval:#x}")
                        adrp_state[rd] = (aval, va)
                    continue

                use_info = decode_add_or_mem_unsigned(w_new)
                if use_info is not None:
                    ukind, rd_or_rt, rn, uoff = use_info
                    if rn in adrp_state:
                        page_va, adrp_pc = adrp_state[rn]
                        full_va = page_va + uoff
                        adrp_pairs_checked += 1
                        mseg = va_is_mapped(segs_patched, full_va)
                        if mseg is None:
                            errors.append(
                                f"ADRP@{adrp_pc:#x} + {ukind}@{va:#x} -> unmapped target VA {full_va:#x}"
                            )
                        if ukind == "ADD" and rd_or_rt == rn:
                            adrp_state.pop(rn, None)
                        elif ukind == "LDR" and rd_or_rt == rn:
                            adrp_state.pop(rn, None)
        else:
            # Data segments: kiem tra neu sua con tro 64-bit 0xfffffff0........
            aligned_start = cl[0] & ~7
            aligned_end = (cl[-1] + 4 + 7) & ~7
            for p_fo in range(aligned_start, aligned_end, 8):
                if p_fo + 8 > len(patched):
                    continue
                if stock[p_fo : p_fo + 8] == patched[p_fo : p_fo + 8]:
                    continue
                q_old = struct.unpack_from("<Q", stock, p_fo)[0]
                q_new = struct.unpack_from("<Q", patched, p_fo)[0]
                if (q_old >> 32) == 0xFFFFFFF0 or (q_new >> 32) == 0xFFFFFFF0:
                    if (q_new >> 32) == 0xFFFFFFF0:
                        data_ptrs_checked += 1
                        p_va, _ = fo_to_va(segs_patched, p_fo)
                        t_fo, t_seg = va_to_fo(segs_patched, q_new)
                        if (q_new & 3) != 0 or t_fo is None or t_seg not in EXEC_SEG_NAMES:
                            errors.append(
                                f"64-bit code pointer @ {p_va:#x} -> invalid target {q_new:#x} (seg={t_seg})"
                            )
                        else:
                            tw = struct.unpack_from("<I", patched, t_fo)[0]
                            if tw == 0 or len(list(md.disasm(patched[t_fo : t_fo + 4], q_new))) != 1:
                                errors.append(f"64-bit code pointer @ {p_va:#x} -> {q_new:#x} lands on invalid code")

    print(
        f"  [OK] Changed words={len(changed_fos)} | Code words disassembled={code_words_disassembled} | "
        f"Branches verified={branches_checked} | ADRP pairs={adrp_pairs_checked} | ADR={adr_checked} | Data ptrs={data_ptrs_checked}"
    )

    img4_summary = None
    if args.img4:
        img4_p = Path(args.img4)
        extra_p = Path(args.extra) if args.extra else None
        img4_summary = verify_img4_roundtrip(img4_p, patched, extra_p, errors)
        if img4_summary.get("byte_exact_roundtrip"):
            print(
                f"  [OK] IMG4 Round-Trip Byte-Exact PASS: {img4_p.name} "
                f"(dlen={img4_summary['complzss_dlen']}, trailer={img4_summary['trailer_size']} B)"
            )

    summary = {
        "patched_raw": str(patched_path),
        "patched_raw_sha256": hashlib.sha256(patched).hexdigest(),
        "changed_words": len(changed_fos),
        "clusters": len(clusters),
        "code_words_disassembled": code_words_disassembled,
        "branches_checked": branches_checked,
        "adrp_pairs_checked": adrp_pairs_checked,
        "adr_checked": adr_checked,
        "data_ptrs_checked": data_ptrs_checked,
        "img4_roundtrip": img4_summary,
        "error_count": len(errors),
        "errors": errors,
        "warnings": warnings,
    }
    if args.out_json:
        out_j = Path(args.out_json)
        out_j.parent.mkdir(parents=True, exist_ok=True)
        out_j.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    if errors:
        print(f"\n[AUDIT FAIL] {len(errors)} errors detected:")
        for e in errors:
            print(f"  - {e}")
        return 1

    print(f"\n[AUDIT PASS] 0 errors ({patched_path.name})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
