#!/usr/bin/env python3
"""
scripts/04_patch_kernel_n56.py
Pha 2.2 — Pipeline va Kernel XNU 10.2.1 (14D27) cho iPhone 6 Plus (iPhone7,1 / N56AP, Apple A8 T7000).

Tuan thu tuyet doi AGENTS.md & MASTER_PROMPT.md:
  1. Khong hardcode offset mu: 100% diem va duoc dinh vi dong bang chu ky ma may / C-string xref /
     bang cau truc (sysent, MIG, IOExternalMethodDispatch sMethods) + kiem tra ngu canh >= 16 lenh
     ARM64 xung quanh (da che truong PC-relative) doi chieu truc tiep voi kernel A8 n102 & 14D27 n69.
     Neu tim ra 0 hoac >= 2 vi tri khong phan biet duoc -> in disassembly capstone va DUNG LOI NGAY.
  2. Bao toan tuyet doi Hardware Page Size 4 KB cua chip A8 (-use_hwpagesize, radar_20804515=0);
     LOAI BO 100% workaround 16 KB cua chip A9 (mmap_fourk, mprotect_compat, ustk_align,
     load_machfile_resid, machfile_cs_hdr, madvise_inner, arm64ul commpage mirror).
  3. Chia thanh 6 nhom mo-dun doc lap, ho tro 2 profile:
       - minimal : Nhom 1 (Core 32-bit & 4K) + Nhom 2 (No-SEP) + Nhom 3 (AMFI/Sandbox/p30/arm64ul)
                   + Nhom 4 toi gian (IOSurface/IOMFB core) -> len SpringBoard + cam ung an toan.
       - full    : Du ca 6 nhom (+ Apple80211 Wi-Fi 32-bit, Nhom 4 mo rong GPU/IOFence/JPEG/Gamma/Planes/Accel,
                   Nhom 5 p31_touch DisablePowerForUILock, Nhom 6 p29 Camera ISP qua --with-camera).
  4. Dong goi IMG4 dung dinh dang complzss goc cua Apple tren A8 (Adler32 + dlen chi tinh tren Mach-O,
     noi nguyen ven 28,672 B trailer .extra phia sau luong LZSS) + boot/IM4M.n56 (CPID 0x7000, BDID 0x04).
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
import zlib
from dataclasses import dataclass, field
from pathlib import Path

import capstone
import keystone
import lzss
import pyimg4

ROOT_DIR = Path(__file__).resolve().parent.parent
ORIG_RAW = ROOT_DIR / "work" / "orig_n56" / "kernelcache.release.n56.raw"
ORIG_EXTRA = ROOT_DIR / "work" / "orig_n56" / "kernelcache.release.n56.extra"
ORIG_IM4P = ROOT_DIR / "work" / "orig_n56" / "kernelcache.release.n56"
REF_N102_RAW = ROOT_DIR / "work" / "ref_kernels" / "kernelcache.release.n102.raw"
REF_N69_RAW = ROOT_DIR / "work" / "ref_kernels" / "kernelcache.release.n69.raw"
KEXT_MAP_JSON = ROOT_DIR / "work" / "02_kext_map_n56.json"
IM4M_PATH = ROOT_DIR / "boot" / "IM4M.n56"

WORK_KERNEL_DIR = ROOT_DIR / "work" / "kernel_n56"
OUT_BOOT_DIR = ROOT_DIR / "out" / "boot"
TOOLS_BIN = ROOT_DIR / "work" / "tools_bin"
SURREAL_DIR = Path.home() / "Desktop" / "surrealra1n"

FORBIDDEN_TOKENS = ("n66", "n66m", "n66ap", "n66map", "s8000", "s8003", "iphone8,2")
EXEC_SEG_NAMES = ("__TEXT_EXEC", "__PLK_TEXT_EXEC")
NOP = 0xD503201F
RET = 0xD65F03C0

MD = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
KS = keystone.Ks(keystone.KS_ARCH_ARM64, keystone.KS_MODE_LITTLE_ENDIAN)


def assert_not_n66(label: str, text: str) -> None:
    low = text.lower()
    for tok in FORBIDDEN_TOKENS:
        if tok in low:
            raise RuntimeError(f"[FATAL] Phat hien dinh danh cam '{tok}' trong {label}: {text!r}")


def find_tool_optional(name: str) -> str | None:
    for cand in (TOOLS_BIN / name, SURREAL_DIR / "bin" / name):
        if cand.is_file() and os.access(cand, os.X_OK):
            return str(cand)
    return shutil.which(name)


def find_tool(name: str) -> str:
    found = find_tool_optional(name)
    if found:
        return found
    raise FileNotFoundError(f"Khong tim thay cong cu '{name}'. Hay chay ./scripts/00_setup_missing_tools.sh")


def sign_extend(val: int, bits: int) -> int:
    if val & (1 << (bits - 1)):
        return val - (1 << bits)
    return val


def enc_b(src: int, dst: int) -> int:
    d = (dst - src) >> 2
    if not (-(1 << 25) <= d < (1 << 25)):
        raise ValueError(f"B out of range: {src:#x} -> {dst:#x}")
    return 0x14000000 | (d & 0x03FFFFFF)


def enc_bl(src: int, dst: int) -> int:
    d = (dst - src) >> 2
    if not (-(1 << 25) <= d < (1 << 25)):
        raise ValueError(f"BL out of range: {src:#x} -> {dst:#x}")
    return 0x94000000 | (d & 0x03FFFFFF)


def enc_adr(pc: int, dst: int, rd: int) -> int:
    delta = dst - pc
    if not (-(1 << 20) <= delta < (1 << 20)):
        raise ValueError(f"ADR out of range: {pc:#x} -> {dst:#x} (delta={delta:#x})")
    immlo = delta & 3
    immhi = (delta >> 2) & 0x7FFFF
    return 0x10000000 | (immlo << 29) | (immhi << 5) | (rd & 0x1F)


def enc_adrp(pc: int, page_va: int, rd: int) -> int:
    delta = ((page_va & ~0xFFF) - (pc & ~0xFFF)) >> 12
    if not (-(1 << 20) <= delta < (1 << 20)):
        raise ValueError(f"ADRP out of range: {pc:#x} -> {page_va:#x}")
    immlo = delta & 3
    immhi = (delta >> 2) & 0x7FFFF
    return 0x90000000 | (immlo << 29) | (immhi << 5) | (rd & 0x1F)


def enc_ldr_u64(rt: int, rn: int, byte_off: int) -> int:
    if byte_off < 0 or (byte_off & 7) != 0 or (byte_off >> 3) > 0xFFF:
        raise ValueError(f"LDR X{rt}, [X{rn}, #{byte_off:#x}] invalid unsigned offset")
    return 0xF9400000 | (((byte_off >> 3) & 0xFFF) << 10) | ((rn & 0x1F) << 5) | (rt & 0x1F)


def cb_to_b(word: int) -> int:
    imm19 = sign_extend((word >> 5) & 0x7FFFF, 19)
    return 0x14000000 | (imm19 & 0x03FFFFFF)


def mask_arm64(w: int) -> int:
    """Che cac truong dia chi PC-relative / page offset de so khop ngu canh giua cac kernel 14D27."""
    # B / BL
    if (w & 0x7C000000) == 0x14000000:
        return w & 0xFC000000
    # ADRP / ADR
    if (w & 0x9F000000) in (0x90000000, 0x10000000):
        return w & 0x9F00001F
    # ADD immediate (che imm12 vi thuong di kem ADRP pageoff; giu sf/op/S/shift/Rn/Rd)
    if (w & 0x7F800000) == 0x11000000:
        return w & 0xFFC003FF
    # Unsigned-offset LDR/STR (che imm12 vi thuong di kem ADRP GOT/data; giu size/opc/Rn/Rt)
    if (w & 0x3B000000) == 0x39000000:
        return w & 0xFFC003FF
    return w


def disasm_word(word: int, va: int) -> str:
    raw = struct.pack("<I", word)
    ins = list(MD.disasm(raw, va))
    if not ins:
        return f".word {word:#010x}"
    return f"{ins[0].mnemonic} {ins[0].op_str}".strip()


def asm_cave(base_va: int, src: str, fixups: dict[str, object] | None = None) -> list[int]:
    """Assemble ARM64 cave source bang keystone trong .venv (0 phu thuoc llvm-mc/macOS)."""
    fixups = fixups or {}
    clean_lines: list[str] = []
    fix_positions: dict[int, object] = {}
    insn_idx = 0
    for raw_line in src.strip().splitlines():
        line = raw_line.split("//", 1)[0].strip()
        if not line:
            continue
        if line.endswith(":"):
            clean_lines.append(line)
            continue
        if line.startswith(".inst "):
            tok = line.split()[1]
            if tok in fixups:
                fix_positions[insn_idx] = fixups[tok]
                clean_lines.append("nop")
                insn_idx += 1
                continue
        clean_lines.append(line)
        insn_idx += 1

    joined = "\n".join(clean_lines)
    enc, _ = KS.asm(joined)
    if not enc or (len(enc) % 4) != 0:
        raise RuntimeError(f"Keystone assemble failed for cave @ {base_va:#x}:\n{joined}")
    words = list(struct.unpack(f"<{len(enc) // 4}I", bytes(enc)))
    if len(words) != insn_idx:
        raise RuntimeError(
            f"Keystone instruction count mismatch @ {base_va:#x}: got {len(words)}, expected {insn_idx}"
        )
    for idx, fn in fix_positions.items():
        pc = base_va + 4 * idx
        words[idx] = fn(pc) if callable(fn) else int(fn)
    # Xac minh 100% word sinh ra decode thanh lenh ARM64 hop le bang capstone
    for i, w in enumerate(words):
        pc = base_va + 4 * i
        if len(list(MD.disasm(struct.pack("<I", w), pc))) != 1:
            raise RuntimeError(f"Generated invalid ARM64 word {w:#010x} @ {pc:#x}")
    return words


def str_to_words(data: bytes) -> list[int]:
    b = data + b"\x00"
    while len(b) % 4 != 0:
        b += b"\x00"
    return list(struct.unpack(f"<{len(b) // 4}I", b))


@dataclass
class Segment:
    name: str
    vmaddr: int
    vmsize: int
    fileoff: int
    filesize: int


@dataclass
class EditRecord:
    va: int
    fileoff: int
    old_word: int
    new_word: int
    old_asm: str
    new_asm: str
    is_cave: bool
    is_inline_data: bool
    note: str


@dataclass
class PatchRecord:
    name: str
    group: int
    group_title: str
    source: str
    kext: str
    anchor_va: int
    anchor_fo: int
    context_score: str
    description: str
    edits: list[EditRecord] = field(default_factory=list)


_MASKED_INDEX_CACHE: dict[bytes, dict[int, list[tuple[int, list[int], int]]]] = {}


class RawKernel:
    def __init__(self, raw_bytes: bytes, label: str):
        self.label = label
        self.stock = bytes(raw_bytes)
        self.buf = bytearray(raw_bytes)
        magic, cputype, _, _, ncmds = struct.unpack_from("<5I", self.stock, 0)
        if magic != 0xFEEDFACF or cputype != 0x0100000C:
            raise ValueError(f"[{label}] Invalid ARM64 Mach-O magic={magic:#x} cputype={cputype:#x}")
        pos = 32
        self.segments: list[Segment] = []
        for _ in range(ncmds):
            cmd, sz = struct.unpack_from("<II", self.stock, pos)
            if cmd == 0x19:
                nm = self.stock[pos + 8 : pos + 24].rstrip(b"\x00").decode("ascii", "replace")
                vm, vs, fo, fs = struct.unpack_from("<QQQQ", self.stock, pos + 24)
                self.segments.append(Segment(nm, vm, vs, fo, fs))
            pos += sz

    def masked_exec_index(self) -> dict[int, list[tuple[int, list[int], int]]]:
        key = hashlib.sha1(self.stock[:65536]).digest() + struct.pack("<Q", len(self.stock))
        cached = _MASKED_INDEX_CACHE.get(key)
        if cached is not None:
            return cached
        by_word: dict[int, list[tuple[int, list[int], int]]] = {}
        for s in self.exec_segments():
            blob = self.stock[s.fileoff : s.fileoff + s.filesize]
            n_w = len(blob) // 4
            words = struct.unpack_from(f"<{n_w}I", blob, 0)
            mwords = [mask_arm64(w) for w in words]
            vm = s.vmaddr
            for idx, mw in enumerate(mwords):
                if mw != 0:
                    by_word.setdefault(mw, []).append((vm, mwords, idx))
        _MASKED_INDEX_CACHE[key] = by_word
        return by_word

    def seg_by_name(self, name: str) -> Segment:
        for s in self.segments:
            if s.name == name:
                return s
        raise KeyError(f"[{self.label}] Segment {name} not found")

    def exec_segments(self) -> list[Segment]:
        return [s for s in self.segments if s.name in EXEC_SEG_NAMES]

    def va_to_fo(self, va: int) -> tuple[int, str]:
        for s in self.segments:
            if s.name != "__TEXT" and s.filesize and s.vmaddr <= va < s.vmaddr + s.filesize:
                return s.fileoff + (va - s.vmaddr), s.name
        for s in self.segments:
            if s.filesize and s.vmaddr <= va < s.vmaddr + s.filesize:
                return s.fileoff + (va - s.vmaddr), s.name
        raise ValueError(f"[{self.label}] VA {va:#x} unmapped")

    def fo_to_va(self, fo: int) -> tuple[int, str]:
        for s in self.segments:
            if s.name != "__TEXT" and s.filesize and s.fileoff <= fo < s.fileoff + s.filesize:
                return s.vmaddr + (fo - s.fileoff), s.name
        for s in self.segments:
            if s.filesize and s.fileoff <= fo < s.fileoff + s.filesize:
                return s.vmaddr + (fo - s.fileoff), s.name
        raise ValueError(f"[{self.label}] FO {fo:#x} unmapped")

    def seg_of_va(self, va: int) -> str | None:
        for s in self.segments:
            if s.name != "__PAGEZERO" and s.vmsize and s.vmaddr <= va < s.vmaddr + s.vmsize:
                return s.name
        return None

    def u32(self, va: int, stock: bool = False) -> int:
        fo, _ = self.va_to_fo(va)
        src = self.stock if stock else self.buf
        return struct.unpack_from("<I", src, fo)[0]

    def u64(self, va: int, stock: bool = False) -> int:
        fo, _ = self.va_to_fo(va)
        src = self.stock if stock else self.buf
        return struct.unpack_from("<Q", src, fo)[0]

    def dump_disasm_context(self, va: int, before: int = 6, after: int = 8) -> str:
        lines = []
        for k in range(-before, after + 1):
            cur_va = va + 4 * k
            try:
                w = self.u32(cur_va, stock=True)
                mark = ">>>" if k == 0 else "   "
                lines.append(f"  {mark} {cur_va:#018x}: {w:08x}  {disasm_word(w, cur_va)}")
            except Exception:
                lines.append(f"      {cur_va:#018x}: <unmapped>")
        return "\n".join(lines)

    def find_word(self, word: int) -> list[int]:
        needle = struct.pack("<I", word)
        out: list[int] = []
        for s in self.exec_segments():
            blob = self.stock[s.fileoff : s.fileoff + s.filesize]
            off = 0
            while True:
                i = blob.find(needle, off)
                if i < 0:
                    break
                off = i + 4
                if (i & 3) == 0:
                    out.append(s.vmaddr + i)
        return out

    def find_sig(self, words: list[int]) -> list[int]:
        needle = struct.pack(f"<{len(words)}I", *words)
        out: list[int] = []
        for s in self.exec_segments():
            blob = self.stock[s.fileoff : s.fileoff + s.filesize]
            off = 0
            while True:
                i = blob.find(needle, off)
                if i < 0:
                    break
                off = i + 4
                if (i & 3) == 0:
                    out.append(s.vmaddr + i)
        return out

    def find_cstring(self, text: bytes, exact_nul: bool = True) -> list[int]:
        needle = text + (b"\x00" if exact_nul and not text.endswith(b"\x00") else b"")
        out: list[int] = []
        off = 0
        while True:
            i = self.stock.find(needle, off)
            if i < 0:
                break
            off = i + 1
            if not exact_nul or i == 0 or self.stock[i - 1] == 0:
                try:
                    va, _ = self.fo_to_va(i)
                    out.append(va)
                except ValueError:
                    pass
        return out

    def xrefs_to_va(self, target_va: int) -> list[int]:
        """Quet ADR va cap ADRP + ADD tro toi target_va trong cac segment thuc thi."""
        want_page = target_va & ~0xFFF
        want_off = target_va & 0xFFF
        hits: list[int] = []
        for s in self.exec_segments():
            blob = self.stock[s.fileoff : s.fileoff + s.filesize]
            n_words = len(blob) // 4
            words = struct.unpack_from(f"<{n_words}I", blob, 0)
            base_vm = s.vmaddr
            for idx, w in enumerate(words):
                if (w & 0x9F000000) == 0x10000000:  # ADR
                    pc = base_vm + 4 * idx
                    imm = sign_extend((((w >> 5) & 0x7FFFF) << 2) | ((w >> 29) & 3), 21)
                    if pc + imm == target_va:
                        hits.append(pc)
                elif (w & 0x9F000000) == 0x90000000:  # ADRP
                    pc = base_vm + 4 * idx
                    imm = sign_extend((((w >> 5) & 0x7FFFF) << 2) | ((w >> 29) & 3), 21) << 12
                    if ((pc & ~0xFFF) + imm) == want_page:
                        rd = w & 0x1F
                        for look in range(1, 5):
                            if idx + look >= n_words:
                                break
                            w2 = words[idx + look]
                            if (w2 & 0xFFC00000) == 0x91000000:  # ADD Xd, Xn, #imm12
                                rn = (w2 >> 5) & 0x1F
                                imm12 = (w2 >> 10) & 0xFFF
                                if rn == rd and imm12 == want_off:
                                    hits.append(pc)
                                    break
        return hits

    def kext_exec_bounds_of_string(self, unique_str: bytes) -> tuple[int, int] | None:
        at = self.stock.find(unique_str)
        if at < 0 or self.stock.find(unique_str, at + 1) >= 0:
            return None
        va, _ = self.fo_to_va(at)
        hdr = self.stock.rfind(b"\xcf\xfa\xed\xfe", 0, at)
        if hdr < 0:
            return None
        segs, p = {}, hdr + 32
        for _ in range(struct.unpack_from("<I", self.stock, hdr + 16)[0]):
            cmd, size = struct.unpack_from("<II", self.stock, p)
            if cmd == 0x19:
                start, length = struct.unpack_from("<QQ", self.stock, p + 24)
                segs[self.stock[p + 8 : p + 24].rstrip(b"\x00")] = (start, start + length)
            p += size
        lo, hi = segs.get(b"__TEXT", (0, 0))
        return segs.get(b"__TEXT_EXEC") if lo <= va < hi else None


class CaveAllocator:
    """Cap phat vung zero-cave RX o cuoi __TEXT_EXEC va __PLK_TEXT_EXEC mot cach dong & khong chong lan."""

    def __init__(self, kc: RawKernel):
        self.kc = kc
        self.cursors: dict[str, int] = {}
        self.limits: dict[str, int] = {}
        for seg_name in EXEC_SEG_NAMES:
            s = kc.seg_by_name(seg_name)
            blob = kc.stock[s.fileoff : s.fileoff + s.filesize]
            # Tim word khac 0 cuoi cung trong segment thuc thi
            last_nz = len(blob) - 4
            while last_nz >= 0 and blob[last_nz : last_nz + 4] == b"\x00\x00\x00\x00":
                last_nz -= 4
            # Chua dem an toan 0x80 bytes sau lenh cuoi cung, can chinh 16-byte
            start_off = ((last_nz + 4 + 0x80) + 15) & ~15
            if start_off >= s.filesize:
                raise RuntimeError(f"Khong tim thay vung zero-cave cuoi {seg_name}")
            self.cursors[seg_name] = s.vmaddr + start_off
            self.limits[seg_name] = s.vmaddr + s.filesize

    def alloc(self, seg_name: str, n_words: int, label: str) -> int:
        cur = (self.cursors[seg_name] + 15) & ~15
        end = cur + 4 * n_words
        if end > self.limits[seg_name]:
            raise RuntimeError(
                f"Het cho trong zero-cave {seg_name} khi cap phat {label} ({4 * n_words} B)"
            )
        fo, _ = self.kc.va_to_fo(cur)
        if any(self.kc.stock[fo : fo + 4 * n_words]):
            raise RuntimeError(f"Vung cave {seg_name} @ {cur:#x} ({label}) khong phai 100% zero!")
        self.cursors[seg_name] = (end + 15) & ~15
        return cur


class PatchContext:
    def __init__(
        self,
        n56: RawKernel,
        n102: RawKernel,
        n69: RawKernel,
        kext_ranges: list[tuple[int, int, str]],
    ):
        self.n56 = n56
        self.n102 = n102
        self.n69 = n69
        self.caves = CaveAllocator(n56)
        self.kext_ranges = kext_ranges
        self.patches: list[PatchRecord] = []
        self.inline_data_ranges: list[dict] = []

    def owner_of_va(self, va: int) -> str:
        for lo, hi, bid in self.kext_ranges:
            if lo <= va < hi:
                return bid
        seg = self.n56.seg_of_va(va)
        if seg in ("__TEXT", "__TEXT_EXEC", "__DATA_CONST", "__DATA"):
            return "mach_kernel (Core XNU)"
        return f"kernelcache ({seg or 'unknown'})"

    def require_unique(self, candidates: list[int], label: str) -> int:
        if len(candidates) == 1:
            return candidates[0]
        if len(candidates) == 0:
            raise RuntimeError(f"[FATAL] Khong tim thay chu ky cho '{label}' (0 matches)!")
        diag = [f"[FATAL] Tim thay {len(candidates)} vi tri mo ho cho '{label}':"]
        for c in candidates[:6]:
            diag.append(f"  Candidate {c:#018x} ({self.owner_of_va(c)}):\n{self.n56.dump_disasm_context(c)}")
        raise RuntimeError("\n".join(diag))

    def verify_context_17(self, n56_va: int, label: str, min_match: int = 14) -> str:
        """
        Kiem tra ngu canh 17 lenh ARM64 xung quanh [-8..+8] (>= 12 lenh theo AGENTS.md §3.2)
        doi chieu truc tiep voi kernel A8 n102 (uu tien 1) hoac 14D27 n69 (uu tien 2).
        """
        seg = self.n56.seg_of_va(n56_va)
        if seg not in EXEC_SEG_NAMES:
            return f"structural ({seg})"

        target_vec = [mask_arm64(self.n56.u32(n56_va + 4 * k, stock=True)) for k in range(-8, 9)]
        center_masked = target_vec[8]

        for ref_kc, ref_tag in ((self.n102, "n102/A8"), (self.n69, "n69/14D27")):
            best_score = 0
            best_va = None
            candidates = ref_kc.masked_exec_index().get(center_masked, ())
            for seg_vm, mwords, idx in candidates:
                if idx < 8 or idx + 8 >= len(mwords):
                    continue
                score = sum(1 for k in range(-8, 9) if mwords[idx + k] == target_vec[k + 8])
                if score > best_score:
                    best_score = score
                    best_va = seg_vm + 4 * idx
                    if best_score == 17:
                        break
            if best_score >= min_match and best_va is not None:
                return f"{best_score}/17 insns vs {ref_tag} @ {best_va:#x}"

        raise RuntimeError(
            f"[FATAL] Kiem tra ngu canh >=12 lenh ARM64 THAT BAI cho '{label}' @ {n56_va:#x}:\n"
            f"{self.n56.dump_disasm_context(n56_va)}"
        )

    def find_by_ref_template(
        self,
        ref_kc: RawKernel,
        ref_va: int,
        label: str,
        win_before: int = 8,
        win_after: int = 8,
        owner_substr: str | None = None,
    ) -> int:
        """Tim vi tri duy nhat tren n56 khop 100% chuoi lenh masked [ref_va - 4*win_before .. ref_va + 4*win_after]."""
        tmpl = [
            mask_arm64(ref_kc.u32(ref_va + 4 * k, stock=True))
            for k in range(-win_before, win_after + 1)
        ]
        center_m = tmpl[win_before]
        hits: list[int] = []
        for seg_vm, mwords, idx in self.n56.masked_exec_index().get(center_m, ()):
            if idx < win_before or idx + win_after >= len(mwords):
                continue
            if mwords[idx - win_before : idx + win_after + 1] == tmpl:
                cand_va = seg_vm + 4 * idx
                if owner_substr and owner_substr not in self.owner_of_va(cand_va):
                    continue
                hits.append(cand_va)
        return self.require_unique(hits, label)

    def begin_patch(
        self,
        name: str,
        group: int,
        group_title: str,
        source: str,
        anchor_va: int,
        description: str,
        min_ctx: int = 14,
    ) -> PatchRecord:
        fo, _ = self.n56.va_to_fo(anchor_va)
        ctx_score = self.verify_context_17(anchor_va, name, min_match=min_ctx)
        rec = PatchRecord(
            name=name,
            group=group,
            group_title=group_title,
            source=source,
            kext=self.owner_of_va(anchor_va),
            anchor_va=anchor_va,
            anchor_fo=fo,
            context_score=ctx_score,
            description=description,
        )
        self.patches.append(rec)
        return rec

    def edit_u32(
        self,
        rec: PatchRecord,
        va: int,
        expected_old: int,
        new_word: int,
        note: str,
        is_cave: bool = False,
        is_inline_data: bool = False,
    ) -> None:
        fo, seg = self.n56.va_to_fo(va)
        cur = struct.unpack_from("<I", self.n56.buf, fo)[0]
        if cur != expected_old:
            raise RuntimeError(
                f"[{rec.name}] Word mismatch @ {va:#x} (FO {fo:#x}): "
                f"expected {expected_old:#010x}, got {cur:#010x}\n{self.n56.dump_disasm_context(va)}"
            )
        struct.pack_into("<I", self.n56.buf, fo, new_word)
        is_exec = seg in EXEC_SEG_NAMES and not is_inline_data
        old_asm = (
            "<cave zero>"
            if (is_cave and expected_old == 0)
            else (disasm_word(expected_old, va) if is_exec else f"data {expected_old:#010x}")
        )
        new_asm = (
            f"ascii/data {new_word:#010x}"
            if is_inline_data
            else (disasm_word(new_word, va) if is_exec else f"data {new_word:#010x}")
        )
        rec.edits.append(
            EditRecord(
                va=va,
                fileoff=fo,
                old_word=expected_old,
                new_word=new_word,
                old_asm=old_asm,
                new_asm=new_asm,
                is_cave=is_cave,
                is_inline_data=is_inline_data,
                note=note,
            )
        )

    def edit_u64(self, rec: PatchRecord, va: int, expected_old: int, new_val: int, note: str) -> None:
        self.edit_u32(rec, va, expected_old & 0xFFFFFFFF, new_val & 0xFFFFFFFF, f"{note} [lo32]")
        self.edit_u32(rec, va + 4, (expected_old >> 32) & 0xFFFFFFFF, (new_val >> 32) & 0xFFFFFFFF, f"{note} [hi32]")

    def write_cave(
        self,
        rec: PatchRecord,
        cave_va: int,
        words: list[int],
        note: str,
        is_inline_data: bool = False,
    ) -> None:
        if is_inline_data:
            self.inline_data_ranges.append(
                {
                    "va_start": f"{cave_va:#018x}",
                    "va_end": f"{cave_va + 4 * len(words):#018x}",
                    "label": f"{rec.name}:{note}",
                }
            )
        for i, w in enumerate(words):
            self.edit_u32(
                rec,
                cave_va + 4 * i,
                0x00000000,
                w,
                f"{note}[{i}]",
                is_cave=True,
                is_inline_data=is_inline_data,
            )


def load_kext_ranges() -> list[tuple[int, int, str]]:
    if not KEXT_MAP_JSON.is_file():
        return []
    data = json.loads(KEXT_MAP_JSON.read_text(encoding="utf-8"))
    raw_kexts = data.get("all_kexts_n56", {})
    items = raw_kexts.items() if isinstance(raw_kexts, dict) else [(k.get("bundle_id", ""), k) for k in raw_kexts]
    ranges: list[tuple[int, int, str]] = []
    for bid_key, k in items:
        if not isinstance(k, dict):
            continue
        bid = k.get("bundle_id") or bid_key
        segs = k.get("segments", {})
        for _sname, sinfo in segs.items():
            vm = sinfo.get("vmaddr_int")
            if vm is None and isinstance(sinfo.get("vmaddr"), str):
                vm = int(sinfo["vmaddr"], 16)
            vs = sinfo.get("vmsize", 0) or 0
            if isinstance(vm, int) and vm != 0 and vs > 0:
                ranges.append((vm, vm + vs, bid))
    return ranges


def find_smethods_table(kc: RawKernel, sig: list[tuple[int, int, int, int]]) -> list[int]:
    seg = kc.seg_by_name("__PLK_DATA_CONST")
    blob = kc.stock[seg.fileoff : seg.fileoff + seg.filesize]
    first = struct.pack("<IIII", *sig[0])
    out: list[int] = []
    off = 0
    while True:
        i = blob.find(first, off)
        if i < 0:
            break
        off = i + 4
        base = i - 8
        if base < 0 or (base & 7) != 0:
            continue
        ok = True
        for r, want in enumerate(sig):
            o = base + 24 * r
            if o + 24 > len(blob):
                ok = False
                break
            fn, *chk = struct.unpack_from("<QIIII", blob, o)
            if tuple(chk) != want or kc.seg_of_va(fn) != "__PLK_TEXT_EXEC":
                ok = False
                break
        if ok:
            out.append(seg.vmaddr + base)
    return out


# ==============================================================================
# NHOM 1 — CORE 32-BIT & 4K PAGE SIZE (BAO TOAN 4KB HARDWARE PAGE SIZE CUA A8)
# ==============================================================================
G1_TITLE = "Nhóm 1 — Core 32-bit & 4K Page Size"


def verify_a8_4k_hwpagesize(ctx: PatchContext) -> dict:
    """Xac minh handler radar_20804515 & -use_hwpagesize nguyen ven (page_shift=12 -> 4096 B)."""
    s_radar = ctx.require_unique(ctx.n56.find_cstring(b"radar_20804515"), "cstring radar_20804515")
    s_hwpg = ctx.require_unique(ctx.n56.find_cstring(b"-use_hwpagesize"), "cstring -use_hwpagesize")
    ref_radar = ctx.require_unique(ctx.n56.xrefs_to_va(s_radar), "xref radar_20804515")
    ref_hwpg = ctx.require_unique(ctx.n56.xrefs_to_va(s_hwpg), "xref -use_hwpagesize")
    # Kiem tra chuoi 4 lenh: mov w8,#0xc (0x321e07e8); mov w9,#0xe (0x321f0be9); csel w8,w9,w8,eq (0x1a880128); mov x9,x8 (0xaa0803e9)
    want_seq = (0x321E07E8, 0x321F0BE9, 0x1A880128, 0xAA0803E9)
    found_shift12 = any(
        tuple(ctx.n56.u32(ref_hwpg + d + 4 * k, stock=True) for k in range(4)) == want_seq
        for d in range(8, 0x30, 4)
    )
    if not found_shift12:
        raise RuntimeError("[FATAL] Khong tim thay lenh 'mov w8, #0xc' (4KB page_shift) sau -use_hwpagesize!")
    return {
        "radar_20804515_xref": f"{ref_radar:#018x}",
        "use_hwpagesize_xref": f"{ref_hwpg:#018x}",
        "hw_page_shift": 12,
        "hw_page_size_bytes": 4096,
        "excluded_a9_16k_workarounds": [
            "mmap_fourk",
            "mprotect_compat",
            "ustk_align",
            "load_machfile_resid",
            "machfile_cs_hdr",
            "madvise_inner",
            "arm64ul_commpage_mirror",
        ],
    }


def patch_g1_core_32bit_4k(ctx: PatchContext, include_wlan: bool) -> None:
    kc = ctx.n56

    # 1.1 root_mount_rw (mount_common rootfs read-write upgrade gate)
    s_mnt = ctx.require_unique(kc.find_cstring(b'"mount_common(): mount of', exact_nul=False), "mount_common str")
    mnt_xref = ctx.require_unique(kc.xrefs_to_va(s_mnt), "mount_common xref")
    rw_cands = [
        va
        for va in kc.find_word(0x3941C508)
        if (kc.u32(va - 4, True) & 0xFFFFFC1F) == 0xF9406C08
        and (kc.u32(va + 4, True) >> 24) == 0x36
        and ((kc.u32(va + 4, True) >> 19) & 0x1F) == 6
        and abs(va - mnt_xref) <= 0x4000
    ]
    rw_va = ctx.require_unique(rw_cands, "root_mount_rw")
    rec = ctx.begin_patch(
        "root_mount_rw", 1, G1_TITLE, "n0ir + Skeuse se.py #16", rw_va,
        "Cho phép launchctl iOS 6 remount / sang read-write trong mount_common()"
    )
    ctx.edit_u32(rec, rw_va, 0x3941C508, 0xAA1F03E8, "ldrb w8,[x8,#0x71] -> mov x8,xzr")

    # 1.1b lwvm_mapforio_rw (LightweightVolumeManager::_mapForIO allow rw on disk0s1s1)
    lwvm_va = ctx.find_by_ref_template(
        ctx.n69,
        0xFFFFFFF006740934,
        "lwvm_mapforio_rw",
        owner_substr="LightweightVolumeManager",
    )
    if kc.u32(lwvm_va + 0x40, True) != 0xF9404EE8:
        raise RuntimeError(f"[FATAL] LwVM::_mapForIO target +0x40 mismatch @ {lwvm_va + 0x40:#x}")
    rec = ctx.begin_patch(
        "lwvm_mapforio_rw", 1, G1_TITLE, "Skeuse p34 (LwVM::_mapForIO)", lwvm_va,
        "Bỏ khóa chống ghi phân vùng hệ thống LwVM (disk0s1s1) trong LwVM::_mapForIO khi mount / read-write"
    )
    ctx.edit_u32(rec, lwvm_va, 0x71000B7F, enc_b(lwvm_va, lwvm_va + 0x40), "cmp w27,#2 -> B +0x40 (allow rw I/O)")

    # 1.2 exec_fat_imgact (force CPU_TYPE_ARM = 0xc slice for 32-bit fat Mach-O)
    fat_va = ctx.require_unique(kc.find_sig([0xB9409102, 0x32081FE3]), "exec_fat_imgact")
    rec = ctx.begin_patch(
        "exec_fat_imgact", 1, G1_TITLE, "n0ir + Skeuse p28", fat_va,
        "Ép chọn slice 32-bit CPU_TYPE_ARM (12) cho binary fat Mach-O iOS 6 / Cydia"
    )
    ctx.edit_u32(rec, fat_va, 0xB9409102, 0x52800182, "affinity = CPU_TYPE_ARM (0xc)")
    ctx.edit_u32(rec, fat_va + 4, 0x32081FE3, 0x52800003, "req_mask = 0")

    # 1.2b grade_binary_prefer32 (DoubleSix grade32_patch: ha diem arm64 tu 8/9 xuong 1 de fat 32+64-bit luon chay 32-bit)
    grade_sig = ctx.require_unique(
        kc.find_sig([0x7100003F, 0x1A9F17E8, 0x531D7108, 0x7100043F, 0x52800129, 0x1A880120, RET]),
        "grade_binary_prefer32",
    )
    rec = ctx.begin_patch(
        "grade_binary_prefer32", 1, G1_TITLE, "DoubleSix grade32_patch", grade_sig + 8,
        "Hạ điểm ưu tiên arm64 trong grade_binary (8/9 -> 1) để fat Mach-O 32+64-bit (AppSync/tweaks) luôn chạy slice 32-bit"
    )
    ctx.edit_u32(rec, grade_sig + 8, 0x531D7108, NOP, "lsl w8,w8,#3 -> nop (ARM64_ALL grade 8 -> 1)")
    ctx.edit_u32(rec, grade_sig + 16, 0x52800129, 0x52800029, "mov w9,#9 -> mov w9,#1 (ARM64_V8 grade 9 -> 1)")

    # 1.2c taskname_for_pid_euid (DoubleSix taskname_patch: bo check euid khac nhau trong task_name_for_pid, giu check ruid)
    tn_hits = [
        va
        for va in kc.find_sig([0xB9401808, 0x6B0802FF])
        if (kc.u32(va + 8, True) & 0xFF00001F) == 0x54000001
        and kc.u32(va + 0x30, True) == 0x6B0802DF
    ]
    tn_anchor = ctx.require_unique(tn_hits, "taskname_for_pid_euid")
    tn_bne_va = tn_anchor + 8
    tn_bne_old = kc.u32(tn_bne_va, True)
    rec = ctx.begin_patch(
        "taskname_for_pid_euid", 1, G1_TITLE, "DoubleSix taskname_patch", tn_bne_va,
        "Cho phép backboardd (uid mobile) lấy task_name port của ứng dụng setuid-root (iFile/Cydia apps) mà vẫn giữ kiểm tra real UID"
    )
    ctx.edit_u32(rec, tn_bne_va, tn_bne_old, NOP, "task_name_for_pid euid b.ne deny -> nop (ruid check kept)")

    # 1.3 posix_spawn_compat (10 edits for 32-bit _posix_spawn_args_desc & _posix_spawnattr_t)
    ps_strs = (0xF900A7E8, 0xF900ABE8, 0xF900AFE8, 0xF900B3E8, 0xF900B7E8, 0xF900BBE8)
    ps_cands = [
        va
        for va in kc.find_word(ps_strs[0])
        if all(kc.u32(va + 8 * i, True) == ps_strs[i] for i in range(len(ps_strs)))
    ]
    ps_anchor = ctx.require_unique(ps_cands, "posix_spawn_compat")
    rec = ctx.begin_patch(
        "posix_spawn_compat", 1, G1_TITLE, "n0ir + Skeuse se.py #6", ps_anchor,
        "Chấp nhận descriptor posix_spawn 32-bit của iOS 6 và xóa sạch các trường đuôi 64-bit"
    )
    for d, old, new, note in (
        (-0x40, 0x321C07E2, 0x321D07E2, "args_desc 32-bit size"),
        (0x00, 0xF900A7E8, 0xF900A7FF, "zero mac_policy_sz"),
        (0x08, 0xF900ABE8, 0xF900ABFF, "zero mac_policy_ptr"),
        (0x10, 0xF900AFE8, 0xF900AFFF, "zero coalition_sz"),
        (0x18, 0xF900B3E8, 0xF900B3FF, "zero coalition_ptr"),
        (0x20, 0xF900B7E8, 0xF900B7FF, "zero persona_sz"),
        (0x28, 0xF900BBE8, 0xF900BBFF, "zero persona_ptr"),
        (0x44, 0x321B07E2, 0x52800782, "spawnattr size -> 0x3c"),
        (0xD0, 0x91018260, 0x9100F260, "bzero base offset -> 0x3c"),
        (0xD4, 0x321B03E1, 0x52800881, "bzero size -> 0x44"),
    ):
        ctx.edit_u32(rec, ps_anchor + d, old, new, note)

    # 1.4 sysent table discovery -> sysent[365] (enosys) & sysent[366] (TRUE bsdthread_register!)
    enosys_va = ctx.require_unique(
        kc.find_sig([0x528009C0, RET, 0x528005A0, RET, 0x52800000, RET]),
        "enosys/eopnotsupp/nullsys stub table",
    )
    nosys_va = enosys_va + 0x20
    dc_seg = kc.seg_by_name("__DATA_CONST")
    dc_blob = kc.stock[dc_seg.fileoff : dc_seg.fileoff + dc_seg.filesize]
    row0_bytes = struct.pack("<QQQ", nosys_va, 0, 1)
    sysent0_hits: list[int] = []
    off = 0
    while True:
        j = dc_blob.find(row0_bytes, off)
        if j < 0:
            break
        off = j + 8
        # Xac minh sysent[365] == (nosys_va, 0, 1) va sysent[366] co narg=7, arg_bytes=0x1c
        if j + 367 * 24 <= len(dc_blob):
            r365 = struct.unpack_from("<QQQ", dc_blob, j + 365 * 24)
            r366 = struct.unpack_from("<QQQ", dc_blob, j + 366 * 24)
            if r365 == (nosys_va, 0, 1) and r366[2] == 0x001C000700000001:
                sysent0_hits.append(dc_seg.vmaddr + j)
    sysent0_va = ctx.require_unique(sysent0_hits, "XNU sysent[0] table")

    # 1.4a bsdthread_register_legacy (TRUE sysent[366] handler + 0x38: ldr w7,[x9,#0x30] -> mov w7,#0)
    bsd_reg_fn = kc.u64(sysent0_va + 366 * 24, stock=True)
    bsd_tsd_va = bsd_reg_fn + 0x38
    rec = ctx.begin_patch(
        "bsdthread_register_legacy", 1, G1_TITLE, "Skeuse p28 #2 (verified via sysent[366])", bsd_tsd_va,
        "Hỗ trợ syscall 366 bsdthread_register 6 tham số của iOS 6 (ép tsd_offset w7 = 0, bảo toàn sysent[312])"
    )
    ctx.edit_u32(rec, bsd_tsd_va, 0xB9403127, 0x52800007, "ldr w7,[x9,#0x30] -> mov w7,#0")

    # 1.4b sysent365_enosys (ReportCrash stack_snapshot nosys -> enosys)
    sys365_va = sysent0_va + 365 * 24
    rec = ctx.begin_patch(
        "sysent365_enosys", 1, G1_TITLE, "Skeuse p28 stacksnap", sys365_va,
        "Đổi sysent[365] (stack_snapshot) từ nosys sang enosys để ReportCrash không bị giết bởi SIGSYS"
    )
    ctx.edit_u64(rec, sys365_va, nosys_va, enosys_va, "sysent[365].sy_call nosys -> enosys")

    # 1.5 pthread_t_offset (pthread.kext _bsdthread_create PTHREAD_T_OFFSET 0x3000 -> 0)
    pth_cands = [va for va in kc.find_sig([0x11400C08]) if kc.u32(va + 0x164, True) == 0x91400F1A]
    pth_va = ctx.require_unique(pth_cands, "pthread_t_offset")
    rec = ctx.begin_patch(
        "pthread_t_offset", 1, G1_TITLE, "n0ir + Skeuse se.py #19", pth_va,
        "Đưa PTHREAD_T_OFFSET về 0 trong pthread.kext (_bsdthread_create) theo chuẩn libc iOS 6"
    )
    ctx.edit_u32(rec, pth_va, 0x11400C08, 0x11000008, "add w8,w0,#0x3000 -> add w8,w0,#0")
    ctx.edit_u32(rec, pth_va + 0x164, 0x91400F1A, 0x9100031A, "add x26,x24,#0x3000 -> add x26,x24,#0")

    # 1.6 shared_region_base_arm (0x30000000 / 0x10000000)
    sr_base_va = ctx.require_unique(kc.find_sig([0x52A3401B, 0x52A4C01A]), "shared_region_base_arm")
    rec = ctx.begin_patch(
        "shared_region_base_arm", 1, G1_TITLE, "n0ir + Skeuse se.py #3", sr_base_va,
        "Đặt SHARED_REGION_BASE_ARM = 0x30000000, SIZE = 0x10000000 cho dyld_shared_cache armv7/v7s"
    )
    ctx.edit_u32(rec, sr_base_va, 0x52A3401B, 0x52A6001B, "BASE_ARM -> 0x30000000")
    ctx.edit_u32(rec, sr_base_va + 4, 0x52A4C01A, 0x52A2001A, "SIZE_ARM -> 0x10000000")

    # 1.7 shared_region_map_bypass (skip uid + CS-blob check)
    sr_uid = ctx.require_unique(kc.find_sig([0xB9420FE8, 0x34000228, 0xB944B388]), "sr_map_uid") + 4
    sr_cs = ctx.require_unique(kc.find_sig([0xB40008C8, 0xD2800014, 0x910323E8]), "sr_map_cs") + 4
    rec = ctx.begin_patch(
        "shared_region_map_bypass", 1, G1_TITLE, "n0ir + Skeuse se.py #2", sr_uid,
        "Bỏ kiểm tra UID sở hữu và CS-blob trong shared_region_map_and_slide_np"
    )
    ctx.edit_u32(rec, sr_uid, 0x34000228, cb_to_b(0x34000228), "cbz w8 -> B (skip uid check)")
    ctx.edit_u32(rec, sr_cs, 0xD2800014, 0x14000030, "mov x20,#0 -> B +0xc0 (skip CS-blob check)")

    # 1.8 chroot_shared_region (allow chroot & any volume for arm64 helpers)
    chr_hits = [
        va
        for va in kc.find_sig([0xF9408668, 0xF9400D08])
        if (kc.u32(va + 8, True) & 0xFF00001F) == 0xB5000008
        and kc.u32(va + 0x20, True) == 0xEB08013F
        and (kc.u32(va + 0x24, True) & 0xFF00001F) == 0x54000000
    ]
    chr_entries = [
        va + 8
        for va in kc.find_sig([0xF9408668, 0xF9400D08])
        if (kc.u32(va + 8, True) & 0xFF00001F) == 0xB4000008
        and kc.u32(va + 0xC, True) == 0x528002D7
    ]
    chr_h = ctx.require_unique(chr_hits, "chroot_shared_region_vol")
    chr_e = ctx.require_unique(chr_entries, "chroot_shared_region_entry")
    w_e = kc.u32(chr_e, True)
    e_tgt = chr_e + sign_extend((w_e >> 5) & 0x7FFFF, 19) * 4
    w_r = kc.u32(chr_h + 8, True)
    w_v = kc.u32(chr_h + 0x24, True)
    v_tgt = (chr_h + 0x24) + sign_extend((w_v >> 5) & 0x7FFFF, 19) * 4
    rec = ctx.begin_patch(
        "chroot_shared_region", 1, G1_TITLE, "n0ir + Skeuse arm64ul #2", chr_e,
        "Cho phép nạp dyld_shared_cache_arm64 từ phân vùng Data / chroot cho skeuse_mtlcd & skeuse_tlsd"
    )
    ctx.edit_u32(rec, chr_e, w_e, enc_b(chr_e, e_tgt), "cbz fd_rdir -> B")
    ctx.edit_u32(rec, chr_h + 8, w_r, NOP, "cbnz fd_rdir -> NOP")
    ctx.edit_u32(rec, chr_h + 0x24, w_v, enc_b(chr_h + 0x24, v_tgt), "b.eq rootvnode -> B (any volume)")

    # 1.9 commpage_4k_0xffff1000 (map 4KB commpage directly at 0xFFFF1000, NO +0x1000 offset hook!)
    cp_cands = [
        va
        for va in kc.find_word(0x1297FFE1)
        if kc.u32(va + 0x14, True) == 0x1297FFE1 and kc.u32(va + 0x28, True) == 0x8B090108
    ]
    cp_va = ctx.require_unique(cp_cands, "commpage_4k_0xffff1000")
    rec = ctx.begin_patch(
        "commpage_4k_0xffff1000", 1, G1_TITLE, "n0ir + ios6-iphone5s make_n51.py", cp_va,
        "Ánh xạ trang commpage 4 KB trực tiếp tại 0xFFFF1000 (không dịch commPagePtr +0x1000 của A9 16K)"
    )
    ctx.edit_u32(rec, cp_va, 0x1297FFE1, 0x129DFFE1, "pmap_enter commpage -> 0xFFFF1000")
    ctx.edit_u32(rec, cp_va + 0x14, 0x1297FFE1, 0x129DFFE1, "pmap_find_phys commpage -> 0xFFFF1000")

    # 1.10 gettimeofday_compat
    gt_cands = [va for va in kc.find_sig([0xF9400A68]) if kc.u32(va + 0x218, True) == 0xF9400A61]
    gt_va = ctx.require_unique(gt_cands, "gettimeofday_compat")
    rec = ctx.begin_patch(
        "gettimeofday_compat", 1, G1_TITLE, "n0ir + Skeuse p28 #1", gt_va,
        "Bỏ qua tham số thứ 3 (mach_absolute_time out-ptr) của SYS_gettimeofday cho stub 2 tham số iOS 6"
    )
    ctx.edit_u32(rec, gt_va, 0xF9400A68, 0xD2800008, "ldr x8,[x19,#0x10] -> mov x8,#0")
    ctx.edit_u32(rec, gt_va + 0x218, 0xF9400A61, 0xD2800001, "ldr x1,[x19,#0x10] -> mov x1,#0")

    # 1.11 iokit_mig_props_xml (MIG 2811 -> 2878 + XML output)
    mig_subs: list[tuple[int, int]] = []
    off = 0
    while True:
        i = dc_blob.find(struct.pack("<I", 2800), off)
        if i < 0:
            break
        off = i + 4
        if (i & 3) != 0 or i + 0x20 + 40 * 90 > len(dc_blob):
            continue
        end_id = struct.unpack_from("<I", dc_blob, i + 4)[0]
        if not (2878 < end_id < 2950):
            continue
        ents_va = dc_seg.vmaddr + i + 0x20
        h11 = kc.u64(ents_va + 40 * 11, True)
        h78 = kc.u64(ents_va + 40 * 78, True)
        if kc.seg_of_va(h11) == "__TEXT_EXEC" and kc.seg_of_va(h78) == "__TEXT_EXEC":
            mig_subs.append((h11, h78))
    if len(mig_subs) != 1:
        raise RuntimeError(f"[FATAL] Expected 1 IOKit MIG 2800 table, found {len(mig_subs)}")
    h2811, h2878 = mig_subs[0]
    xml_va = ctx.require_unique(
        kc.find_sig([0x320003E8, 0x3900C2E8, 0x3900C6E8, 0xF9400AE1]),
        "mig2878_osserialize_xml",
    )
    if kc.u32(xml_va + 0x28, True) != 0xF94002C8:
        raise RuntimeError(f"[FATAL] Unexpected MIG 2878 XML branch target @ {xml_va + 0x28:#x}")
    rec = ctx.begin_patch(
        "iokit_mig_props_xml", 1, G1_TITLE, "n0ir + Skeuse se.py #10", h2811,
        "Chuyển tiếp MIG 2811 (IORegistryEntryCreateCFProperties) sang MIG 2878 và xuất định dạng XML"
    )
    ctx.edit_u32(rec, h2811, 0xA9BE4FF4, enc_b(h2811, h2878), "2811 -> B 2878")
    ctx.edit_u32(rec, xml_va, 0x320003E8, enc_b(xml_va, xml_va + 0x28), "skip binary=1 -> XML")

    # 1.12 apple0_exec_path ("executable_path=" -> "")
    ep_va = ctx.require_unique(kc.find_cstring(b"executable_path="), "apple0_exec_path")
    ep_word_va = ep_va & ~3
    ep_old = kc.u32(ep_word_va, True)
    ep_shift = 8 * (ep_va - ep_word_va)
    ep_new = ep_old & ~(0xFF << ep_shift)
    rec = ctx.begin_patch(
        "apple0_exec_path", 1, G1_TITLE, "n0ir + Skeuse se.py #14", ep_word_va,
        'Xóa tiền tố "executable_path=" trong apple[0] để [NSBundle mainBundle] iOS 6 hoạt động'
    )
    ctx.edit_u32(rec, ep_word_va, ep_old, ep_new, 'NUL first byte of "executable_path="')

    # 1.13 hid_user_access (entitlement skip via string xref + QueueSize clamp NOP)
    s_hid = ctx.require_unique(
        kc.find_cstring(b"com.apple.hid.system.user-access-service"),
        "cstring com.apple.hid.system.user-access-service",
    )
    hid_ent_va = ctx.require_unique(kc.xrefs_to_va(s_hid), "hid_user_access entitlement xref")
    hid_qs_va = ctx.require_unique(kc.find_sig([0x1A808294, 0xB40000B5, 0xF94002A8]), "hid_user_access QueueSize")
    rec = ctx.begin_patch(
        "hid_user_access", 1, G1_TITLE, "n0ir + Skeuse p28 #3", hid_ent_va,
        "Bỏ kiểm tra entitlement user-access-service cho backboardd iOS 6 và luôn cấp 16KB IOHIDEventQueue"
    )
    ctx.edit_u32(rec, hid_ent_va, kc.u32(hid_ent_va, True), enc_b(hid_ent_va, hid_ent_va + 0xBC), "skip HID entitlement (+0xbc)")
    ctx.edit_u32(rec, hid_qs_va, 0x1A808294, NOP, "NOP QueueSize clamp -> always 0x4000")

    # 1.14 hid_event_format (iOS 6 16B header / 32B event wire serializer + lock sound fix)
    hid_gl_va = ctx.require_unique(kc.find_sig([0x91007114, 0xB4000280]), "IOHIDEvent::getLength")
    rb_sig = [
        0xF9401808, 0xF9000028, 0xF9402408, 0xB9001028, 0xD360FD08, 0xB9001828,
        0xF9401C08, 0xF9000428, 0xB900143F, 0xD1007042, 0x91007021,
    ]
    hid_rb_va = ctx.require_unique(kc.find_sig(rb_sig), "IOHIDEvent::readBytes")
    hid_owner = kc.kext_exec_bounds_of_string(b"IOHIDEventServiceUserClient\x00")
    if hid_owner is None or not (hid_owner[0] <= hid_gl_va < hid_owner[1] and hid_owner[0] <= hid_rb_va < hid_owner[1]):
        raise RuntimeError("[FATAL] hid_event_format matches fell outside IOHIDFamily!")
    hid_ser_words = [
        0xA9BC7BFD, 0x910003FD, 0xA90153F3, 0xA9025BF5, 0xA90363F7, 0xAA0003F3,
        0xAA0103F4, 0xAA0203F5, 0xF9400A76, 0xB94002D7, 0x910042F8, 0xEB15031F,
        0x54000528, 0xB9000298, 0xB94006C8, 0xB9000688, 0xF9401A68, 0xF9000688,
        0x94000029, 0xF9000A88, 0xF9401E68, 0xF9000E88, 0xD2800209, 0xEB17013F,
        0x540000C2, 0x38696ACA, 0x9100412B, 0x382B6A8A, 0x91000529, 0x17FFFFFA,
        0xF9400E60, 0xB4000280, 0xF9400008, 0xF9404508, 0xD63F0100, 0x2A0003F6,
        0x52800017, 0x6B1602FF, 0x540001A2, 0xF9400E60, 0xF9400008, 0xF9408908,
        0x2A1703E1, 0xD63F0100, 0xB40000A0, 0x8B180281, 0xCB1802A2, 0x97FFFFD1,
        0x8B000318, 0x110006F7, 0x17FFFFF3, 0xAA1803E0, 0x14000002, 0xD2800000,
        0xA94363F7, 0xA9425BF5, 0xA94153F3, 0xA8C47BFD, 0xD65F03C0,
        0xF94006C8, 0xB94006C9, 0x71000D3F, 0x54000041, 0x927FF908, 0xD65F03C0,
    ]
    hid_cave = ctx.caves.alloc("__PLK_TEXT_EXEC", len(hid_ser_words), "hid_ser6_cave")
    rec = ctx.begin_patch(
        "hid_event_format", 1, G1_TITLE, "n0ir + Skeuse p28 #4", hid_rb_va,
        "Serialize sự kiện IOHIDEvent sang wire-format 16B/32B của iOS 6 (nút nguồn, Home, âm lượng, tiếng khóa máy)"
    )
    ctx.write_cave(rec, hid_cave, hid_ser_words, "hid_ser6_cave")
    ctx.edit_u32(rec, hid_gl_va, 0x91007114, 0x91008114, "getLength top +0x20")
    ctx.edit_u32(rec, hid_gl_va + 0x44, 0xD1007114, 0xD1004114, "getLength child -0x10")
    rb_old = rb_sig + [enc_b(hid_rb_va + 0x2C, hid_gl_va - 0x24 + 0xA0)]
    rb_new = [
        0xF9401808, 0xF9000028, 0xF9402408, 0xF9000428,
        0xD1004042, 0x91004021, enc_b(hid_rb_va + 0x18, hid_cave),
    ] + [NOP] * 5
    for idx, (ow, nw) in enumerate(zip(rb_old, rb_new)):
        if ow != nw:
            ctx.edit_u32(rec, hid_rb_va + 4 * idx, ow, nw, f"readBytes[{idx}]")

    # 1.15 file_protection_accept (HFS cp_vnode_setclass ENOTSUP -> 0 on unencrypted HFS+)
    fp_cands = [
        va
        for va in kc.find_word(0x528005B7)
        if (kc.u32(va - 4, True) & 0xFFF8001F) == 0x37380000
        and (kc.u32(va - 8, True) >> 26) == 0x25
    ]
    fp_va = ctx.require_unique(fp_cands, "file_protection_accept")
    rec = ctx.begin_patch(
        "file_protection_accept", 1, G1_TITLE, "n0ir", fp_va,
        "Chấp nhận F_SETPROTECTIONCLASS (trả về 0 thay vì ENOTSUP) trên phân vùng HFS+ không mã hóa SEP"
    )
    ctx.edit_u32(rec, fp_va, 0x528005B7, 0x52800017, "mov w23,#ENOTSUP -> mov w23,#0")

    # 1.16 memorystatus_control_ios6 (p28 #8: cmd=2 12B->16B cave + cmd=1 stride 0x18->0x14)
    ms_cmd2_va = ctx.find_by_ref_template(ctx.n69, 0xFFFFFFF0073B03B0, "memorystatus_control_cmd2")
    copyin_va = ctx.find_by_ref_template(ctx.n69, 0xFFFFFFF007182AF0, "_copyin")
    ms_cave = ctx.caves.alloc("__TEXT_EXEC", 56, "memstat_cmd2_cave")
    ms_words = asm_cave(
        ms_cave,
        """
            cmp  x20, #16
            b.ne L_chk12
            .inst NATIVE16
        L_chk12:
            cmp  x20, #12
            b.eq L_do12
            .inst EXIT
        L_do12:
            add  x1, sp, #32
            mov  w2, #12
            .inst COPYIN
            mov  x21, x0
            cbz  w21, L_unpack
            .inst EXIT
        L_unpack:
            ldr  w8, [sp, #32]
            ldr  w9, [sp, #36]
            ldr  w10, [sp, #40]
            str  wzr, [sp, #36]
            str  w9, [sp, #40]
            str  w10, [sp, #44]
            mov  w9, #0
            cmp  w8, #100
            mov  w10, #2
            csel w9, w10, w9, le
            cmp  w8, #50
            mov  w10, #3
            csel w9, w10, w9, le
            cmp  w8, #10
            mov  w10, #4
            csel w9, w10, w9, le
            cmp  w8, #1
            mov  w10, #9
            csel w9, w10, w9, le
            cmp  w8, #0
            mov  w10, #10
            csel w9, w10, w9, le
            cmn  w8, #25
            mov  w10, #12
            csel w9, w10, w9, le
            cmn  w8, #100
            mov  w10, #16
            csel w9, w10, w9, le
            cmn  w8, #200
            mov  w10, #19
            csel w9, w10, w9, le
            str  w9, [sp, #32]
            .inst CONT
        """,
        {
            "NATIVE16": lambda pc: enc_b(pc, ms_cmd2_va + 0x8),
            "EXIT": lambda pc: enc_b(pc, ms_cmd2_va + 0xA2C),
            "COPYIN": lambda pc: enc_bl(pc, copyin_va),
            "CONT": lambda pc: enc_b(pc, ms_cmd2_va + 0x1C),
        },
    )
    rec = ctx.begin_patch(
        "memorystatus_control_ios6", 1, G1_TITLE, "Skeuse p28 #8", ms_cmd2_va,
        "Tương thích syscall 440 memorystatus_control (jetsam 12B->16B cmd=2 & stride 0x14 cmd=1)"
    )
    ctx.write_cave(rec, ms_cave, ms_words, "memstat_cmd2_cave")
    ctx.edit_u32(rec, ms_cmd2_va, 0xF100429F, enc_b(ms_cmd2_va, ms_cave), "cmd=2 hook -> cave")
    ctx.edit_u32(rec, ms_cmd2_va - 0x30, 0x321D07E9, 0x52800289, "cmd=1 stride 0x18 -> 0x14")
    ctx.edit_u32(rec, ms_cmd2_va + 0x5DC, 0xB900154E, 0xB900114E, "cmd=1 state off +0x14 -> +0x10")
    ctx.edit_u32(rec, ms_cmd2_va + 0x5E0, 0x9100614A, 0x9100514A, "cmd=1 ptr step +0x18 -> +0x14")
    ctx.edit_u32(rec, ms_cmd2_va + 0x5E4, 0x91006318, 0x91005318, "cmd=1 byte step +0x18 -> +0x14")

    # 1.17 gasgauge_entitlement (AppleHDQGasGaugeControlUserClient entitlement skip -> real 6 Plus battery %)
    gg_va = ctx.find_by_ref_template(
        ctx.n69, 0xFFFFFFF006C6CA58, "gasgauge_entitlement", owner_substr="AppleHDQGasGaugeControl"
    )
    rec = ctx.begin_patch(
        "gasgauge_entitlement", 1, G1_TITLE, "Skeuse p28 #6", gg_va,
        "Bỏ kiểm tra entitlement trên AppleHDQGasGaugeControlUserClient để đọc đúng % pin thực của iPhone 6 Plus"
    )
    ctx.edit_u32(rec, gg_va, 0x910067F4, enc_b(gg_va, gg_va + 0x40), "skip GasGauge entitlement (+0x40)")

    # 1.18 apple80211_ios6 (in full profile: 32-bit wifid ioctls + struct translators + entitlement bypass)
    if include_wlan:
        sys.path.insert(0, str(ROOT_DIR / "repos" / "n0ir"))
        from n0ir.kernel import _apple80211 as wlan  # noqa: E402

        (off0, word0), *rest = wlan.ANCHOR
        wlan_cands = [
            va - off0
            for va in kc.find_word(word0)
            if all(kc.u32(va - off0 + o, True) == w for o, w in rest)
        ]
        wlan_h = ctx.require_unique(wlan_cands, "apple80211_ios6 SCAN_RESULT")
        wlan_cave = ctx.caves.alloc("__PLK_TEXT_EXEC", len(wlan.CAVE_WORDS), "apple80211_cave")
        wlan_words = [
            w if isinstance(w, int) else enc_b(wlan_cave + 4 * i, wlan_h + w[1])
            for i, w in enumerate(wlan.CAVE_WORDS)
        ]
        rec = ctx.begin_patch(
            "apple80211_ios6", 1, G1_TITLE, "n0ir + Skeuse p28 #8-#10", wlan_h + 0x64,
            "Chuyển đổi toàn bộ ioctl & struct 32-bit của wifid iOS 6 sang IO80211Family iOS 10 + bỏ entitlement"
        )
        ctx.write_cave(rec, wlan_cave, wlan_words, "apple80211_cave")
        for o, old, new, note in wlan.EDITS:
            nw = new if isinstance(new, int) else enc_b(wlan_h + o, wlan_cave + 4 * new[1])
            ctx.edit_u32(rec, wlan_h + o, old, nw, note)


# ==============================================================================
# NHOM 2 — NO-SEP STUB (APPLEKEYSTORE & IOAESACCELERATOR)
# ==============================================================================
G2_TITLE = "Nhóm 2 — No-SEP Stub (AppleKeyStore & IOAESAccelerator)"


def patch_g2_nosep(ctx: PatchContext) -> None:
    kc = ctx.n56

    # 2.1 applekeystore_sepless (P27_CAVE sel 0/1/7/17/22/23 + aks_wrap sel 10/11 KeyWrap/KeyUnwrap)
    aks_sig = [
        0xA9BE4FF4, 0xA9017BFD, 0x910043FD, 0xD10083FF,
        0xAA0203E8, 0xAA0103F3, 0xF9408C00, 0xF9400009,
        0xF9407129, 0x2A1303E2, 0xD2800004, 0xD2800005,
    ]
    aks_entry = ctx.require_unique(kc.find_sig(aks_sig), "AppleKeyStoreUserClient::externalMethod")
    aks_owner = kc.kext_exec_bounds_of_string(b"AppleKeyStoreUserClient\x00")
    if aks_owner is None or not (aks_owner[0] <= aks_entry < aks_owner[1]):
        raise RuntimeError(f"[FATAL] AKS externalMethod match {aks_entry:#x} is NOT inside AppleSEPKeyStore!")

    p27_words = [
        0x34000421, 0x7100043F, 0x540003E0, 0x7100583F, 0x540003A0, 0x71001C3F,
        0x54000100, 0x7100443F, 0x54000100, 0x71005C3F, 0x540001A0, 0x52805840,
        0x72BC0000, 0xD65F03C0, 0xD2800089, 0x14000002, 0xD2800069, 0xB9405048,
        0x340001E8, 0xF9402448, 0xB40001A8, 0xF9000109, 0x1400000B, 0xB9406048,
        0x7100411F, 0x54FFFE43, 0xF9402C48, 0xB4FFFE08, 0xD28A68A9, 0xF2AC20C9,
        0xA9002509, 0x52800209, 0xB9006049, 0x52800000, 0xD65F03C0,
    ]
    p27_cave = ctx.caves.alloc("__PLK_TEXT_EXEC", len(p27_words), "aks_p27_cave")
    wrap_cave = ctx.caves.alloc("__PLK_TEXT_EXEC", 64, "aks_wrap_cave")
    wrap_words = asm_cave(
        wrap_cave,
        """
            cmp  w1, #10
            b.eq L_wrap
            cmp  w1, #11
            b.eq L_unwrap
            .inst TO_P27
        L_wrap:
            ldr  w8, [x2, #0x38]
            ldr  x9, [x2, #0x30]
            ldr  w10, [x2, #0x60]
            ldr  x11, [x2, #0x58]
            cbz  x9, L_bad
            cbz  x11, L_bad
            add  w12, w8, #8
            cmp  w10, w12
            b.lo L_bad
            mov  w13, #0
        L_wloop:
            cmp  w13, w8
            b.hs L_wdone
            ldrb w14, [x9, x13]
            mvn  w14, w14
            strb w14, [x11, x13]
            add  w13, w13, #1
            b    L_wloop
        L_wdone:
            movz x14, #0x6b53
            movk x14, #0x7565, lsl #16
            movk x14, #0x5257, lsl #32
            movk x14, #0x5041, lsl #48
            str  x14, [x11, x13]
            str  w12, [x2, #0x60]
            mov  w0, #0
            ret
        L_unwrap:
            ldr  w8, [x2, #0x38]
            ldr  x9, [x2, #0x30]
            ldr  w10, [x2, #0x60]
            ldr  x11, [x2, #0x58]
            cbz  x9, L_bad
            cbz  x11, L_bad
            cmp  w8, #8
            b.lo L_bad
            sub  w12, w8, #8
            cmp  w10, w12
            b.lo L_bad
            mov  w13, #0
        L_uloop:
            cmp  w13, w12
            b.hs L_udone
            ldrb w14, [x9, x13]
            mvn  w14, w14
            strb w14, [x11, x13]
            add  w13, w13, #1
            b    L_uloop
        L_udone:
            str  w12, [x2, #0x60]
            mov  w0, #0
            ret
        L_bad:
            movz w0, #0x2c2
            movk w0, #0xe000, lsl #16
            ret
        """,
        {"TO_P27": lambda pc: enc_b(pc, p27_cave)},
    )
    rec = ctx.begin_patch(
        "applekeystore_sepless", 2, G2_TITLE, "n0ir + ios6-iphone5s make_nosep.py + Skeuse p27/aks_wrap", aks_entry,
        "Giả lập hoàn toàn AppleKeyStore không cần SEP (sel 0/1/7/10/11/17/22/23: trạng thái mở khóa, UUID, KeyWrap/Unwrap)"
    )
    ctx.write_cave(rec, p27_cave, p27_words, "aks_p27_cave")
    ctx.write_cave(rec, wrap_cave, wrap_words, "aks_wrap_cave")
    ctx.edit_u32(rec, aks_entry, aks_sig[0], enc_b(aks_entry, wrap_cave), "externalMethod -> aks_wrap -> p27_cave")

    # 2.2 ioaes_32bit (p28 #5: IOAESAcceleratorUserClient sel=1 32-bit 0x4c/0x6c request widener + 0x835 no-SEP remap)
    aes_sel1 = ctx.find_by_ref_template(ctx.n69, 0xFFFFFFF00672FA70, "IOAESAcceleratorUserClient_sel1")
    aes_cont = aes_sel1 + 0xC
    aes_keychk = aes_sel1 + 0x4C
    aes_outsz = aes_sel1 + 0xDC
    aes_fail = aes_sel1 + 0xE4
    aes_cave = ctx.caves.alloc("__PLK_TEXT_EXEC", 64, "ioaes_32bit_cave")
    aes_words = asm_cave(
        aes_cave,
        """
            ldr  w8, [x19, #0x38]
            cmp  w8, #0x4c
            b.eq L_conv
            cmp  w8, #0x6c
            b.ne L_chk64
            ldr  x10, [x19, #0x30]
            ldr  w11, [x10, #0x48]
            cmp  w11, #0x20
            b.eq L_conv
        L_chk64:
            cmp  w8, #0x58
            b.lo L_tofail
            .inst CONT
        L_tofail:
            .inst FAIL
        L_conv:
            ldr  w9, [x19, #0x60]
            cmp  w9, w8
            b.lo L_tofail
            ldr  x10, [x19, #0x30]
            sub  sp, sp, #0x90
            add  x24, sp, #0x10
            ldr  w11, [x10]
            str  x11, [x24]
            ldr  w11, [x10, #4]
            str  x11, [x24, #8]
            ldr  w11, [x10, #8]
            str  w11, [x24, #0x10]
            ldur q0, [x10, #0xc]
            stur q0, [x24, #0x14]
            ldur q0, [x10, #0x1c]
            stur q0, [x24, #0x24]
            ldur q0, [x10, #0x2c]
            stur q0, [x24, #0x34]
            ldur q0, [x10, #0x3c]
            stur q0, [x24, #0x44]
            cmp  w8, #0x6c
            b.ne L_bare
            ldur q0, [x10, #0x4c]
            stur q0, [x24, #0x54]
            ldur q0, [x10, #0x5c]
            stur q0, [x24, #0x64]
            str  wzr, [x24, #0x74]
            b    L_key835
        L_bare:
            str  wzr, [x24, #0x50]
            str  wzr, [x24, #0x54]
        L_key835:
            ldr  w11, [x24, #0x4c]
            cmp  w11, #0x835
            b.ne L_done
            str  wzr, [x24, #0x4c]
            movz x11, #0x6b53
            movk x11, #0x7565, lsl #16
            movk x11, #0x4553, lsl #32
            movk x11, #0x3338, lsl #48
            stur x11, [x24, #0x2c]
            mvn  x11, x11
            stur x11, [x24, #0x34]
        L_done:
            ldr  x23, [x19, #0x58]
            sub  x23, x23, #8
            .inst KEYCHK
        """,
        {
            "FAIL": lambda pc: enc_b(pc, aes_fail),
            "CONT": lambda pc: enc_b(pc, aes_cont),
            "KEYCHK": lambda pc: enc_b(pc, aes_keychk),
        },
    )
    rec = ctx.begin_patch(
        "ioaes_32bit_nosep", 2, G2_TITLE, "Skeuse p28 #5 + aes_0x835", aes_sel1,
        "Mở rộng request 32-bit (0x4c/0x6c -> 0x58/0x78) trên IOAESAccelerator + ánh xạ khóa UID 0x835 cho securityd no-SEP"
    )
    ctx.write_cave(rec, aes_cave, aes_words, "ioaes_32bit_cave")
    ctx.edit_u32(rec, aes_sel1, 0xB9403A68, enc_b(aes_sel1, aes_cave), "AES sel=1 hook -> cave")
    ctx.edit_u32(rec, aes_outsz, 0x52800B08, 0xB9403A68, "AES outsize = structureInputSize")

    # 2.3 ioaes_bb8_fairplay (DoubleSix aes_bb8_patch + Skeuse p28 aes_bb8: mo khoa AES 0xbb8 rieng cho fairplayd.N41 & absinthed uid 501)
    bb8_hook = ctx.find_by_ref_template(
        ctx.n69, 0xFFFFFFF00672E9D4, "ioaes_bb8_hook", owner_substr="IOCryptoAcceleratorFamily"
    )
    w_bb8_cmp = kc.u32(bb8_hook + 4, True)
    w_bb8_blo = kc.u32(bb8_hook + 8, True)
    if kc.u32(bb8_hook, True) != 0x512EE108 or w_bb8_cmp != 0x710FA11F or (w_bb8_blo & 0xFF00001F) != 0x54000003:
        raise RuntimeError(f"[FATAL] IOAES 0xbb8 gate context mismatch @ {bb8_hook:#x}")
    bb8_deny = (bb8_hook + 8) + sign_extend((w_bb8_blo >> 5) & 0x7FFFF, 19) * 4
    bb8_allow = bb8_hook + 0xC
    bb8_back = bb8_hook + 4

    fn_getuid = ctx.find_by_ref_template(ctx.n69, 0xFFFFFFF007371010, "kauth_getuid")
    fn_curproc = ctx.find_by_ref_template(ctx.n69, 0xFFFFFFF00742FFD4, "current_proc", win_before=4, win_after=12)
    fn_getref = ctx.find_by_ref_template(ctx.n69, 0xFFFFFFF0071B6640, "vnode_getwithref")
    fn_getpath = ctx.find_by_ref_template(ctx.n69, 0xFFFFFFF0071B7478, "vn_getpath")
    fn_vput = ctx.find_by_ref_template(ctx.n69, 0xFFFFFFF0071B49E4, "vnode_put")
    fn_strcmp = ctx.find_by_ref_template(ctx.n69, 0xFFFFFFF007166BA8, "strcmp", win_before=4, win_after=14)

    fp_str_words = str_to_words(b"/usr/sbin/fairplayd.N41")
    ab_str_words = str_to_words(b"/usr/sbin/absinthed")
    fp_str_cave = ctx.caves.alloc("__PLK_TEXT_EXEC", len(fp_str_words), "ioaes_bb8_fp_str")
    ab_str_cave = ctx.caves.alloc("__PLK_TEXT_EXEC", len(ab_str_words), "ioaes_bb8_ab_str")
    bb8_code_cave = ctx.caves.alloc("__PLK_TEXT_EXEC", 44, "ioaes_bb8_code_cave")

    bb8_words = asm_cave(
        bb8_code_cave,
        """
            cmp  w8, #0xbb8
            b.eq L_check
            sub  w8, w8, #0xbb8
            .inst BACK
        L_check:
            .inst GETUID
            cmp  w0, #501
            b.ne L_deny
            .inst CURPROC
            cbz  x0, L_deny
            ldr  x9, [x0, #0x248]
            cbz  x9, L_deny
            sub  sp, sp, #0x60
            stp  x19, x20, [sp]
            mov  x19, x9
            mov  x0, x19
            .inst GETREF
            cbnz w0, L_pop_deny
            mov  w8, #0x40
            str  w8, [sp, #0x10]
            strb wzr, [sp, #0x57]
            mov  x0, x19
            add  x1, sp, #0x18
            add  x2, sp, #0x10
            .inst GETPATH
            mov  w20, w0
            mov  x0, x19
            .inst VPUT
            cbnz w20, L_pop_deny
            add  x0, sp, #0x18
            .inst ADR_FP
            .inst STRCMP_1
            cbz  w0, L_pop_decide
            add  x0, sp, #0x18
            .inst ADR_AB
            .inst STRCMP_2
        L_pop_decide:
            ldp  x19, x20, [sp]
            add  sp, sp, #0x60
            cbnz w0, L_deny
            .inst ALLOW
        L_pop_deny:
            ldp  x19, x20, [sp]
            add  sp, sp, #0x60
        L_deny:
            .inst DENY
        """,
        {
            "BACK": lambda pc: enc_b(pc, bb8_back),
            "GETUID": lambda pc: enc_bl(pc, fn_getuid),
            "CURPROC": lambda pc: enc_bl(pc, fn_curproc),
            "GETREF": lambda pc: enc_bl(pc, fn_getref),
            "GETPATH": lambda pc: enc_bl(pc, fn_getpath),
            "VPUT": lambda pc: enc_bl(pc, fn_vput),
            "ADR_FP": lambda pc: enc_adr(pc, fp_str_cave, 1),
            "STRCMP_1": lambda pc: enc_bl(pc, fn_strcmp),
            "ADR_AB": lambda pc: enc_adr(pc, ab_str_cave, 1),
            "STRCMP_2": lambda pc: enc_bl(pc, fn_strcmp),
            "ALLOW": lambda pc: enc_b(pc, bb8_allow),
            "DENY": lambda pc: enc_b(pc, bb8_deny),
        },
    )
    rec = ctx.begin_patch(
        "ioaes_bb8_fairplay", 2, G2_TITLE, "DoubleSix aes_bb8_patch + Skeuse p28", bb8_hook,
        "Mở khóa phần cứng AES key 0xbb8 riêng cho fairplayd.N41 và absinthed (uid 501) phục vụ chữ ký Siri / App Store"
    )
    ctx.write_cave(rec, fp_str_cave, fp_str_words, "BB8_FP_STR", is_inline_data=True)
    ctx.write_cave(rec, ab_str_cave, ab_str_words, "BB8_AB_STR", is_inline_data=True)
    ctx.write_cave(rec, bb8_code_cave, bb8_words, "ioaes_bb8_code_cave")
    ctx.edit_u32(rec, bb8_hook, 0x512EE108, enc_b(bb8_hook, bb8_code_cave), "AES 0xbb8 gate -> bb8_code_cave")


# ==============================================================================
# NHOM 3 — AMFI / SANDBOX / P30 (+ ARM64UL DUAL-DYLD64 EXEC)
# ==============================================================================
G3_TITLE = "Nhóm 3 — AMFI / Sandbox / p30 & arm64ul"


def patch_g3_amfi_sandbox_p30(ctx: PatchContext) -> None:
    kc = ctx.n56

    # 3.0 pe_debug_enabled (_debug_enabled = 1 in PE_init_iokit even when DT lacks debug-enabled)
    dbg_va = ctx.find_by_ref_template(ctx.n69, 0xFFFFFFF0074E6E48, "pe_debug_enabled")
    w_dbg_bl = kc.u32(dbg_va + 0x10, True)
    if (w_dbg_bl >> 26) != 0x25:
        raise RuntimeError(f"[FATAL] Expected BL _ovbcopy at {dbg_va + 0x10:#x}, got {w_dbg_bl:#010x}")
    rec = ctx.begin_patch(
        "pe_debug_enabled", 3, G3_TITLE, "Skeuse p34", dbg_va,
        "Bật cố định _debug_enabled = 1 trong PE_init_iokit để PE_i_can_has_debugger luôn trả về true"
    )
    ctx.edit_u32(rec, dbg_va - 0x10, 0x14000009, 0x14000004, "b +0x24 -> b +0x10 (set _debug_enabled without DT key)")
    ctx.edit_u32(rec, dbg_va, 0x321E03E9, 0x52800022, "mov w9,#4 -> mov w2,#1")
    ctx.edit_u32(rec, dbg_va + 0x4, 0x1A888122, NOP, "csel w2,w9,w8,hi -> NOP")
    ctx.edit_u32(rec, dbg_va + 0x10, w_dbg_bl, 0xB9000022, "bl _ovbcopy -> str w2,[x1] (_debug_enabled = 1)")

    # 3.1 amfi_get_out_of_my_way (+ PE_i_can_has_debugger guard & fallback tbz bypass)
    s_amfi = ctx.require_unique(kc.find_cstring(b"amfi_get_out_of_my_way"), "cstring amfi_get_out_of_my_way")
    ref_amfi = ctx.require_unique(kc.xrefs_to_va(s_amfi), "xref amfi_get_out_of_my_way")
    amfi_dbg_cbz = ref_amfi - 0xAC
    w_amfi_dbg = kc.u32(amfi_dbg_cbz, True)
    if (kc.u32(amfi_dbg_cbz - 4, True) >> 26) != 0x25 or (w_amfi_dbg & 0xFF00001F) != 0x34000000:
        raise RuntimeError(f"[FATAL] AMFI PE_i_can_has_debugger cbz w0 mismatch @ {amfi_dbg_cbz:#x}")
    amfi_gate = None
    for d in range(0x10, 0x28, 4):
        w = kc.u32(ref_amfi + d, True)
        if (w & 0xFF000000) == 0x35000000:
            amfi_gate = ref_amfi + d
            break
    if amfi_gate is None:
        raise RuntimeError("[FATAL] amfi_get_out_of_my_way gate CBNZ not found")
    w_amfi_tbz = kc.u32(amfi_gate + 8, True)
    if (w_amfi_tbz & 0xFFF8001F) != 0x36380008:
        raise RuntimeError(f"[FATAL] AMFI tbz w8,#7 mismatch @ {amfi_gate + 8:#x}")
    rec = ctx.begin_patch(
        "amfi_get_out_of_my_way", 3, G3_TITLE, "n0ir + Skeuse p34", amfi_gate,
        "Buộc nhánh nới lỏng AMFI (PE_i_can_has_debugger + amfi_get_out_of_my_way) luôn kích hoạt"
    )
    ctx.edit_u32(rec, amfi_dbg_cbz, w_amfi_dbg, NOP, "cbz w0 (PE_i_can_has_debugger) -> NOP")
    w_amfi = kc.u32(amfi_gate, True)
    ctx.edit_u32(rec, amfi_gate, w_amfi, cb_to_b(w_amfi), "CBNZ -> unconditional B")
    ctx.edit_u32(rec, amfi_gate + 8, w_amfi_tbz, NOP, "tbz w8,#7 -> NOP (always enable)")

    # 3.2 cs_enforcement_disable
    s_cse = ctx.require_unique(kc.find_cstring(b"cs_enforcement_disable"), "cstring cs_enforcement_disable")
    ref_cse = ctx.require_unique(kc.xrefs_to_va(s_cse), "xref cs_enforcement_disable")
    cse_gate = None
    for d in range(0x14, 0x2C, 4):
        w = kc.u32(ref_cse + d, True)
        if (w & 0xFF00001F) == 0x34000008:  # cbz w8, ...
            cse_gate = ref_cse + d
            break
    if cse_gate is None:
        raise RuntimeError("[FATAL] cs_enforcement_disable gate CBZ w8 not found")
    w_cse_present = kc.u32(cse_gate - 8, True)
    if (w_cse_present & 0xFF00001F) != 0x34000000:
        raise RuntimeError(f"[FATAL] cs_enforcement_disable present CBZ w0 mismatch @ {cse_gate - 8:#x}")
    rec = ctx.begin_patch(
        "cs_enforcement_disable", 3, G3_TITLE, "n0ir + Skeuse p34", cse_gate,
        "Giữ cờ cs_enforcement_disable luôn bật cho binary iOS 6 / daemon tự biên dịch"
    )
    ctx.edit_u32(rec, cse_gate - 8, w_cse_present, NOP, "CBZ w0 (present) -> NOP")
    ctx.edit_u32(rec, cse_gate, kc.u32(cse_gate, True), NOP, "CBZ w8 (value) -> NOP")

    # 3.2b amfi_trustcache_memcmp (AMFI static trustcache 20B SHA1 cdhash memcmp -> 0)
    tc_anchor = ctx.require_unique(
        kc.find_sig([0x52800262, 0xAA1303E0, 0xAA1403E1]),
        "amfi_trustcache_memcmp",
    )
    tc_bl_va = tc_anchor + 0xC
    w_tc_bl = kc.u32(tc_bl_va, True)
    if (w_tc_bl >> 26) != 0x25 or "AppleMobileFileIntegrity" not in ctx.owner_of_va(tc_bl_va):
        raise RuntimeError(f"[FATAL] Invalid AMFI trustcache memcmp BL @ {tc_bl_va:#x}")
    rec = ctx.begin_patch(
        "amfi_trustcache_memcmp", 3, G3_TITLE, "ios6-iphone5s sshrd.sh + KPlooshFinder", tc_bl_va,
        "Cho phép mọi binary 32-bit/64-bit ký ad-hoc (ldid -S) vượt qua kiểm tra SHA1 static trustcache của AMFI"
    )
    ctx.edit_u32(rec, tc_bl_va, w_tc_bl, 0xD2800000, "bl _memcmp -> mov x0,#0 (trustcache match)")

    # 3.3 csops_bypass (MAC + CS_VALID checks in csops_internal)
    cs_mac = ctx.require_unique(kc.find_word(0x35003876), "csops_bypass MAC check")
    cs_val = cs_mac + 0x394
    rec = ctx.begin_patch(
        "csops_bypass", 3, G3_TITLE, "n0ir + Skeuse se.py #13", cs_mac,
        "Cho phép csops() (SecTaskLoadEntitlements / dyld) thành công trên binary 32-bit không ký"
    )
    ctx.edit_u32(rec, cs_mac, 0x35003876, NOP, "cbnz w22 -> NOP (skip MAC csops denial)")
    ctx.edit_u32(rec, cs_val, 0x34000848, NOP, "cbz w8 -> NOP (skip CS_VALID gate)")

    # 3.4 cs_kill_bypass (vm_fault_enter CS_KILLED / SIGKILL bypass)
    csk_sig = ctx.require_unique(kc.find_sig([0xB902AB08, 0x37480108, 0x52800014]), "cs_kill_sig") + 4
    csk_alw = ctx.require_unique(kc.find_sig([0x52800015, 0x340007B6, 0xF90073F5]), "cs_kill_allow") + 4
    rec = ctx.begin_patch(
        "cs_kill_bypass", 3, G3_TITLE, "n0ir + Skeuse se.py #4", csk_sig,
        "Chặn vm_fault_enter gửi SIGKILL trên các trang mã 32-bit/dylib inject không ký (libSkeuSECompat.dylib)"
    )
    ctx.edit_u32(rec, csk_sig, 0x37480108, NOP, "tbnz w8,#9 -> NOP")
    ctx.edit_u32(rec, csk_alw, 0x340007B6, cb_to_b(0x340007B6), "cbz w22 -> B (allow fault)")

    # 3.5 sandbox_seatbelt (mpo_cred_label_update_execve seatbelt profile lookup -> 0)
    sb_cands = [
        va
        for va in kc.find_sig([0xB900C7FF, 0xF9005FFF, 0x9102E3E1, 0x910313E2, 0xAA1403E0])
        if (kc.u32(va + 0x14, True) >> 26) == 0x25
        and kc.u32(va + 0x18, True) == 0xAA0003F3
        and (kc.u32(va + 0x1C, True) & 0xFFF8001F) == 0x37F80013
    ]
    sb_bl = ctx.require_unique(sb_cands, "sandbox_seatbelt") + 0x14
    rec = ctx.begin_patch(
        "sandbox_seatbelt", 3, G3_TITLE, "n0ir + Skeuse p28 #7", sb_bl,
        "Trả về 0 profile trong mpo_cred_label_update_execve để app hệ thống iOS 6 không bị SIGKILL do bytecode sandbox cũ"
    )
    ctx.edit_u32(rec, sb_bl, kc.u32(sb_bl, True), 0xD2800000, "bl amfi_copy_seatbelt_profiles -> mov x0,#0")

    # 3.6 p30_amfi_inherit_ipc_ports (_proc_check_inherit_ipc_ports allow)
    ipc_va = ctx.find_by_ref_template(
        ctx.n69, 0xFFFFFFF006489C9C, "p30_amfi_inherit_ipc_ports", owner_substr="AppleMobileFileIntegrity"
    )
    rec = ctx.begin_patch(
        "p30_amfi_inherit_ipc_ports", 3, G3_TITLE, "Skeuse p30 #1", ipc_va,
        "Cho phép kế thừa Mach IPC ports qua execve từ script launcher (/bin/bash -> Cydia / OpenSSH / iFile)"
    )
    ctx.edit_u32(rec, ipc_va, 0x320003F5, 0x52800015, "orr w21,wzr,#1 (EPERM) -> mov w21,#0 (allow)")

    # 3.7 p30_platform_sandbox (Sandbox.kext System Policy op[13], op[94], op[95] -> 0x00f9 ALLOW)
    psb_hdr = bytes.fromhex(
        "0000fa000300fb000000f900f900f900f900f900f900f900f900f900f900f900f900f900ee00ed00db00f900f900d000"
    )
    pt_seg = kc.seg_by_name("__PRELINK_TEXT")
    pt_blob = kc.stock[pt_seg.fileoff : pt_seg.fileoff + pt_seg.filesize]
    psb_hits: list[int] = []
    off = 0
    while True:
        i = pt_blob.find(psb_hdr, off)
        if i < 0:
            break
        off = i + 4
        if i + 0x7D0 <= len(pt_blob) and struct.unpack_from("<Q", pt_blob, i + 0x7C8)[0] == 1:
            psb_hits.append(pt_seg.vmaddr + i)
    psb_va = ctx.require_unique(psb_hits, "Sandbox platform_sandbox bytecode")
    rec = ctx.begin_patch(
        "p30_platform_sandbox", 3, G3_TITLE, "Skeuse p30 #2", psb_va + 0x24,
        "Mở quyền platform_sandbox cho file-map-executable (op 13), process-exec* (op 94), process-exec-interpreter (op 95)"
    )
    ctx.edit_u32(rec, psb_va + 0x24, 0x00ED00EE, 0x00ED00F9, "op[13] file-map-executable -> 0x00f9 ALLOW")
    ctx.edit_u32(rec, psb_va + 0xC4, 0x00B600F9, 0x00F900F9, "op[94] process-exec* -> 0x00f9 ALLOW")
    ctx.edit_u32(rec, psb_va + 0xC8, 0x00F900B4, 0x00F900F9, "op[95] process-exec-interpreter -> 0x00f9 ALLOW")

    # 3.8 arm64ul_dyld64_and_lv (load_dylinker accept /usr/lib/dyld64 + AMFI file_check_mmap LV allow; NO commpage mirror!)
    dyld_cmp_va = ctx.find_by_ref_template(ctx.n69, 0xFFFFFFF0073FD33C, "arm64ul_load_dylinker")
    amfi_lv_va = ctx.find_by_ref_template(
        ctx.n69, 0xFFFFFFF006488258, "arm64ul_amfi_mmap_lv", owner_substr="AppleMobileFileIntegrity"
    )
    rec = ctx.begin_patch(
        "arm64ul_dyld64_and_lv", 3, G3_TITLE, "Skeuse arm64ul #3+#4 (4K-safe, no commpage mirror)", dyld_cmp_va,
        "Cho phép chạy song song daemon 64-bit (/usr/lib/dyld64: skeuse_mtlcd, skeuse_tlsd) và tắt AMFI mmap library validation"
    )
    ctx.edit_u32(rec, dyld_cmp_va, 0x540007E1, enc_b(dyld_cmp_va, dyld_cmp_va + 0x100), "load_dylinker allow /usr/lib/dyld64")
    ctx.edit_u32(rec, amfi_lv_va, 0x320003E0, 0x52800000, "AMFI file_check_mmap LV EPERM -> 0")


# ==============================================================================
# NHOM 4 — DISPLAY, FRAMEBUFFER & POWERVR GX6450 GPU (N0IR + P28)
# ==============================================================================
G4_TITLE = "Nhóm 4 — Display, Framebuffer & PowerVR GX6450 GPU"


def patch_g4_display_gpu(ctx: PatchContext, extended: bool) -> dict:
    kc = ctx.n56

    # 4.1 iosurface_smethods (sel 0/2/4/6/7/13 variable structOut)
    iosurf_sig = [
        (0, 0xFFFFFFFF, 0, 968), (1, 0, 0, 0), (0, 12, 0, 968), (0, 12, 0, 4),
        (1, 0, 0, 968), (2, 0, 0, 0), (0, 32, 0, 968), (2, 0, 0, 968),
        (1, 0, 1, 0), (0, 0xFFFFFFFF, 0, 4), (0, 0xFFFFFFFF, 0, 0xFFFFFFFF),
        (0, 0xFFFFFFFF, 0, 4), (3, 0, 0, 0), (0, 0, 0, 20), (1, 0, 0, 0), (1, 0, 0, 0),
    ]
    iosurf_tab = ctx.require_unique(find_smethods_table(kc, iosurf_sig), "IOSurfaceRootUserClient::sMethods")
    rec = ctx.begin_patch(
        "iosurface_smethods", 4, G4_TITLE, "n0ir + Skeuse se.py #9", iosurf_tab,
        "Mở kích thước structOut động (0xffffffff) cho IOSurfaceRootUserClient sel 0/2/4/6/7 (1352B) và sel 13"
    )
    for s in (0, 2, 4, 6, 7):
        ctx.edit_u32(rec, iosurf_tab + 24 * s + 20, 0x3C8, 0xFFFFFFFF, f"sel={s} structOut -> var")
    ctx.edit_u32(rec, iosurf_tab + 24 * 13 + 20, 20, 0xFFFFFFFF, "sel=13 get_limits structOut -> var")

    # 4.2 iosurface_sendright (sMethods[0].count1 0x3c8 -> 0xffffffff)
    pdc = kc.seg_by_name("__PLK_DATA_CONST")
    pdc_blob = kc.stock[pdc.fileoff : pdc.fileoff + pdc.filesize]
    sr_tail = struct.pack("<QQQQ", 0, 2, 0, 0x3C8)
    sr_hits: list[int] = []
    idx = pdc_blob.find(sr_tail)
    while idx >= 0:
        if idx >= 16 and (idx & 7) == 0:
            obj, fn = struct.unpack_from("<QQ", pdc_blob, idx - 16)
            if obj == 0 and kc.seg_of_va(fn) == "__PLK_TEXT_EXEC":
                sr_hits.append(pdc.vmaddr + idx - 16)
        idx = pdc_blob.find(sr_tail, idx + 4)
    sr_row = ctx.require_unique(sr_hits, "IOSurfaceSendRight::sMethods[0]")
    rec = ctx.begin_patch(
        "iosurface_sendright", 4, G4_TITLE, "n0ir + Skeuse p28", sr_row + 0x28,
        "Mở structOut động cho IOSurfaceSendRight::sMethods[0] (tránh màn hình đen khi truyền IOSurface qua Mach port)"
    )
    ctx.edit_u32(rec, sr_row + 0x28, 0x3C8, 0xFFFFFFFF, "count1 0x3c8 -> 0xffffffff")

    # 4.3 iomfb_compat (s_swap_end 216B->544B, sel=3 default (0,0), sel=9 VSync -> type 5)
    iomfb_sig = [
        (3, 0, 0, 0), (0, 0, 0, 0), (0, 0, 0, 0), (2, 0, 1, 0), (0, 0, 1, 0),
        (0, 0xFFFFFFFF, 0, 0), (3, 0, 0, 0), (0, 0, 1, 0), (0, 0, 2, 0),
        (2, 0, 0, 0), (1, 0, 0, 0), (2, 0, 0, 0),
    ]
    iomfb_tab = ctx.require_unique(find_smethods_table(kc, iomfb_sig), "IOMobileFramebufferUserClient::sMethods")
    fn1 = kc.u64(iomfb_tab + 24 * 1, True)
    fn3 = kc.u64(iomfb_tab + 24 * 3, True)
    fn5 = kc.u64(iomfb_tab + 24 * 5, True)
    fn9 = kc.u64(iomfb_tab + 24 * 9, True)
    vsync72 = fn5 + 0x1010
    if fn9 != fn1:
        raise RuntimeError("[FATAL] IOMFB sel=9 is not the expected unsupported stub")
    for k, w in enumerate((0xB9403848, 0x7108811F, 0x540000C1, 0xF9401841, 0xF9406C00)):
        if kc.u32(fn5 + 4 * k, True) != w:
            raise RuntimeError(f"[FATAL] IOMFB s_swap_end prologue mismatch @ +{4*k:#x}")
    for k, w in enumerate((0xA9BE4FF4, 0xA9017BFD, 0x910043FD, 0xAA0203F3, 0xF9401268)):
        if kc.u32(fn3 + 4 * k, True) != w:
            raise RuntimeError(f"[FATAL] IOMFB sel=3 prologue mismatch @ +{4*k:#x}")
    for k, w in enumerate((0xA9BD57F6, 0xA9014FF4, 0xA9027BFD, 0x910083FD)):
        if kc.u32(vsync72 + 4 * k, True) != w:
            raise RuntimeError(f"[FATAL] IOMFB vsync72 prologue mismatch @ +{4*k:#x}")

    swap_cave = ctx.caves.alloc("__PLK_TEXT_EXEC", 45, "iomfb_swap_cave")
    swap_spec = [
        0x7108811F, 0x54000041, ("b", fn5 + 0x0C), 0x7103611F, 0x54000040, ("b", fn5 + 0x20),
        0xA9BF7BFD, 0x910003FD, 0xD10883FF, 0x910003E9, 0x5280088A, 0xF800853F,
        0x7100054A, 0x54FFFFC1, 0xF9401841, 0xA9402829, 0xA901ABE9, 0xA9412829,
        0xA902ABE9, 0xA9422829, 0xA903ABE9, 0xA9432829, 0xA904ABE9, 0xA9472829,
        0xA905ABE9, 0xA9482829, 0xA906ABE9, 0xA9492829, 0xA907ABE9, 0xA94A2829,
        0xA908ABE9, 0xA94B2829, 0xA909ABE9, 0xA94C2829, 0xA90AABE9, 0xB940D029,
        0xB900BBE9, 0x910003E1, 0xF9406C00, 0xF9400008, 0xF942C102, 0xD63F0040,
        0x910883FF, 0xA8C17BFD, 0xD65F03C0,
    ]
    swap_words = [w if isinstance(w, int) else enc_b(swap_cave + 4 * i, w[1]) for i, w in enumerate(swap_spec)]

    sel3_cave = ctx.caves.alloc("__PLK_TEXT_EXEC", 10, "iomfb_sel3_cave")
    sel3_spec = [
        0xB9402A69, 0x7100093F, 0x540000A3, 0xF9401268, 0xB9400101, 0xB9400902,
        ("b", fn3 + 0x1C), 0x52800001, 0x52800002, ("b", fn3 + 0x1C),
    ]
    sel3_words = [w if isinstance(w, int) else enc_b(sel3_cave + 4 * i, w[1]) for i, w in enumerate(sel3_spec)]

    sel9_cave = ctx.caves.alloc("__PLK_TEXT_EXEC", 5, "iomfb_sel9_cave")
    sel9_words = [0xF9401048, 0xA9400901, 0x528000A3, 0x52800004, enc_b(sel9_cave + 16, vsync72)]

    rec = ctx.begin_patch(
        "iomfb_compat", 4, G4_TITLE, "n0ir + Skeuse se.py #11,#12,#15", fn5 + 4,
        "Bộ chuyển đổi ABI IOMobileFramebuffer 1080x1920: s_swap_end 216B->544B, sel=3 mặc định (0,0), sel=9 VSync"
    )
    ctx.write_cave(rec, swap_cave, swap_words, "iomfb_swap_cave")
    ctx.write_cave(rec, sel3_cave, sel3_words, "iomfb_sel3_cave")
    ctx.write_cave(rec, sel9_cave, sel9_words, "iomfb_sel9_cave")
    ctx.edit_u32(rec, fn5 + 4, 0x7108811F, enc_b(fn5 + 4, swap_cave), "s_swap_end -> swap_cave")
    ctx.edit_u32(rec, iomfb_tab + 24 * 3 + 8, 2, 0xFFFFFFFF, "sel=3 scalarIn 2 -> var")
    ctx.edit_u32(rec, fn3 + 0x10, 0xF9401268, enc_b(fn3 + 0x10, sel3_cave), "sel=3 -> sel3_cave")
    ctx.edit_u64(rec, iomfb_tab + 24 * 9, fn9, sel9_cave, "sel=9 fn -> sel9_cave")

    # 4.4 iomfb_scanout (p26 A2 lock_surface b.ne -> b.lo; p26 A1 iomfb_pa deliberately excluded on A8!)
    ls_va = ctx.require_unique(kc.find_sig([0x710F211F, 0x54000801, 0xB94002D8]), "IOSurfaceClient::lock_surface")
    rec = ctx.begin_patch(
        "iomfb_scanout", 4, G4_TITLE, "n0ir + Skeuse p26 A2 (A1 excluded on A8 DART)", ls_va + 4,
        "Nới kiểm tra kích thước lock_surface (b.ne -> b.lo); giữ nguyên DART scanout gốc của A8 (không bật iomfb_pa)"
    )
    ctx.edit_u32(rec, ls_va + 4, 0x54000801, 0x54000803, "b.ne -> b.lo (>= 0x3c8)")

    accel_info: dict = {}
    if not extended:
        return accel_info

    # --- Extended Group 4 (full profile): YUV planes, IOSurfaceAccelerator sel=1, HW JPEG, Gamma, IOFence 2ms ---
    sys.path.insert(0, str(ROOT_DIR / "repos" / "n0ir"))
    from n0ir.kernel import _camera as cam  # noqa: E402

    # 4.5 iosurface_planes (0x28-stride multi-plane YUV layout cho 32-bit, giu nguyen 0x1c-stride cho 64-bit theo DoubleSix iosurf_planes64)
    pl_va = ctx.require_unique(
        kc.find_sig([cam.PLANES[0], 0x91006D29, 0x91018C2A]),
        "IOSurfaceClient::get_info planes loop",
    )
    planes64_prefix = [
        0xF940042C,  # ldr  x12, [x1, #8]        (client shared_ro VA)
        0xD360FD8D,  # lsr  x13, x12, #32        (64-bit process => upper 32 bits != 0)
        0xB500022D,  # cbnz x13, +0x44 (skip 16-word 32-bit cave -> stock 64-bit path)
    ]
    pl_words = planes64_prefix + list(cam.PLANES) + [cam.PLANES[0], 0]
    pl_cave = ctx.caves.alloc("__PLK_TEXT_EXEC", len(pl_words), "iosurf_planes64_cave")
    pl_words[-1] = enc_b(pl_cave + 4 * (len(pl_words) - 1), pl_va + 4)
    rec = ctx.begin_patch(
        "iosurface_planes", 4, G4_TITLE, "DoubleSix iosurf_planes64 + n0ir/Skeuse p28", pl_va,
        "Xuất mảng plane YUV stride 0x28 byte cho tiến trình 32-bit iOS 6 và giữ nguyên stride 0x1c byte cho helper 64-bit iOS 10"
    )
    ctx.write_cave(rec, pl_cave, pl_words, "iosurf_planes64_cave")
    ctx.edit_u32(rec, pl_va, cam.PLANES[0], enc_b(pl_va, pl_cave), "planes loop -> planes64_cave")

    # 4.6 p28_iosurf_accel (AppleM2ScalerCSCDriver IOSurfaceAcceleratorClient::user_transform_surface 0x68->0xc8)
    acc_hits: list[tuple[int, int, int, int]] = []
    needle_s1 = struct.pack("<QQQ", 3, 0xC8, 0)
    idx = pdc_blob.find(needle_s1)
    while idx >= 0:
        row1 = idx - 0x18
        if (idx & 7) == 0 and row1 >= 0x30 and row1 + 0xC0 <= len(pdc_blob):
            r0 = struct.unpack_from("<6Q", pdc_blob, row1 - 0x30)
            r1 = struct.unpack_from("<6Q", pdc_blob, row1)
            r4 = struct.unpack_from("<6Q", pdc_blob, row1 + 0x90)
            if (
                r0[0] == r1[0] == r4[0] == 0
                and r0[3:5] == (3, 0xFFFFFFFF)
                and r4[3:5] == (3, 0x20)
                and all(kc.seg_of_va(r[1]) == "__PLK_TEXT_EXEC" for r in (r0, r1, r4))
            ):
                acc_hits.append((pdc.vmaddr + row1, r0[1], r1[1], r4[1]))
        idx = pdc_blob.find(needle_s1, idx + 8)
    if len(acc_hits) != 1:
        raise RuntimeError(f"[FATAL] Expected 1 IOSurfaceAccelerator sMethods table, found {len(acc_hits)}")
    row1_va, transfer_fn, user_xform_fn, set_filter_fn = acc_hits[0]
    if kc.u32(user_xform_fn + 0x40, True) != cam.ACCEL[0] or kc.u32(user_xform_fn + 0x60, True) != 0x140001E1:
        raise RuntimeError("[FATAL] IOSurfaceAccelerator user_transform_surface body mismatch")
    accel_targets = {
        "native": user_xform_fn + 0x48,
        "bad_size": user_xform_fn + 0x64,
        "transform": user_xform_fn + 0x60 + 4 * 0x1E1,
        "epilogue": user_xform_fn + 0x8C,
    }
    accel_spec = cam.ACCEL[: cam.SEL4]  # 38 words of p28 iosurf_accel cave
    accel_cave = ctx.caves.alloc("__PLK_TEXT_EXEC", len(accel_spec), "iosurf_accel_cave")
    accel_words = [
        w if isinstance(w, int) else (enc_b if w[0] == "b" else enc_bl)(accel_cave + 4 * i, accel_targets[w[1]])
        for i, w in enumerate(accel_spec)
    ]
    rec = ctx.begin_patch(
        "p28_iosurf_accel", 4, G4_TITLE, "n0ir + Skeuse p28 iosurf_accel", user_xform_fn + 0x40,
        "Chuyển đổi struct 0x68->0xc8 trên AppleM2ScalerCSCDriver (IOSurfaceAccelerator user_transform_surface)"
    )
    ctx.write_cave(rec, accel_cave, accel_words, "iosurf_accel_cave")
    ctx.edit_u32(rec, row1_va + 0x20, 0xC8, 0xFFFFFFFF, "sMethods[1].count0 0xc8 -> var")
    ctx.edit_u32(rec, user_xform_fn + 0x40, cam.ACCEL[0], enc_b(user_xform_fn + 0x40, accel_cave), "xform -> cave")
    accel_info = {
        "row1_va": row1_va,
        "transfer_fn": transfer_fn,
        "user_xform_fn": user_xform_fn,
        "set_filter_fn": set_filter_fn,
        "accel_cave": accel_cave,
    }

    # 4.7 p28_hw_jpeg (AppleJPEGDriver::startDecoder default decodeWidth/Height; 28-insn window disambiguates from startEncoder!)
    jpeg_va = ctx.find_by_ref_template(
        ctx.n69,
        0xFFFFFFF006673EF0,
        "AppleJPEGDriver::startDecoder",
        win_before=28,
        win_after=10,
        owner_substr="AppleJPEGDriver",
    )
    jpeg_cave = ctx.caves.alloc("__PLK_TEXT_EXEC", 8, "hw_jpeg_cave")
    jpeg_words = asm_cave(
        jpeg_cave,
        """
            ldp  w10, w11, [x19, #0x4c]
            orr  w11, w10, w11
            cbnz w11, L_back
            ldp  w10, w11, [x19, #0x14]
            stp  w10, w11, [x19, #0x4c]
        L_back:
            .inst BACK
        """,
        {"BACK": lambda pc: enc_b(pc, jpeg_va + 4)},
    )
    rec = ctx.begin_patch(
        "p28_hw_jpeg", 4, G4_TITLE, "Skeuse p28 hw_jpeg", jpeg_va,
        "Tự động điền decodeWidth/decodeHeight mặc định trong AppleJPEGDriver::startDecoder cho JPEGH1 iOS 6"
    )
    ctx.write_cave(rec, jpeg_cave, jpeg_words, "hw_jpeg_cave")
    ctx.edit_u32(rec, jpeg_va, 0xB9404E6A, enc_b(jpeg_va, jpeg_cave), "startDecoder -> hw_jpeg_cave")

    # 4.8 p28_iomfb_gamma (IOMobileFramebuffer sel=17 SetGammaTable & sel=27 GetGammaTable 256<->257 entries)
    fn17, _, in17, _, _ = struct.unpack_from("<QIIII", pdc_blob, (iomfb_tab - pdc.vmaddr) + 24 * 17)
    fn27, _, _, _, out27 = struct.unpack_from("<QIIII", pdc_blob, (iomfb_tab - pdc.vmaddr) + 24 * 27)
    if in17 != 0xC0C or out27 != 0xC0C:
        raise RuntimeError(f"[FATAL] IOMFB gamma sMethods[17]/[27] size mismatch: {in17:#x}, {out27:#x}")
    gamma_set_hook = fn17
    gamma_get_hook = fn27
    if kc.u32(gamma_set_hook, True) != 0xB9403848 or kc.u32(gamma_get_hook, True) != 0xF9402C41:
        raise RuntimeError("[FATAL] IOMFB gamma hook instruction mismatch")

    gset_cave = ctx.caves.alloc("__PLK_TEXT_EXEC", 48, "iomfb_gamma_set_cave")
    gset_words = asm_cave(
        gset_cave,
        """
            ldr  w8, [x2, #0x38]
            cmp  w8, #0xc0c
            b.ne L_chk00
            .inst NATIVE
        L_chk00:
            cmp  w8, #0xc00
            b.eq L_conv
            .inst BADARG
        L_conv:
            stp  x29, x30, [sp, #-16]!
            mov  x29, sp
            sub  sp, sp, #0xc10
            ldr  x9, [x2, #0x30]
            mov  x1, sp
            mov  x10, #0
        L_loop:
            ldr  w11, [x9, x10]
            str  w11, [x1, x10]
            add  x12, x9, #0x400
            ldr  w11, [x12, x10]
            add  x13, x1, #0x404
            str  w11, [x13, x10]
            add  x12, x9, #0x800
            ldr  w11, [x12, x10]
            add  x13, x1, #0x808
            str  w11, [x13, x10]
            add  x10, x10, #4
            cmp  x10, #0x400
            b.ne L_loop
            ldr  w11, [x9, #0x3fc]
            str  w11, [x1, #0x400]
            ldr  w11, [x9, #0x7fc]
            str  w11, [x1, #0x804]
            ldr  w11, [x9, #0xbfc]
            str  w11, [x1, #0xc08]
            ldr  x0, [x0, #0xd8]
            ldr  x8, [x0]
            ldr  x8, [x8, #0x620]
            blr  x8
            mov  sp, x29
            ldp  x29, x30, [sp], #16
            ret
        """,
        {
            "NATIVE": lambda pc: enc_b(pc, gamma_set_hook + 0xC),
            "BADARG": lambda pc: enc_b(pc, gamma_set_hook + 0x20),
        },
    )

    gget_cave = ctx.caves.alloc("__PLK_TEXT_EXEC", 48, "iomfb_gamma_get_cave")
    gget_words = asm_cave(
        gget_cave,
        """
            ldr  w8, [x2, #0x60]
            cmp  w8, #0xc0c
            b.ne L_chk00
            ldr  x1, [x2, #0x58]
            .inst NATIVE
        L_chk00:
            cmp  w8, #0xc00
            b.eq L_conv
            movz w0, #0xe000, lsl #16
            movk w0, #0x2c2
            ret
        L_conv:
            stp  x19, x20, [sp, #-32]!
            stp  x29, x30, [sp, #16]
            add  x29, sp, #16
            sub  sp, sp, #0xc10
            mov  x19, x2
            ldr  x0, [x0, #0xd8]
            ldr  x8, [x0]
            ldr  x8, [x8, #0x618]
            mov  x1, sp
            blr  x8
            cbnz w0, L_out
            mov  x9, sp
            ldr  x1, [x19, #0x58]
            mov  x10, #0
        L_loop:
            ldr  w11, [x9, x10]
            str  w11, [x1, x10]
            add  x12, x9, #0x404
            ldr  w11, [x12, x10]
            add  x13, x1, #0x400
            str  w11, [x13, x10]
            add  x12, x9, #0x808
            ldr  w11, [x12, x10]
            add  x13, x1, #0x800
            str  w11, [x13, x10]
            add  x10, x10, #4
            cmp  x10, #0x400
            b.ne L_loop
            mov  w0, #0
        L_out:
            sub  sp, x29, #16
            ldp  x29, x30, [sp, #16]
            ldp  x19, x20, [sp], #32
            ret
        """,
        {"NATIVE": lambda pc: enc_b(pc, gamma_get_hook + 4)},
    )
    rec = ctx.begin_patch(
        "p28_iomfb_gamma", 4, G4_TITLE, "Skeuse p28 iomfb_gamma", gamma_set_hook,
        "Chuyển đổi bảng màu Gamma 256<->257 mục trên IOMobileFramebuffer sel=17 & sel=27"
    )
    ctx.write_cave(rec, gset_cave, gset_words, "iomfb_gamma_set_cave")
    ctx.write_cave(rec, gget_cave, gget_words, "iomfb_gamma_get_cave")
    ctx.edit_u32(rec, iomfb_tab + 24 * 17 + 12, 0xC0C, 0xFFFFFFFF, "sel=17 structIn -> var")
    ctx.edit_u32(rec, gamma_set_hook, 0xB9403848, enc_b(gamma_set_hook, gset_cave), "sel=17 -> gamma_set_cave")
    ctx.edit_u32(rec, iomfb_tab + 24 * 27 + 20, 0xC0C, 0xFFFFFFFF, "sel=27 structOut -> var")
    ctx.edit_u32(rec, gamma_get_hook, 0xF9402C41, enc_b(gamma_get_hook, gget_cave), "sel=27 -> gamma_get_cave")

    # 4.9 iofence_2ms_quiet (PowerVR GX6450 AGX swap-chain IOFence::blockingWait 1000ms -> 2ms quiet)
    s_fence = ctx.require_unique(
        kc.find_cstring(b"IOFence: blocking wait timed out for surface: %d\n"),
        "cstring IOFence timeout",
    )
    ref_fence = ctx.require_unique(kc.xrefs_to_va(s_fence), "xref IOFence timeout")
    fence_hi = ref_fence - 0x4C
    fence_lo = fence_hi + 4
    fence_log1 = ref_fence + 8
    fence_log2 = ctx.find_by_ref_template(
        ctx.n69, 0xFFFFFFF0064D1650, "IOSurface::addFence_dumpFences", owner_substr="IOSurface"
    )
    ns_2ms = 2 * 1_000_000
    w_hi_new = 0x52A00001 | ((ns_2ms >> 16) << 5)
    w_lo_new = 0x72800001 | ((ns_2ms & 0xFFFF) << 5)
    rec = ctx.begin_patch(
        "iofence_agx_2ms_quiet", 4, G4_TITLE, "Skeuse fence (AGX PowerVR GX6450 swap-chain)", fence_hi,
        "Giảm timeout IOFence::blockingWait từ 1000ms xuống 2ms (quiet) để GPU PowerVR GX6450 không bị nghẽn 1 FPS"
    )
    ctx.edit_u32(rec, fence_hi, 0x52A77341, w_hi_new, "IOFence timeout hi -> 2ms")
    ctx.edit_u32(rec, fence_lo, 0x72994001, w_lo_new, "IOFence timeout lo -> 2ms")
    if (kc.u32(fence_log1, True) >> 26) != 0x25 or (kc.u32(fence_log2, True) >> 26) != 0x25:
        raise RuntimeError("[FATAL] IOFence log call sites are not BL instructions")
    ctx.edit_u32(rec, fence_log1, kc.u32(fence_log1, True), NOP, "NOP blockingWait timeout IOLog")
    ctx.edit_u32(rec, fence_log2, kc.u32(fence_log2, True), NOP, "NOP addFence dumpFences")

    return accel_info


# ==============================================================================
# NHOM 5 — MULTITOUCH SLEEP/WAKE (P31_TOUCH: DISABLEPOWERFORUILOCK)
# ==============================================================================
G5_TITLE = "Nhóm 5 — Multitouch Sleep/Wake (p31_touch)"


def patch_g5_multitouch(ctx: PatchContext) -> None:
    kc = ctx.n56

    mt_start_hook = ctx.find_by_ref_template(
        ctx.n69, 0xFFFFFFF0065B378C, "AppleMultitouchSPI::start_hook", owner_substr="AppleMultitouchSPI"
    )
    mt_bootload_hook = ctx.find_by_ref_template(
        ctx.n69, 0xFFFFFFF0065B4994, "AppleMultitouchSPI::bootload_hook", owner_substr="AppleMultitouchSPI"
    )

    # Trich xuat dong GOT slot cua kOSBooleanTrue ngay tu mau setProperty(..., *kOSBooleanTrue) tai mt_start_hook - 0x34c
    bool_site = mt_start_hook - 0x34C
    if kc.u32(bool_site, True) != 0xF9400268 or kc.u32(bool_site + 4, True) != 0xF9406108:
        raise RuntimeError("[FATAL] AppleMultitouchSPI setProperty(kOSBooleanTrue) donor site mismatch")
    w_adrp = kc.u32(bool_site + 8, True)
    w_ldr = kc.u32(bool_site + 12, True)
    if (w_adrp & 0x9F00001F) != 0x90000009 or (w_ldr & 0xFFC003FF) != 0xF9400129:
        raise RuntimeError("[FATAL] AppleMultitouchSPI kOSBooleanTrue GOT ADRP+LDR encoding mismatch")
    imm_pg = sign_extend((((w_adrp >> 5) & 0x7FFFF) << 2) | ((w_adrp >> 29) & 3), 21) << 12
    got_bool_va = ((bool_site + 8) & ~0xFFF) + imm_pg + (((w_ldr >> 10) & 0xFFF) << 3)
    bool_sym_ptr = kc.u64(got_bool_va, True)
    if kc.seg_of_va(bool_sym_ptr) != "__DATA_CONST":
        raise RuntimeError(f"[FATAL] kOSBooleanTrue GOT @ {got_bool_va:#x} -> {bool_sym_ptr:#x} not in __DATA_CONST")

    # Giai ma page goc cua lenh ADRP x4 bi thay the tai mt_bootload_hook (0xfffffff006120000 tren n56!)
    w_boot_orig = kc.u32(mt_bootload_hook, True)
    if (w_boot_orig & 0x9F00001F) != 0x90000004:
        raise RuntimeError(f"[FATAL] Expected ADRP x4 at mt_bootload_hook, got {w_boot_orig:#010x}")
    boot_str_page = (mt_bootload_hook & ~0xFFF) + (
        sign_extend((((w_boot_orig >> 5) & 0x7FFFF) << 2) | ((w_boot_orig >> 29) & 3), 21) << 12
    )

    # Dinh vi _IOLog trong __TEXT_EXEC de BL truc tiep tu TOUCH_BOOTLOG_CAVE
    iolog_va = ctx.find_by_ref_template(ctx.n69, 0xFFFFFFF0070B6D3C, "_IOLog")

    key_words = str_to_words(b"DisablePowerForUILock")
    log_words = str_to_words(b"AppleMultitouchN1SPI: bootloaded\n")
    start_cave = ctx.caves.alloc("__PLK_TEXT_EXEC", 12, "p31_touch_start_cave")
    boot_cave = ctx.caves.alloc("__PLK_TEXT_EXEC", 6, "p31_touch_bootlog_cave")
    key_cave = ctx.caves.alloc("__PLK_TEXT_EXEC", len(key_words), "p31_touch_key_str")
    log_cave = ctx.caves.alloc("__PLK_TEXT_EXEC", len(log_words), "p31_touch_log_str")

    start_words = asm_cave(
        start_cave,
        """
            ldr  x8, [x19]
            ldr  x8, [x8, #0xc0]
            .inst ADRP_BOOL
            .inst LDR_BOOL
            ldr  x9, [x9]
            ldr  x2, [x9]
            .inst ADR_KEY
            mov  x0, x19
            blr  x8
            ldr  x8, [x19]
            .inst BACK
        """,
        {
            "ADRP_BOOL": lambda pc: enc_adrp(pc, got_bool_va, 9),
            "LDR_BOOL": lambda _pc: enc_ldr_u64(9, 9, got_bool_va & 0xFFF),
            "ADR_KEY": lambda pc: enc_adr(pc, key_cave, 1),
            "BACK": lambda pc: enc_b(pc, mt_start_hook + 4),
        },
    )
    boot_words = asm_cave(
        boot_cave,
        """
            .inst ADR_LOG
            .inst BL_IOLOG
            .inst ADRP_ORIG
            .inst BACK
        """,
        {
            "ADR_LOG": lambda pc: enc_adr(pc, log_cave, 0),
            "BL_IOLOG": lambda pc: enc_bl(pc, iolog_va),
            "ADRP_ORIG": lambda pc: enc_adrp(pc, boot_str_page, 4),
            "BACK": lambda pc: enc_b(pc, mt_bootload_hook + 4),
        },
    )

    rec = ctx.begin_patch(
        "p31_multitouch_sleep_wake", 5, G5_TITLE, "Skeuse p31_touch", mt_start_hook,
        "Gắn DisablePowerForUILock=true lên AppleMultitouchSPI (màn 5.5\" N56AP) để không chết cảm ứng sau khi khóa/mở màn hình"
    )
    ctx.write_cave(rec, key_cave, key_words, "TOUCH_KEY_STR", is_inline_data=True)
    ctx.write_cave(rec, log_cave, log_words, "TOUCH_LOG_STR", is_inline_data=True)
    ctx.write_cave(rec, start_cave, start_words, "TOUCH_START_CAVE")
    ctx.write_cave(rec, boot_cave, boot_words, "TOUCH_BOOTLOG_CAVE")
    ctx.edit_u32(rec, mt_start_hook, 0xF9400268, enc_b(mt_start_hook, start_cave), "start -> TOUCH_START_CAVE")
    ctx.edit_u32(rec, mt_bootload_hook, w_boot_orig, enc_b(mt_bootload_hook, boot_cave), "bootload -> TOUCH_BOOTLOG_CAVE")


# ==============================================================================
# NHOM 6 — CAMERA ISP / SCALER (P29, CO LAP QUA --with-camera / PROFILE FULL)
# ==============================================================================
G6_TITLE = "Nhóm 6 — Camera ISP & Scaler (p29, --with-camera)"


def patch_g6_camera_p29(ctx: PatchContext, accel_info: dict) -> None:
    if not accel_info:
        raise RuntimeError("[FATAL] Nhom 6 (p29 Camera) yeu cau p28_iosurf_accel cua Nhom 4 da duoc bat!")
    kc = ctx.n56
    sys.path.insert(0, str(ROOT_DIR / "repos" / "n0ir"))
    from n0ir.kernel import _camera as cam  # noqa: E402

    row1_va = accel_info["row1_va"]
    transfer_fn = accel_info["transfer_fn"]
    user_xform_fn = accel_info["user_xform_fn"]
    set_filter_fn = accel_info["set_filter_fn"]

    if kc.u32(transfer_fn, True) != 0x52BC0000 or kc.u32(set_filter_fn, True) != 0xA9BD57F6:
        raise RuntimeError("[FATAL] p29 Camera transfer/set_filter entry prologue mismatch")

    p29_spec = cam.ACCEL[cam.SEL4 :]  # 35 words: sel=4 dispatcher (10w) + sel=0 TransferSurface (25w)
    p29_cave = ctx.caves.alloc("__PLK_TEXT_EXEC", len(p29_spec), "p29_camera_scaler_cave")
    targets = {
        "user_transform": user_xform_fn,
        "set_filter+4": set_filter_fn + 4,
    }
    p29_words = [
        w if isinstance(w, int) else (enc_b if w[0] == "b" else enc_bl)(p29_cave + 4 * i, targets[w[1]])
        for i, w in enumerate(p29_spec)
    ]
    sel0_entry_va = p29_cave + 4 * (cam.SEL0 - cam.SEL4)

    rec = ctx.begin_patch(
        "p29_camera_iosurf_accel", 6, G6_TITLE, "n0ir + Skeuse p29", set_filter_fn,
        "Ánh xạ IOSurfaceAccelerator sel=4 (0x68 BlitSurface) & sel=0 (0x38 TransferSurface) cho Camera Preview (OIS tách biệt ở userland H6ISP/AppleOscar)"
    )
    ctx.write_cave(rec, p29_cave, p29_words, "p29_camera_scaler_cave")
    ctx.edit_u32(rec, row1_va + 0x90 + 0x20, 0x20, 0xFFFFFFFF, "sMethods[4].count0 0x20 -> var")
    ctx.edit_u32(rec, set_filter_fn, 0xA9BD57F6, enc_b(set_filter_fn, p29_cave), "sel=4 user_set_filter -> p29_cave")
    ctx.edit_u32(rec, transfer_fn, 0x52BC0000, enc_b(transfer_fn, sel0_entry_va), "sel=0 transfer_stub -> p29_sel0")


# ==============================================================================
# DONG GOI IMG4 COMPLZSS + 28,672 B TRAILER CHUAN A8 & XUAT METADATA
# ==============================================================================
def build_complzss_a8(kernel_raw: bytes, trailer: bytes) -> bytes:
    """Dong goi complzss dung chuan Apple A8: Adler32 & dlen chi tinh tren Mach-O, trailer nam sau stream."""
    stream = lzss.compress(kernel_raw)
    hdr = bytearray(b"complzss")
    hdr += struct.pack(
        ">IIII",
        zlib.adler32(kernel_raw) & 0xFFFFFFFF,
        len(kernel_raw),
        len(stream),
        1,
    )
    hdr += bytes(0x180 - len(hdr))
    return bytes(hdr) + stream + trailer


def pack_kernel_img4(
    patched_raw: bytes,
    trailer: bytes,
    im4p_desc: str,
    im4m_path: Path,
    out_im4p: Path,
    out_img4: Path,
    img4_bin: str | None,
) -> dict:
    assert_not_n66("out_img4", str(out_img4))
    complzss_payload = build_complzss_a8(patched_raw, trailer)
    im4p_obj = pyimg4.IM4P(fourcc="rkrn", description=im4p_desc, payload=complzss_payload)
    im4m_obj = pyimg4.IM4M(im4m_path.read_bytes())
    out_im4p.parent.mkdir(parents=True, exist_ok=True)
    out_img4.parent.mkdir(parents=True, exist_ok=True)
    out_im4p.write_bytes(im4p_obj.output())

    py_img4_bytes = pyimg4.IMG4(im4p=im4p_obj, im4m=im4m_obj).output()
    if img4_bin:
        subprocess.run(
            [img4_bin, "-i", str(out_im4p), "-o", str(out_img4), "-M", str(im4m_path), "-T", "rkrn"],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        blob = out_img4.read_bytes()
        if blob != py_img4_bytes:
            raise RuntimeError(f"Cross-check IMG4 mismatch between img4 CLI and pyimg4 on {out_img4}")
    else:
        out_img4.write_bytes(py_img4_bytes)
        blob = py_img4_bytes

    parsed = pyimg4.IMG4(blob)
    if parsed.im4p.fourcc != "rkrn" or parsed.im4m is None or parsed.im4m.chip_id != 0x7000:
        raise RuntimeError(f"IMG4 sanity check failed for {out_img4}")
    return {
        "img4_path": str(out_img4.relative_to(ROOT_DIR)),
        "img4_size": len(blob),
        "img4_sha256": hashlib.sha256(blob).hexdigest(),
    }


def build_profile(
    profile: str,
    with_camera: bool,
    stock_bytes: bytes,
    trailer_bytes: bytes,
    im4p_desc: str,
    n102_kc: RawKernel,
    n69_kc: RawKernel,
    kext_ranges: list[tuple[int, int, str]],
    img4_bin: str | None,
) -> dict:
    is_full = profile == "full"
    enable_cam = is_full or with_camera

    print(f"\n=== [Pha 2.2] Building N56AP Kernel Profile: {profile.upper()} (with_camera={enable_cam}) ===")
    n56_kc = RawKernel(stock_bytes, f"n56_{profile}")
    ctx = PatchContext(n56_kc, n102_kc, n69_kc, kext_ranges)

    hw4k_info = verify_a8_4k_hwpagesize(ctx)
    patch_g1_core_32bit_4k(ctx, include_wlan=is_full)
    patch_g2_nosep(ctx)
    patch_g3_amfi_sandbox_p30(ctx)
    accel_info = patch_g4_display_gpu(ctx, extended=(is_full or enable_cam))
    if is_full:
        patch_g5_multitouch(ctx)
    if enable_cam:
        patch_g6_camera_p29(ctx, accel_info)

    patched_bytes = bytes(n56_kc.buf)
    WORK_KERNEL_DIR.mkdir(parents=True, exist_ok=True)
    raw_out = WORK_KERNEL_DIR / f"kernelcache.n56.{profile}.patched.raw"
    im4p_out = WORK_KERNEL_DIR / f"kernelcache.n56.{profile}.im4p"
    img4_out = OUT_BOOT_DIR / f"kernelcache.n56.{profile}.img4"
    meta_out = WORK_KERNEL_DIR / f"patch_log_{profile}.json"

    raw_out.write_bytes(patched_bytes)
    img4_info = pack_kernel_img4(
        patched_bytes, trailer_bytes, im4p_desc, IM4M_PATH, im4p_out, img4_out, img4_bin
    )

    total_edits = sum(len(p.edits) for p in ctx.patches)
    meta = {
        "profile": profile,
        "with_camera": enable_cam,
        "target_device": "iPhone7,1",
        "target_board": "N56AP",
        "soc": "Apple A8 (T7000 / CPID 0x7000 / BDID 0x04)",
        "stock_raw_sha256": hashlib.sha256(stock_bytes).hexdigest(),
        "patched_raw_path": str(raw_out.relative_to(ROOT_DIR)),
        "patched_raw_size": len(patched_bytes),
        "patched_raw_sha256": hashlib.sha256(patched_bytes).hexdigest(),
        **img4_info,
        "hw_4k_page_verification": hw4k_info,
        "ois_camera_isolation_note": (
            "p29 va tren AppleM2ScalerCSCDriver (IOSurfaceAccelerator sel=4 & sel=0) khong dung vao thanh ghi OIS; "
            "khac biet OIS cua iPhone 6 Plus nam o userland H6ISP.mediacapture & AppleOscar gyro loop, da duoc co lap "
            "qua co --with-camera (chi bat mac dinh trong ban full)."
        ),
        "patch_count": len(ctx.patches),
        "total_word_edits": total_edits,
        "inline_data_ranges": ctx.inline_data_ranges,
        "patches": [
            {
                "name": p.name,
                "group": p.group,
                "group_title": p.group_title,
                "source": p.source,
                "kext": p.kext,
                "anchor_va": f"{p.anchor_va:#018x}",
                "anchor_fo": p.anchor_fo,
                "context_score": p.context_score,
                "description": p.description,
                "edit_count": len(p.edits),
                "edits": [
                    {
                        "va": f"{e.va:#018x}",
                        "fileoff": e.fileoff,
                        "old_word": f"{e.old_word:#010x}",
                        "new_word": f"{e.new_word:#010x}",
                        "old_asm": e.old_asm,
                        "new_asm": e.new_asm,
                        "is_cave": e.is_cave,
                        "is_inline_data": e.is_inline_data,
                        "note": e.note,
                    }
                    for e in p.edits
                ],
            }
            for p in ctx.patches
        ],
    }
    meta_out.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"  [OK] {profile}: {len(ctx.patches)} patches ({total_edits} word edits) -> "
        f"{img4_out.relative_to(ROOT_DIR)} ({img4_info['img4_size']:,} B, sha256={img4_info['img4_sha256'][:16]}...)"
    )
    return meta


def main() -> int:
    ap = argparse.ArgumentParser(description="Modular N56AP XNU 10.2.1 kernel patcher (minimal & full profiles)")
    ap.add_argument("--profile", choices=("minimal", "full", "both"), default="both")
    ap.add_argument("--with-camera", action="store_true", help="Bat Nhom 6 (p29 Camera ISP scaler) ngay ca tren minimal")
    args = ap.parse_args()

    for req in (ORIG_RAW, ORIG_EXTRA, ORIG_IM4P, REF_N102_RAW, REF_N69_RAW, IM4M_PATH):
        assert_not_n66(req.name, str(req))
        if not req.is_file():
            raise FileNotFoundError(f"Thieu file bat buoc: {req}")

    img4_bin = find_tool_optional("img4")
    stock_bytes = ORIG_RAW.read_bytes()
    trailer_bytes = ORIG_EXTRA.read_bytes()
    if len(trailer_bytes) != 28672:
        raise RuntimeError(f"A8 extra trailer phai dung 28,672 B, nhung nhan duoc {len(trailer_bytes)} B")
    stock_im4p = pyimg4.IM4P(ORIG_IM4P.read_bytes())
    im4p_desc = stock_im4p.description or "KernelCacheBuilder-1162.30.1"

    n102_kc = RawKernel(REF_N102_RAW.read_bytes(), "n102_ref")
    n69_kc = RawKernel(REF_N69_RAW.read_bytes(), "n69_ref")
    kext_ranges = load_kext_ranges()

    profiles = ("minimal", "full") if args.profile == "both" else (args.profile,)
    for prof in profiles:
        build_profile(
            prof,
            args.with_camera,
            stock_bytes,
            trailer_bytes,
            im4p_desc,
            n102_kc,
            n69_kc,
            kext_ranges,
            img4_bin,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
