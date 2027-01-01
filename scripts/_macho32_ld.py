#!/usr/bin/env python3
"""
scripts/_macho32_ld.py
Trinh lien ket Mach-O 32-bit (armv7 / armv7s, iOS 6.0+) & SDK Overlay thuan Python cho Linux Mint x86_64:
- Khong phu thuoc macOS xcrun/ld/codesign, Theos, cmake hay uuid-dev.
- Nhan cac file object (.o) bien dich boi `clang -target armv7s-apple-ios6.0 -marm -c` va cac file .tbd,
  giai quyet toan bo symbol (strong / tentative COMMON / .tbd dylib / dynamic_lookup),
  xu ly day du relocation ARM32 (ARM_RELOC_VANILLA, ARM_RELOC_BR24 + PIC __picsymbolstub4,
  ARM_RELOC_HALF_SECTDIFF + PAIR, ARM_RELOC_SECTDIFF/LOCAL_SECTDIFF + PAIR) va __nl_symbol_ptr indirect slots.
- Sinh day du Mach-O 32-bit `MH_DYLIB` hoac `MH_EXECUTE` (kem `_start` CRT + `LC_UNIXTHREAD`,
  `LC_DYLD_INFO_ONLY` rebase/bind/export trie, `LC_SYMTAB`/`LC_DYSYMTAB`, `LC_VERSION_MIN_IPHONEOS` 6.0,
  `S_INTERPOSING` cho `__DATA,__interpose`, `__LINKEDIT` can chinh 16KB/4KB va `strtab` nam cuoi file cho `ldid -S`).
"""
from __future__ import annotations

import os
import re
import struct
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

MH_MAGIC = 0xFEEDFACE
CPU_TYPE_ARM = 12
CPU_SUBTYPE_ARM_V7 = 9
CPU_SUBTYPE_ARM_V7S = 11

MH_EXECUTE = 2
MH_DYLIB = 6
MH_BUNDLE = 8

MH_NOUNDEFS = 0x1
MH_DYLDLINK = 0x4
MH_BINDATLOAD = 0x8
MH_TWOLEVEL = 0x80
MH_NO_REEXPORTED_DYLIBS = 0x100000

LC_SEGMENT = 0x1
LC_SYMTAB = 0x2
LC_UNIXTHREAD = 0x5
LC_DYSYMTAB = 0xB
LC_LOAD_DYLIB = 0xC
LC_ID_DYLIB = 0xD
LC_LOAD_DYLINKER = 0xE
LC_REEXPORT_DYLIB = 0x8000001F
LC_DYLD_INFO_ONLY = 0x80000022
LC_VERSION_MIN_IPHONEOS = 0x25

S_REGULAR = 0x0
S_ZEROFILL = 0x1
S_CSTRING_LITERALS = 0x2
S_4BYTE_LITERALS = 0x3
S_8BYTE_LITERALS = 0x4
S_LITERAL_POINTERS = 0x5
S_NON_LAZY_SYMBOL_POINTERS = 0x6
S_MOD_INIT_FUNC_POINTERS = 0x9
S_INTERPOSING = 0xD
S_16BYTE_LITERALS = 0xE

S_ATTR_PURE_INSTRUCTIONS = 0x80000000
S_ATTR_SOME_INSTRUCTIONS = 0x00000400
S_ATTR_NO_DEAD_STRIP = 0x10000000

INDIRECT_SYMBOL_LOCAL = 0x80000000


def align_up(val: int, align: int) -> int:
    return (val + align - 1) & ~(align - 1)


def encode_uleb(v: int) -> bytes:
    out = bytearray()
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            b |= 0x80
        out.append(b)
        if not v:
            break
    return bytes(out)


def encode_sleb(v: int) -> bytes:
    out = bytearray()
    more = True
    while more:
        b = v & 0x7F
        v >>= 7
        if (v == 0 and (b & 0x40) == 0) or (v == -1 and (b & 0x40) != 0):
            more = False
        else:
            b |= 0x80
        out.append(b)
    return bytes(out)


@dataclass
class TbdLibrary:
    install_name: str
    symbols: set[str]
    compat_ver: int = 0x00010000
    current_ver: int = 0x00010000


def parse_tbd(path: Path) -> TbdLibrary:
    txt = path.read_text(encoding="utf-8", errors="replace")
    m_name = re.search(r"install-name:\s*['\"]?([^'\"\s\n]+)['\"]?", txt)
    if not m_name:
        raise RuntimeError(f"Khong tim thay install-name trong TBD: {path}")
    install_name = m_name.group(1).strip()
    syms: set[str] = set()
    for m_list in re.finditer(r"(?:symbols|objc-classes|re-exports):\s*\[([^\]]*)\]", txt, re.S):
        for tok in re.split(r"[,\s]+", m_list.group(1)):
            tok = tok.strip().strip("'\"")
            if tok:
                syms.add(tok)
    # Ho tro dinh dang YAML danh sach `- _sym` neu co
    for m_dash in re.finditer(r"^\s*-\s+(_[A-Za-z0-9_$.]+)\s*$", txt, re.M):
        syms.add(m_dash.group(1))
    return TbdLibrary(install_name=install_name, symbols=syms)


@dataclass
class ObjSection:
    idx1: int
    segname: str
    sectname: str
    addr: int
    size: int
    align_pow: int
    flags: int
    reserved1: int
    data: bytes
    relocs: list[tuple[int, int]]
    out_seg: str = ""
    out_sect: str = ""
    out_va: int = 0


@dataclass
class ObjSymbol:
    name: str
    n_type: int
    n_sect: int
    n_desc: int
    n_value: int


@dataclass
class ObjFile:
    path: str
    sections: list[ObjSection]
    symbols: list[ObjSymbol]
    indirect_syms: list[int]

    def find_section_for_old_addr(self, old_addr: int) -> ObjSection:
        for s in self.sections:
            if s.addr <= old_addr < s.addr + max(s.size, 1):
                return s
        for s in self.sections:
            if s.addr == old_addr:
                return s
        raise RuntimeError(f"{self.path}: khong tim thay section chua old_addr=0x{old_addr:x}")


def parse_macho32_object(path: Path) -> ObjFile:
    b = path.read_bytes()
    magic, cputype, _sub, filetype, ncmds, _szcmds, _flags = struct.unpack_from("<7I", b, 0)
    if magic != MH_MAGIC or cputype != CPU_TYPE_ARM or filetype != 1:
        raise RuntimeError(f"{path} khong phai ARM32 MH_OBJECT (magic=0x{magic:x}, type={filetype})")

    sections: list[ObjSection] = []
    symoff = nsyms = stroff = indoff = nind = 0
    o = 28
    for _ in range(ncmds):
        cmd, sz = struct.unpack_from("<II", b, o)
        if cmd == LC_SEGMENT:
            nsects = struct.unpack_from("<I", b, o + 48)[0]
            for j in range(nsects):
                so = o + 56 + j * 68
                sn = b[so : so + 16].split(b"\0", 1)[0].decode("latin1")
                gn = b[so + 16 : so + 32].split(b"\0", 1)[0].decode("latin1")
                saddr, ssz, sfo, saln, ro, nr, fl, r1, _r2 = struct.unpack_from("<9I", b, so + 32)
                stype = fl & 0xFF
                sdata = b"\x00" * ssz if stype == S_ZEROFILL else b[sfo : sfo + ssz]
                rels = [struct.unpack_from("<II", b, ro + k * 8) for k in range(nr)]
                sections.append(
                    ObjSection(
                        idx1=len(sections) + 1,
                        segname=gn,
                        sectname=sn,
                        addr=saddr,
                        size=ssz,
                        align_pow=min(max(saln, 0), 12),
                        flags=fl,
                        reserved1=r1,
                        data=sdata,
                        relocs=rels,
                    )
                )
        elif cmd == LC_SYMTAB:
            symoff, nsyms, stroff, _ = struct.unpack_from("<4I", b, o + 8)
        elif cmd == LC_DYSYMTAB:
            dy = struct.unpack_from("<18I", b, o + 8)
            indoff, nind = dy[12], dy[13]
        o += sz

    symbols: list[ObjSymbol] = []
    for i in range(nsyms):
        sx, st, ss, sd, sv = struct.unpack_from("<IBBHI", b, symoff + i * 12)
        end = b.index(0, stroff + sx)
        nm = b[stroff + sx : end].decode("latin1")
        symbols.append(ObjSymbol(name=nm, n_type=st, n_sect=ss, n_desc=sd, n_value=sv))

    indirect = list(struct.unpack_from(f"<{nind}I", b, indoff)) if nind else []
    return ObjFile(path=str(path), sections=sections, symbols=symbols, indirect_syms=indirect)


def build_export_trie(exports: list[tuple[str, int]]) -> bytes:
    """Tao prefix trie chuẩn Mach-O LC_DYLD_INFO_ONLY cho danh sach (sym_name, offset_from_image_base)."""
    if not exports:
        return b""

    @dataclass
    class Node:
        terminal_off: int | None = None
        edges: list[tuple[str, "Node"]] = field(default_factory=list)
        out_pos: int = 0

    root = Node()
    for name, off in sorted(exports):
        cur = root
        rem = name
        while rem:
            for idx, (lbl, child) in enumerate(cur.edges):
                common = 0
                while common < len(lbl) and common < len(rem) and lbl[common] == rem[common]:
                    common += 1
                if common > 0:
                    if common == len(lbl):
                        cur = child
                        rem = rem[common:]
                    else:
                        mid = Node(edges=[(lbl[common:], child)])
                        cur.edges[idx] = (lbl[:common], mid)
                        cur = mid
                        rem = rem[common:]
                    break
            else:
                nxt = Node()
                cur.edges.append((rem, nxt))
                cur = nxt
                rem = ""
        cur.terminal_off = off

    # Topological order (BFS) va fixpoint tinh offset ULEB128
    nodes: list[Node] = []
    q = [root]
    while q:
        n = q.pop(0)
        nodes.append(n)
        for _, ch in n.edges:
            q.append(ch)

    def serialize_node(n: Node) -> bytes:
        term = bytearray()
        if n.terminal_off is not None:
            term.extend(encode_uleb(0))  # EXPORT_SYMBOL_FLAGS_KIND_REGULAR
            term.extend(encode_uleb(n.terminal_off))
        body = bytearray()
        body.extend(encode_uleb(len(term)))
        body.extend(term)
        body.append(len(n.edges))
        for lbl, ch in n.edges:
            body.extend(lbl.encode("latin1") + b"\x00")
            body.extend(encode_uleb(ch.out_pos))
        return bytes(body)

    for _ in range(12):
        changed = False
        pos = 0
        for n in nodes:
            if n.out_pos != pos:
                n.out_pos = pos
                changed = True
            pos += len(serialize_node(n))
        if not changed:
            break

    blob = bytearray()
    for n in nodes:
        assert len(blob) == n.out_pos
        blob.extend(serialize_node(n))
    return bytes(blob)


@dataclass
class MergedSection:
    segname: str
    sectname: str
    flags: int
    align_pow: int = 2
    va: int = 0
    fo: int = 0
    reserved1: int = 0
    reserved2: int = 0
    buf: bytearray = field(default_factory=bytearray)
    zerofill_size: int = 0

    @property
    def is_zerofill(self) -> bool:
        return (self.flags & 0xFF) == S_ZEROFILL

    @property
    def size(self) -> int:
        return self.zerofill_size if self.is_zerofill else len(self.buf)


TEXT_ORDER = [
    "__text",
    "__picsymbolstub4",
    "__const",
    "__cstring",
    "__ustring",
    "__literal4",
    "__literal8",
    "__literal16",
    "__objc_methname",
    "__objc_classname",
    "__objc_methtype",
]

DATA_ORDER = [
    "__nl_symbol_ptr",
    "__mod_init_func",
    "__interpose",
    "__cfstring",
    "__objc_classlist",
    "__objc_nlclslist",
    "__objc_catlist",
    "__objc_nlcatlist",
    "__objc_protolist",
    "__objc_imageinfo",
    "__objc_const",
    "__objc_selrefs",
    "__objc_classrefs",
    "__objc_superrefs",
    "__objc_ivar",
    "__objc_data",
    "__const",
    "__data",
    "__bss",
    "__common",
]


def link_macho32(
    obj_paths: Iterable[Path],
    out_path: Path,
    *,
    is_dylib: bool,
    is_bundle: bool = False,
    install_name: str = "",
    tbd_paths: Iterable[Path] = (),
    reexport_dylibs: Iterable[str] = (),
    exported_symbols: Iterable[str] | None = None,
    dynamic_lookup: bool = False,
    cpusubtype: int = CPU_SUBTYPE_ARM_V7S,
    compat_ver: int = 0x00010000,
    current_ver: int = 0x00010000,
    ldid_bin: str | None = None,
    entitlements_path: Path | None = None,
) -> None:
    objs = [parse_macho32_object(Path(p)) for p in obj_paths]
    tbds = [parse_tbd(Path(p)) for p in tbd_paths]
    reexports = list(reexport_dylibs)
    export_whitelist = set(exported_symbols) if exported_symbols is not None else None

    # 1. Thu thap global definitions & COMMON tentative symbols
    global_defs: dict[str, tuple[ObjFile, ObjSection, int]] = {}  # name -> (obj, sect, offset_in_sect)
    commons: dict[str, tuple[int, int]] = {}  # name -> (max_size, max_align_pow)

    for obj in objs:
        for sym in obj.symbols:
            n_ext = sym.n_type & 0x01
            n_type_kind = sym.n_type & 0x0E
            if not n_ext:
                continue
            if n_type_kind == 0x0E:  # N_SECT
                sec = obj.sections[sym.n_sect - 1]
                off_in_sec = sym.n_value - sec.addr
                if sym.name in global_defs:
                    raise RuntimeError(f"Duplicate symbol {sym.name} in {obj.path}")
                global_defs[sym.name] = (obj, sec, off_in_sec)
            elif n_type_kind == 0x00 and sym.n_sect == 0 and sym.n_value > 0:
                # Tentative COMMON definition
                al_pow = (sym.n_desc >> 8) & 0x0F
                if al_pow == 0:
                    al_pow = 2 if sym.n_value >= 4 else 0
                prev_sz, prev_al = commons.get(sym.name, (0, 0))
                commons[sym.name] = (max(prev_sz, sym.n_value), max(prev_al, al_pow))

    for nm in list(commons.keys()):
        if nm in global_defs:
            del commons[nm]

    # 2. Quet tat ca undefined external symbols & xac dinh external call stubs / GOT slots can tao
    undef_Data_or_Call: set[str] = set()
    ext_branch_syms: list[str] = []
    ext_branch_set: set[str] = set()

    is_shared = is_dylib or is_bundle
    if not is_shared:
        # Executable CRT _start goi _main va _exit
        if "_main" not in global_defs:
            raise RuntimeError("Executable thieu ham _main!")
        undef_Data_or_Call.add("_exit")
        ext_branch_syms.append("_exit")
        ext_branch_set.add("_exit")

    for obj in objs:
        # Kiem tra __nl_symbol_ptr indirect slots
        for sec in obj.sections:
            if (sec.flags & 0xFF) == S_NON_LAZY_SYMBOL_POINTERS:
                nslots = sec.size // 4
                for j in range(nslots):
                    sym_idx = obj.indirect_syms[sec.reserved1 + j]
                    if sym_idx & 0xC0000000:
                        continue
                    sym = obj.symbols[sym_idx]
                    if sym.name not in global_defs and sym.name not in commons:
                        undef_Data_or_Call.add(sym.name)
        # Kiem tra relocations
        for sec in obj.sections:
            for ra, ri in sec.relocs:
                if ra & 0x80000000:
                    continue
                ext = (ri >> 27) & 1
                rtype = (ri >> 28) & 0xF
                if not ext:
                    continue
                sym = obj.symbols[ri & 0xFFFFFF]
                if sym.name in global_defs or sym.name in commons:
                    continue
                if (sym.n_type & 0x0E) == 0x0E:
                    continue  # local static symbol with ext=0/1 inside same obj
                undef_Data_or_Call.add(sym.name)
                if rtype == 5 and sym.name not in ext_branch_set:  # ARM_RELOC_BR24
                    ext_branch_set.add(sym.name)
                    ext_branch_syms.append(sym.name)

    # 3. Anh xa moi undefined symbol sang TBD dylib (1-based dylib ordinal, hoac -2 cho dynamic_lookup)
    # Luon giu cac TBD khong co symbol (pure LC_LOAD_DYLIB) va cac reexport dylibs
    loaded_dylibs: list[tuple[str, bool, int, int]] = []  # (install_name, is_reexport, compat, cur)
    dylib_ord_by_name: dict[str, int] = {}

    def ensure_dylib(name: str, is_reexp: bool = False, cver: int = 0x00010000, curver: int = 0x00010000) -> int:
        if name not in dylib_ord_by_name:
            loaded_dylibs.append((name, is_reexp, cver, curver))
            dylib_ord_by_name[name] = len(loaded_dylibs)
        return dylib_ord_by_name[name]

    for rx in reexports:
        ensure_dylib(rx, is_reexp=True)

    # Neu tbd khong liet ke symbol nao (vi du write_tbd khong co exports), luon link LC_LOAD_DYLIB
    for tbd in tbds:
        if not tbd.symbols and tbd.install_name not in dylib_ord_by_name:
            ensure_dylib(tbd.install_name, False, tbd.compat_ver, tbd.current_ver)

    # Luon dam bao libSystem.B.dylib co mat neu co trong tbds
    for tbd in tbds:
        if tbd.install_name == "/usr/lib/libSystem.B.dylib":
            ensure_dylib(tbd.install_name, False, tbd.compat_ver, tbd.current_ver)

    undef_ordinal: dict[str, int] = {}
    for sym_name in sorted(undef_Data_or_Call):
        matched_ord: int | None = None
        for tbd in tbds:
            if sym_name in tbd.symbols:
                matched_ord = ensure_dylib(tbd.install_name, False, tbd.compat_ver, tbd.current_ver)
                break
        if matched_ord is None:
            if dynamic_lookup:
                matched_ord = -2  # BIND_SPECIAL_DYLIB_FLAT_LOOKUP
            else:
                raise RuntimeError(f"Undefined symbol '{sym_name}' khong tim thay trong bat ky .tbd nao -> {out_path.name}")
        undef_ordinal[sym_name] = matched_ord

    # 4. Gom & sap xep cac MergedSection trong __TEXT va __DATA
    merged_map: dict[tuple[str, str], MergedSection] = {}

    def get_merged(seg: str, sect: str, flags: int, align_pow: int) -> MergedSection:
        if seg == "__DATA_CONST":
            seg = "__DATA"
        if seg == "__DATA" and sect == "__interpose":
            flags = (flags & ~0xFF) | S_INTERPOSING
        if seg == "__DATA" and sect in ("__objc_classlist", "__objc_nlclslist", "__objc_catlist", "__objc_nlcatlist"):
            flags |= S_ATTR_NO_DEAD_STRIP
        key = (seg, sect)
        if key not in merged_map:
            merged_map[key] = MergedSection(segname=seg, sectname=sect, flags=flags, align_pow=align_pow)
        else:
            m = merged_map[key]
            m.align_pow = max(m.align_pow, align_pow)
            m.flags |= flags & ~0xFF
        return merged_map[key]

    # Neu la MH_EXECUTE: dat CRT `_start` (44 bytes = 11 lenh ARM32) o dau __TEXT,__text!
    crt_start_exists = not is_shared
    if crt_start_exists:
        m_text = get_merged("__TEXT", "__text", S_REGULAR | S_ATTR_PURE_INSTRUCTIONS | S_ATTR_SOME_INSTRUCTIONS, 2)
        # 11 ARM32 instructions (44 bytes):
        #   e59d0000  ldr r0, [sp]
        #   e28d1004  add r1, sp, #4
        #   e2802001  add r2, r0, #1
        #   e0812102  add r2, r1, r2, lsl #2
        #   e1a03002  mov r3, r2
        # 1:e493c004  ldr ip, [r3], #4
        #   e35c0000  cmp ip, #0
        #   1afffffc  bne 1b
        #   e3cdd007  bic sp, sp, #7
        #   ebfffffe  bl _main   (patched later @ offset 36)
        #   ebfffffe  bl _exit   (patched later @ offset 40)
        m_text.buf.extend(
            struct.pack(
                "<11I",
                0xE59D0000,
                0xE28D1004,
                0xE2802001,
                0xE0812102,
                0xE1A03002,
                0xE493C004,
                0xE35C0000,
                0x1AFFFFFC,
                0xE3CDD007,
                0xEBFFFFFE,
                0xEBFFFFFE,
            )
        )

    # Ghi cac ObjSection vao MergedSection (luu offset cua tung ObjSection de tinh out_va sau)
    sec_placement: list[tuple[ObjSection, MergedSection, int]] = []
    for obj in objs:
        for sec in obj.sections:
            out_seg = "__DATA" if sec.segname == "__DATA_CONST" else sec.segname
            m = get_merged(out_seg, sec.sectname, sec.flags, sec.align_pow)
            al = 1 << sec.align_pow
            if m.is_zerofill:
                off = align_up(m.zerofill_size, al)
                m.zerofill_size = off + sec.size
            else:
                pad = align_up(len(m.buf), al) - len(m.buf)
                if pad:
                    m.buf.extend(b"\x00" * pad)
                off = len(m.buf)
                m.buf.extend(sec.data)
            sec.out_seg = m.segname
            sec.out_sect = m.sectname
            sec_placement.append((sec, m, off))

    # Cap phat COMMON tentative symbols vao __DATA,__common
    common_offsets: dict[str, tuple[MergedSection, int]] = {}
    if commons:
        m_comm = get_merged("__DATA", "__common", S_ZEROFILL, 2)
        for nm in sorted(commons):
            sz, al_pow = commons[nm]
            m_comm.align_pow = max(m_comm.align_pow, al_pow)
            off = align_up(m_comm.zerofill_size, 1 << al_pow)
            m_comm.zerofill_size = off + sz
            common_offsets[nm] = (m_comm, off)

    # Tao PIC external call stubs (__TEXT,__picsymbolstub4, 16B/stub) + GOT slots (__DATA,__nl_symbol_ptr, 4B/slot)
    stub_index_by_sym: dict[str, tuple[int, int]] = {}  # sym -> (stub_off_in_sect, nl_slot_off_in_sect)
    m_stubs: MergedSection | None = None
    m_nlptr: MergedSection | None = None
    if ext_branch_syms:
        m_stubs = get_merged(
            "__TEXT",
            "__picsymbolstub4",
            0x80000408,  # S_SYMBOL_STUBS | S_ATTR_PURE_INSTRUCTIONS | S_ATTR_SOME_INSTRUCTIONS
            2,
        )
        m_stubs.reserved2 = 16
        m_nlptr = get_merged("__DATA", "__nl_symbol_ptr", S_NON_LAZY_SYMBOL_POINTERS, 2)
        if len(m_nlptr.buf) % 4:
            m_nlptr.buf.extend(b"\x00" * (4 - (len(m_nlptr.buf) % 4)))
        for sym_name in ext_branch_syms:
            stub_off = len(m_stubs.buf)
            got_off = len(m_nlptr.buf)
            # 16-byte ARM PIC stub:
            # +0:  e59fc004  ldr ip, [pc, #4]   @ loads word at +12
            # +4:  e08fc00c  add ip, pc, ip     @ pc at +4 is stub_va + 12 => ip = stub_va + 12 + delta = got_va
            # +8:  e59cf000  ldr pc, [ip]
            # +12: 00000000  .long got_va - (stub_va + 12)
            m_stubs.buf.extend(struct.pack("<4I", 0xE59FC004, 0xE08FC00C, 0xE59CF000, 0))
            m_nlptr.buf.extend(b"\x00\x00\x00\x00")
            stub_index_by_sym[sym_name] = (stub_off, got_off)

    # Sap xep thu tu section trong __TEXT va __DATA
    def sort_sections(seg: str, order_list: list[str]) -> list[MergedSection]:
        cand = [m for m in merged_map.values() if m.segname == seg and m.size > 0]
        rank = {nm: i for i, nm in enumerate(order_list)}
        # Zerofill PHAI nam cuoi __DATA!
        return sorted(cand, key=lambda m: (1 if m.is_zerofill else 0, rank.get(m.sectname, 500), m.sectname))

    text_sects = sort_sections("__TEXT", TEXT_ORDER)
    data_sects = sort_sections("__DATA", DATA_ORDER)
    if not text_sects:
        m_empty = get_merged("__TEXT", "__text", S_REGULAR | S_ATTR_PURE_INSTRUCTIONS, 2)
        m_empty.buf.extend(struct.pack("<I", 0xE1A00000))  # nop
        text_sects = [m_empty]

    # 5. Tinh kich thuoc Mach-O header + load commands de dat __TEXT sections ngay phia sau
    def dylib_cmd_size(name: str) -> int:
        return align_up(24 + len(name.encode("latin1")) + 1, 4)

    def dylinker_cmd_size(name: str) -> int:
        return align_up(12 + len(name.encode("latin1")) + 1, 4)

    ncmds = 0
    sizeofcmds = 0
    if not is_shared:
        ncmds += 1
        sizeofcmds += 56  # __PAGEZERO
    ncmds += 1
    sizeofcmds += 56 + 68 * len(text_sects)  # __TEXT
    if data_sects:
        ncmds += 1
        sizeofcmds += 56 + 68 * len(data_sects)  # __DATA
    ncmds += 1
    sizeofcmds += 56  # __LINKEDIT

    if is_dylib and not is_bundle:
        if not install_name:
            install_name = f"/usr/lib/{out_path.name}"
        ncmds += 1
        sizeofcmds += dylib_cmd_size(install_name)  # LC_ID_DYLIB
    elif not is_shared:
        ncmds += 1
        sizeofcmds += dylinker_cmd_size("/usr/lib/dyld")  # LC_LOAD_DYLINKER
        ncmds += 1
        sizeofcmds += 8 + 8 + 17 * 4  # LC_UNIXTHREAD (84 bytes)

    ncmds += 1
    sizeofcmds += 48  # LC_DYLD_INFO_ONLY
    ncmds += 1
    sizeofcmds += 24  # LC_SYMTAB
    ncmds += 1
    sizeofcmds += 80  # LC_DYSYMTAB
    ncmds += 1
    sizeofcmds += 16  # LC_VERSION_MIN_IPHONEOS

    for dname, _is_rx, _cv, _curv in loaded_dylibs:
        ncmds += 1
        sizeofcmds += dylib_cmd_size(dname)

    # Danh du phong 64 bytes trong header padding de `ldid -S` them LC_CODE_SIGNATURE (16 bytes) thoai mai!
    header_end = 28 + sizeofcmds + 64
    text_base_va = 0x0 if is_shared else 0x4000

    cur_fo = header_end
    for m in text_sects:
        cur_fo = align_up(cur_fo, 1 << m.align_pow)
        m.fo = cur_fo
        m.va = text_base_va + cur_fo
        cur_fo += m.size

    text_filesize = align_up(cur_fo, 0x1000)
    text_vmsize = text_filesize

    data_base_va = align_up(text_base_va + text_vmsize, 0x4000)  # 16KB aligned -> tuong thich 4K & 16K + Substrate!
    data_base_fo = text_filesize
    data_cur_off = 0
    data_non_zf_end = 0
    for m in data_sects:
        data_cur_off = align_up(data_cur_off, 1 << m.align_pow)
        m.va = data_base_va + data_cur_off
        if m.is_zerofill:
            m.fo = 0
        else:
            m.fo = data_base_fo + data_cur_off
            data_non_zf_end = data_cur_off + m.size
        data_cur_off += m.size

    data_filesize = align_up(data_non_zf_end, 0x1000) if data_sects else 0
    data_vmsize = align_up(data_cur_off, 0x4000) if data_sects else 0

    linkedit_va = align_up(data_base_va + data_vmsize, 0x4000)
    linkedit_fo = data_base_fo + data_filesize

    # Cap nhat out_va cua moi ObjSection
    for sec, m, off in sec_placement:
        sec.out_va = m.va + off

    # Gia tri VA cuoi cung cua moi global symbol
    global_va: dict[str, int] = {}
    all_out_sects = text_sects + data_sects
    out_sect_index1: dict[tuple[str, str], int] = {
        (m.segname, m.sectname): idx + 1 for idx, m in enumerate(all_out_sects)
    }
    global_sect1: dict[str, int] = {}

    for nm, (_obj, sec, off_in_sec) in global_defs.items():
        global_va[nm] = sec.out_va + off_in_sec
        global_sect1[nm] = out_sect_index1[(sec.out_seg, sec.out_sect)]
    for nm, (m_comm, off) in common_offsets.items():
        global_va[nm] = m_comm.va + off
        global_sect1[nm] = out_sect_index1[(m_comm.segname, m_comm.sectname)]

    # Dien delta cho cac PIC stubs (__picsymbolstub4 -> __nl_symbol_ptr)
    if m_stubs is not None and m_nlptr is not None:
        for sym_name, (stub_off, got_off) in stub_index_by_sym.items():
            stub_va = m_stubs.va + stub_off
            got_va = m_nlptr.va + got_off
            delta = (got_va - (stub_va + 12)) & 0xFFFFFFFF
            struct.pack_into("<I", m_stubs.buf, stub_off + 12, delta)

    # Dien 2 lenh BL _main / BL _exit trong CRT _start cua MH_EXECUTE
    if crt_start_exists:
        m_text = merged_map[("__TEXT", "__text")]
        main_va = global_va["_main"]
        exit_stub_va = m_stubs.va + stub_index_by_sym["_exit"][0]
        for fix_off, dst_va in ((36, main_va), (40, exit_stub_va)):
            fix_va = m_text.va + fix_off
            imm24 = ((dst_va - (fix_va + 8)) >> 2) & 0xFFFFFF
            struct.pack_into("<I", m_text.buf, fix_off, 0xEB000000 | imm24)

    # Segment index cho LC_DYLD_INFO_ONLY (0=__PAGEZERO neu EXE else __TEXT)
    seg_idx_map: dict[str, int] = {}
    cur_sidx = 0
    if not is_shared:
        seg_idx_map["__PAGEZERO"] = cur_sidx
        cur_sidx += 1
    seg_idx_map["__TEXT"] = cur_sidx
    cur_sidx += 1
    if data_sects:
        seg_idx_map["__DATA"] = cur_sidx
        cur_sidx += 1
    seg_idx_map["__LINKEDIT"] = cur_sidx

    seg_base_va_map = {"__TEXT": text_base_va, "__DATA": data_base_va}

    rebase_locs: set[tuple[int, int]] = set()  # (seg_idx, off_in_seg)
    bind_locs: list[tuple[int, int, str, int]] = []  # (seg_idx, off_in_seg, sym_name, addend)

    def resolve_local_sym_va(obj: ObjFile, sym: ObjSymbol) -> int:
        if sym.name in global_va and (sym.n_type & 0x01):
            return global_va[sym.name]
        if (sym.n_type & 0x0E) == 0x0E and sym.n_sect > 0:
            tsec = obj.sections[sym.n_sect - 1]
            return tsec.out_va + (sym.n_value - tsec.addr)
        raise RuntimeError(f"Khong giai quyet duoc local symbol {sym.name} trong {obj.path}")

    # 6. Xu ly __nl_symbol_ptr indirect slots & indirect symbol table
    indirect_sym_names_nl: list[str | None] = []  # None => INDIRECT_SYMBOL_LOCAL
    if "__DATA" in seg_idx_map and ("__DATA", "__nl_symbol_ptr") in merged_map:
        m_nl = merged_map[("__DATA", "__nl_symbol_ptr")]
        data_sidx = seg_idx_map["__DATA"]
        # Cac slot dau tien la tu cac ObjFile
        for sec, m, base_off in sec_placement:
            if m is not m_nl:
                continue
            obj = next(ob for ob in objs if sec in ob.sections)
            nslots = sec.size // 4
            for j in range(nslots):
                slot_off = base_off + j * 4
                slot_seg_off = (m_nl.va + slot_off) - data_base_va
                sidx = obj.indirect_syms[sec.reserved1 + j]
                if sidx & 0xC0000000:
                    indirect_sym_names_nl.append(None)
                    continue
                sym = obj.symbols[sidx]
                if sym.name in global_va:
                    struct.pack_into("<I", m_nl.buf, slot_off, global_va[sym.name])
                    rebase_locs.add((data_sidx, slot_seg_off))
                    indirect_sym_names_nl.append(None)
                elif (sym.n_type & 0x0E) == 0x0E and not (sym.n_type & 0x01):
                    va = resolve_local_sym_va(obj, sym)
                    struct.pack_into("<I", m_nl.buf, slot_off, va)
                    rebase_locs.add((data_sidx, slot_seg_off))
                    indirect_sym_names_nl.append(None)
                else:
                    struct.pack_into("<I", m_nl.buf, slot_off, 0)
                    bind_locs.append((data_sidx, slot_seg_off, sym.name, 0))
                    indirect_sym_names_nl.append(sym.name)
        # Cac slot tiep theo la tu PIC external call stubs
        for sym_name in ext_branch_syms:
            _stub_off, got_off = stub_index_by_sym[sym_name]
            slot_seg_off = (m_nl.va + got_off) - data_base_va
            struct.pack_into("<I", m_nl.buf, got_off, 0)
            bind_locs.append((data_sidx, slot_seg_off, sym_name, 0))
            indirect_sym_names_nl.append(sym_name)

    # 7. Ap dung toan bo relocations trong moi ObjSection
    sec_to_obj = {id(sec): obj for obj in objs for sec in obj.sections}
    for sec, m, base_off in sec_placement:
        if not sec.relocs:
            continue
        obj = sec_to_obj[id(sec)]
        rels = sec.relocs
        k = 0
        while k < len(rels):
            ra, ri = rels[k]
            if ra & 0x80000000:
                # Scattered relocation
                pcrel = (ra >> 30) & 1
                rlen = (ra >> 28) & 3
                rtype = (ra >> 24) & 0xF
                r_off = ra & 0xFFFFFF
                buf_off = base_off + r_off
                fix_va = sec.out_va + r_off
                if rtype == 0:  # ARM_RELOC_VANILLA (scattered)
                    assert rlen == 2 and not pcrel
                    tsec = obj.find_section_for_old_addr(ri)
                    old_word = struct.unpack_from("<I", m.buf, buf_off)[0]
                    new_word = (old_word - tsec.addr + tsec.out_va) & 0xFFFFFFFF
                    struct.pack_into("<I", m.buf, buf_off, new_word)
                    sidx_out = seg_idx_map[m.segname]
                    rebase_locs.add((sidx_out, fix_va - seg_base_va_map[m.segname]))
                    k += 1
                elif rtype in (2, 3):  # ARM_RELOC_SECTDIFF / LOCAL_SECTDIFF + PAIR
                    pair_ra, pair_ri = rels[k + 1]
                    assert ((pair_ra >> 24) & 0xF) == 1
                    sec_a = obj.find_section_for_old_addr(ri)
                    sec_b = obj.find_section_for_old_addr(pair_ri)
                    new_a = sec_a.out_va + (ri - sec_a.addr)
                    new_b = sec_b.out_va + (pair_ri - sec_b.addr)
                    old_word = struct.unpack_from("<I", m.buf, buf_off)[0]
                    new_word = (old_word + (new_a - ri) - (new_b - pair_ri)) & 0xFFFFFFFF
                    struct.pack_into("<I", m.buf, buf_off, new_word)
                    k += 2
                elif rtype == 9:  # ARM_RELOC_HALF_SECTDIFF + PAIR (movw / movt)
                    pair_ra, pair_ri = rels[k + 1]
                    assert ((pair_ra >> 24) & 0xF) == 1
                    sec_a = obj.find_section_for_old_addr(ri)
                    sec_b = obj.find_section_for_old_addr(pair_ri)
                    new_a = sec_a.out_va + (ri - sec_a.addr)
                    new_b = sec_b.out_va + (pair_ri - sec_b.addr)
                    inst = struct.unpack_from("<I", m.buf, buf_off)[0]
                    inst_imm16 = ((inst >> 4) & 0xF000) | (inst & 0x0FFF)
                    other16 = pair_ra & 0xFFFF
                    if rlen == 0:  # movw (:lower16:)
                        orig32 = (other16 << 16) | inst_imm16
                        new32 = (orig32 + (new_a - ri) - (new_b - pair_ri)) & 0xFFFFFFFF
                        new_imm16 = new32 & 0xFFFF
                    elif rlen == 1:  # movt (:upper16:)
                        orig32 = (inst_imm16 << 16) | other16
                        new32 = (orig32 + (new_a - ri) - (new_b - pair_ri)) & 0xFFFFFFFF
                        new_imm16 = (new32 >> 16) & 0xFFFF
                    else:
                        raise RuntimeError(f"Unsupported HALF_SECTDIFF rlen={rlen} in {obj.path}")
                    new_inst = (inst & 0xFFF0F000) | ((new_imm16 & 0xF000) << 4) | (new_imm16 & 0x0FFF)
                    struct.pack_into("<I", m.buf, buf_off, new_inst)
                    k += 2
                else:
                    raise RuntimeError(f"Unsupported scattered ARM reloc type={rtype} in {obj.path}")
            else:
                # Normal relocation
                r_off = ra
                buf_off = base_off + r_off
                fix_va = sec.out_va + r_off
                symnum = ri & 0xFFFFFF
                pcrel = (ri >> 24) & 1
                rlen = (ri >> 25) & 3
                ext = (ri >> 27) & 1
                rtype = (ri >> 28) & 0xF

                if rtype == 0:  # ARM_RELOC_VANILLA
                    assert rlen == 2
                    old_word = struct.unpack_from("<I", m.buf, buf_off)[0]
                    if not ext:
                        tsec = obj.sections[symnum - 1]
                        if pcrel:
                            # old_word holds target_old - (sec.addr + r_off + 8) or similar
                            new_word = (old_word - tsec.addr + tsec.out_va + (sec.addr - sec.out_va)) & 0xFFFFFFFF
                        else:
                            new_word = (old_word - tsec.addr + tsec.out_va) & 0xFFFFFFFF
                            sidx_out = seg_idx_map[m.segname]
                            rebase_locs.add((sidx_out, fix_va - seg_base_va_map[m.segname]))
                        struct.pack_into("<I", m.buf, buf_off, new_word)
                    else:
                        sym = obj.symbols[symnum]
                        addend = old_word if old_word < 0x80000000 else old_word - 0x100000000
                        if sym.name in global_va or ((sym.n_type & 0x0E) == 0x0E and not (sym.n_type & 0x01)):
                            tva = resolve_local_sym_va(obj, sym)
                            if pcrel:
                                new_word = (tva + addend - fix_va) & 0xFFFFFFFF
                            else:
                                new_word = (tva + addend) & 0xFFFFFFFF
                                sidx_out = seg_idx_map[m.segname]
                                rebase_locs.add((sidx_out, fix_va - seg_base_va_map[m.segname]))
                            struct.pack_into("<I", m.buf, buf_off, new_word)
                        else:
                            assert not pcrel, f"PC-rel external pointer not supported for {sym.name}"
                            struct.pack_into("<I", m.buf, buf_off, 0)
                            sidx_out = seg_idx_map[m.segname]
                            bind_locs.append((sidx_out, fix_va - seg_base_va_map[m.segname], sym.name, addend))
                    k += 1
                elif rtype == 5:  # ARM_RELOC_BR24 (B / BL / B<cond>)
                    assert rlen == 2 and pcrel
                    inst = struct.unpack_from("<I", m.buf, buf_off)[0]
                    old_imm24 = inst & 0xFFFFFF
                    if old_imm24 & 0x800000:
                        old_imm24 -= 0x1000000
                    old_byte_disp = old_imm24 * 4  # relative to pc = old_fix_addr + 8
                    if not ext:
                        tsec = obj.sections[symnum - 1]
                        old_fix = sec.addr + r_off
                        old_target = old_fix + 8 + old_byte_disp
                        dst_va = tsec.out_va + (old_target - tsec.addr)
                    else:
                        sym = obj.symbols[symnum]
                        # For external Mach-O BR24, old_byte_disp is typically -8 (i.e. addend = old_byte_disp + 8 = 0) if clang encoded branch to 0, or actual addend:
                        # Check: in clang ARM Mach-O, `b #0` at addr 0x10 had `eafffffa` => imm24 = -6 => old_byte_disp = -24 = -(0x10 + 8)!
                        # Wait: `(old_fix + 8) + old_byte_disp` = `(0x10 + 8) - 24 = 0`! So addend = `(sec.addr + r_off + 8) + old_byte_disp`!
                        old_fix = sec.addr + r_off
                        addend = (old_fix + 8) + old_byte_disp
                        if sym.name in global_va or ((sym.n_type & 0x0E) == 0x0E and not (sym.n_type & 0x01)):
                            dst_va = resolve_local_sym_va(obj, sym) + addend
                        else:
                            assert addend == 0, f"Non-zero addend {addend} on external branch to {sym.name}"
                            stub_off, _ = stub_index_by_sym[sym.name]
                            dst_va = m_stubs.va + stub_off
                    new_disp = dst_va - (fix_va + 8)
                    assert (new_disp & 3) == 0 and -(1 << 25) <= new_disp < (1 << 25), f"BR24 out of range: {new_disp}"
                    new_inst = (inst & 0xFF000000) | ((new_disp >> 2) & 0xFFFFFF)
                    struct.pack_into("<I", m.buf, buf_off, new_inst)
                    k += 1
                else:
                    raise RuntimeError(f"Unsupported normal ARM reloc type={rtype} in {obj.path}")

    # 8. Sinh REBASE, BIND, EXPORT streams cho LC_DYLD_INFO_ONLY
    rebase_stream = bytearray()
    if rebase_locs:
        rebase_stream.append(0x10 | 1)  # SET_TYPE_IMM(POINTER=1)
        by_seg: dict[int, list[int]] = {}
        for sidx, soff in sorted(rebase_locs):
            by_seg.setdefault(sidx, []).append(soff)
        for sidx, offs in sorted(by_seg.items()):
            rebase_stream.append(0x20 | (sidx & 0xF))  # SET_SEGMENT_AND_OFFSET_ULEB
            rebase_stream.extend(encode_uleb(offs[0]))
            prev = offs[0]
            for off in offs[1:]:
                diff = off - prev - 4
                rebase_stream.append(0x50 | 1)  # DO_REBASE_IMM_TIMES(1)
                if diff != 0:
                    rebase_stream.append(0x30)  # ADD_ADDR_ULEB
                    rebase_stream.extend(encode_uleb(diff))
                prev = off
            rebase_stream.append(0x50 | 1)
        rebase_stream.append(0x00)  # DONE

    bind_stream = bytearray()
    if bind_locs:
        bind_stream.append(0x50 | 1)  # BIND_OPCODE_SET_TYPE_IMM(POINTER=1)
        for sidx, soff, sym_name, addend in sorted(bind_locs):
            ord_val = undef_ordinal[sym_name]
            if ord_val < 0:
                # Special dylib ordinal (-2 = FLAT_LOOKUP -> 0x1E)
                bind_stream.append(0x30 | (ord_val & 0xF))
            elif ord_val <= 15:
                bind_stream.append(0x10 | ord_val)
            else:
                bind_stream.append(0x20)
                bind_stream.extend(encode_uleb(ord_val))
            bind_stream.append(0x40)  # SET_SYMBOL_TRAILING_FLAGS_IMM(0)
            bind_stream.extend(sym_name.encode("latin1") + b"\x00")
            if addend != 0:
                bind_stream.append(0x60)  # SET_ADDEND_SLEB
                bind_stream.extend(encode_sleb(addend))
            bind_stream.append(0x70 | (sidx & 0xF))  # SET_SEGMENT_AND_OFFSET_ULEB
            bind_stream.extend(encode_uleb(soff))
            bind_stream.append(0x90)  # DO_BIND
            if addend != 0:
                bind_stream.append(0x60)
                bind_stream.extend(encode_sleb(0))
        bind_stream.append(0x00)  # DONE

    exports_list: list[tuple[str, int]] = []
    exported_names_sorted: list[str] = []
    local_ext_names: list[str] = []
    for nm in sorted(global_va):
        if export_whitelist is None or nm in export_whitelist:
            exports_list.append((nm, global_va[nm] - text_base_va))
            exported_names_sorted.append(nm)
        else:
            local_ext_names.append(nm)
    export_stream = build_export_trie(exports_list)

    # 9. Sinh SYMTAB, INDIRECT_SYMTAB, va STRTAB (STRTAB o cuoi cung cho `ldid -S`!)
    strtab = bytearray(b"\x00")
    str_off_map: dict[str, int] = {"": 0}

    def add_str(s: str) -> int:
        if s not in str_off_map:
            str_off_map[s] = len(strtab)
            strtab.extend(s.encode("latin1") + b"\x00")
        return str_off_map[s]

    symtab = bytearray()
    # Local symbols (private globals neu bi an boi -exported_symbol)
    for nm in local_ext_names:
        symtab.extend(struct.pack("<IBBHI", add_str(nm), 0x1E, global_sect1[nm], 0, global_va[nm]))
    nlocalsym = len(local_ext_names)

    # Extdef symbols
    iextdefsym = nlocalsym
    for nm in exported_names_sorted:
        symtab.extend(struct.pack("<IBBHI", add_str(nm), 0x0F, global_sect1[nm], 0, global_va[nm]))
    nextdefsym = len(exported_names_sorted)

    # Undef symbols
    iundefsym = iextdefsym + nextdefsym
    undef_names_sorted = sorted(undef_ordinal)
    undef_sym_index: dict[str, int] = {}
    for idx_u, nm in enumerate(undef_names_sorted):
        ord_val = undef_ordinal[nm]
        lib_ord_byte = 0xFE if ord_val == -2 else (ord_val & 0xFF)
        n_desc = lib_ord_byte << 8
        symtab.extend(struct.pack("<IBBHI", add_str(nm), 0x01, 0, n_desc, 0))
        undef_sym_index[nm] = iundefsym + idx_u
    nundefsym = len(undef_names_sorted)

    # Indirect symbol table: (__TEXT,__picsymbolstub4) + (__DATA,__nl_symbol_ptr)
    indirect_entries: list[int] = []
    if m_stubs is not None:
        m_stubs.reserved1 = len(indirect_entries)
        for sym_name in ext_branch_syms:
            indirect_entries.append(undef_sym_index[sym_name])
    if ("__DATA", "__nl_symbol_ptr") in merged_map and merged_map[("__DATA", "__nl_symbol_ptr")].size > 0:
        m_nl = merged_map[("__DATA", "__nl_symbol_ptr")]
        m_nl.reserved1 = len(indirect_entries)
        for nm_opt in indirect_sym_names_nl:
            if nm_opt is None:
                indirect_entries.append(INDIRECT_SYMBOL_LOCAL)
            else:
                indirect_entries.append(undef_sym_index[nm_opt])

    while len(strtab) % 4:
        strtab.append(0)

    # 10. Ghep __LINKEDIT (rebase -> bind -> export -> symtab -> indirect -> strtab CUOI CUNG!)
    le_buf = bytearray()

    def append_le(blob: bytes) -> tuple[int, int]:
        if not blob:
            return 0, 0
        while len(le_buf) % 4:
            le_buf.append(0)
        off = linkedit_fo + len(le_buf)
        le_buf.extend(blob)
        return off, len(blob)

    reb_off, reb_sz = append_le(bytes(rebase_stream))
    bnd_off, bnd_sz = append_le(bytes(bind_stream))
    exp_off, exp_sz = append_le(export_stream)
    sym_off, _ = append_le(bytes(symtab))
    ind_blob = struct.pack(f"<{len(indirect_entries)}I", *indirect_entries) if indirect_entries else b""
    ind_off, _ = append_le(ind_blob)
    while len(le_buf) % 4:
        le_buf.append(0)
    str_off = linkedit_fo + len(le_buf)
    str_sz = len(strtab)
    le_buf.extend(strtab)

    linkedit_filesize = len(le_buf)
    linkedit_vmsize = align_up(max(linkedit_filesize, 1), 0x4000)

    # 11. Ghi Mach-O Load Commands & Payload
    cmds = bytearray()

    def pack_seg(
        name: str,
        va: int,
        vsz: int,
        fo: int,
        fsz: int,
        maxp: int,
        initp: int,
        sects: list[MergedSection],
    ) -> None:
        cmds.extend(
            struct.pack(
                "<II16sIIIIIIII",
                LC_SEGMENT,
                56 + 68 * len(sects),
                name.encode("latin1").ljust(16, b"\x00"),
                va,
                vsz,
                fo,
                fsz,
                maxp,
                initp,
                len(sects),
                0,
            )
        )
        for m in sects:
            cmds.extend(
                struct.pack(
                    "<16s16sIIIIIIIII",
                    m.sectname.encode("latin1").ljust(16, b"\x00"),
                    m.segname.encode("latin1").ljust(16, b"\x00"),
                    m.va,
                    m.size,
                    0 if m.is_zerofill else m.fo,
                    m.align_pow,
                    0,
                    0,
                    m.flags,
                    m.reserved1,
                    m.reserved2,
                )
            )

    if not is_shared:
        pack_seg("__PAGEZERO", 0, 0x4000, 0, 0, 0, 0, [])
    pack_seg("__TEXT", text_base_va, text_vmsize, 0, text_filesize, 5, 5, text_sects)
    if data_sects:
        pack_seg("__DATA", data_base_va, data_vmsize, data_base_fo, data_filesize, 3, 3, data_sects)
    pack_seg("__LINKEDIT", linkedit_va, linkedit_vmsize, linkedit_fo, linkedit_filesize, 1, 1, [])

    def pack_dylib_cmd(cmd_id: int, name: str, cver: int, curver: int) -> None:
        nb = name.encode("latin1") + b"\x00"
        csz = align_up(24 + len(nb), 4)
        cmds.extend(struct.pack("<IIIIII", cmd_id, csz, 24, 2, curver, cver))
        cmds.extend(nb.ljust(csz - 24, b"\x00"))

    if is_dylib and not is_bundle:
        pack_dylib_cmd(LC_ID_DYLIB, install_name, compat_ver, current_ver)
    elif not is_shared:
        dl_b = b"/usr/lib/dyld\x00"
        dl_sz = align_up(12 + len(dl_b), 4)
        cmds.extend(struct.pack("<III", LC_LOAD_DYLINKER, dl_sz, 12))
        cmds.extend(dl_b.ljust(dl_sz - 12, b"\x00"))
        # LC_UNIXTHREAD: ARM_THREAD_STATE (flavor=1, count=17), r0..r14=0, r15(pc)=_start_va, cpsr=0
        start_va = merged_map[("__TEXT", "__text")].va
        regs = [0] * 17
        regs[15] = start_va
        cmds.extend(struct.pack("<IIII17I", LC_UNIXTHREAD, 84, 1, 17, *regs))

    # LC_DYLD_INFO_ONLY
    cmds.extend(
        struct.pack(
            "<12I",
            LC_DYLD_INFO_ONLY,
            48,
            reb_off,
            reb_sz,
            bnd_off,
            bnd_sz,
            0,
            0,
            0,
            0,
            exp_off,
            exp_sz,
        )
    )
    # LC_SYMTAB
    nsyms_total = nlocalsym + nextdefsym + nundefsym
    cmds.extend(struct.pack("<6I", LC_SYMTAB, 24, sym_off, nsyms_total, str_off, str_sz))
    # LC_DYSYMTAB
    dys = [0] * 18
    dys[0], dys[1] = 0, nlocalsym
    dys[2], dys[3] = iextdefsym, nextdefsym
    dys[4], dys[5] = iundefsym, nundefsym
    dys[12], dys[13] = (ind_off, len(indirect_entries)) if indirect_entries else (0, 0)
    cmds.extend(struct.pack("<20I", LC_DYSYMTAB, 80, *dys))
    # LC_VERSION_MIN_IPHONEOS (6.0.0)
    ver_6 = 6 << 16
    cmds.extend(struct.pack("<4I", LC_VERSION_MIN_IPHONEOS, 16, ver_6, ver_6))

    for dname, is_rx, cver, curver in loaded_dylibs:
        pack_dylib_cmd(LC_REEXPORT_DYLIB if is_rx else LC_LOAD_DYLIB, dname, cver, curver)

    assert len(cmds) == sizeofcmds, f"sizeofcmds mismatch: {len(cmds)} != {sizeofcmds}"

    mh_flags = MH_DYLDLINK | MH_BINDATLOAD
    if not dynamic_lookup:
        mh_flags |= MH_NOUNDEFS | MH_TWOLEVEL
    else:
        mh_flags |= MH_TWOLEVEL
    if is_dylib and not is_bundle and not reexports:
        mh_flags |= MH_NO_REEXPORTED_DYLIBS

    out_img = bytearray(linkedit_fo + linkedit_filesize)
    struct.pack_into(
        "<7I",
        out_img,
        0,
        MH_MAGIC,
        CPU_TYPE_ARM,
        cpusubtype,
        MH_BUNDLE if is_bundle else (MH_DYLIB if is_dylib else MH_EXECUTE),
        ncmds,
        sizeofcmds,
        mh_flags,
    )
    out_img[28 : 28 + len(cmds)] = cmds

    for m in text_sects + data_sects:
        if not m.is_zerofill and m.size > 0:
            out_img[m.fo : m.fo + m.size] = m.buf

    out_img[linkedit_fo : linkedit_fo + linkedit_filesize] = le_buf

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(out_img)
    os.chmod(out_path, 0o755)

    if ldid_bin:
        sign_arg = f"-S{entitlements_path}" if entitlements_path else "-S"
        subprocess.run([ldid_bin, sign_arg, str(out_path)], check=True)


def write_sdk_overlay(overlay_root: Path) -> tuple[Path, Path]:
    """Tao thu muc SDK header bo sung cho repos/n0ir/tools/sdk de bien dich 100% file C/ObjC cua Skeuse + ios6-iphone5s + n0ir."""
    sdk_dir = overlay_root / "include"
    (sdk_dir / "CoreFoundation").mkdir(parents=True, exist_ok=True)
    (sdk_dir / "netinet").mkdir(parents=True, exist_ok=True)
    (sdk_dir / "net").mkdir(parents=True, exist_ok=True)
    (sdk_dir / "sys").mkdir(parents=True, exist_ok=True)
    (sdk_dir / "IOKit").mkdir(parents=True, exist_ok=True)

    (sdk_dir / "net/if.h").write_text(
        "#pragma once\n#define IFNAMSIZ 16\n#define IFF_UP 0x1\n#define IFF_RUNNING 0x40\n",
        encoding="utf-8",
    )

    (sdk_dir / "sys/ioctl.h").write_text(
        "#pragma once\n"
        "#define IOCPARM_MASK 0x1fff\n"
        "#define IOC_VOID 0x20000000UL\n"
        "#define IOC_OUT  0x40000000UL\n"
        "#define IOC_IN   0x80000000UL\n"
        "#define IOC_INOUT (IOC_IN|IOC_OUT)\n"
        "#define _IOC(inout,group,num,len) (inout | (((unsigned long)(len) & IOCPARM_MASK) << 16) | ((group) << 8) | (num))\n"
        "#define _IO(g,n) _IOC(IOC_VOID, (g), (n), 0)\n"
        "#define _IOR(g,n,t) _IOC(IOC_OUT, (g), (n), sizeof(t))\n"
        "#define _IOW(g,n,t) _IOC(IOC_IN, (g), (n), sizeof(t))\n"
        "#define _IOWR(g,n,t) _IOC(IOC_INOUT, (g), (n), sizeof(t))\n"
        "int ioctl(int, unsigned long, ...);\n",
        encoding="utf-8",
    )

    (sdk_dir / "poll.h").write_text(
        "#pragma once\n"
        "typedef unsigned int nfds_t;\n"
        "struct pollfd { int fd; short events; short revents; };\n"
        "#define POLLIN 0x0001\n#define POLLPRI 0x0002\n#define POLLOUT 0x0004\n"
        "#define POLLERR 0x0008\n#define POLLHUP 0x0010\n#define POLLNVAL 0x0020\n"
        "int poll(struct pollfd *, nfds_t, int);\n",
        encoding="utf-8",
    )

    (sdk_dir / "execinfo.h").write_text(
        "#pragma once\n"
        "int backtrace(void **, int);\n"
        "void backtrace_symbols_fd(void *const *, int, int);\n",
        encoding="utf-8",
    )

    (sdk_dir / "syslog.h").write_text(
        "#pragma once\n"
        "#define LOG_ERR 3\n#define LOG_WARNING 4\n#define LOG_NOTICE 5\n"
        "#define LOG_INFO 6\n#define LOG_DEBUG 7\n#define LOG_PID 0x01\n"
        "#define LOG_CONS 0x02\n#define LOG_DAEMON (3<<3)\n#define LOG_USER (1<<3)\n"
        "void openlog(const char *, int, int);\n"
        "void syslog(int, const char *, ...);\n"
        "void closelog(void);\n",
        encoding="utf-8",
    )

    (sdk_dir / "spawn.h").write_text(
        "#pragma once\n#include <sys/types.h>\n"
        "typedef void *posix_spawnattr_t;\ntypedef void *posix_spawn_file_actions_t;\n"
        "int posix_spawn(pid_t *, const char *, const posix_spawn_file_actions_t *, const posix_spawnattr_t *, char *const [], char *const []);\n"
        "int posix_spawnp(pid_t *, const char *, const posix_spawn_file_actions_t *, const posix_spawnattr_t *, char *const [], char *const []);\n",
        encoding="utf-8",
    )

    (sdk_dir / "netinet/in.h").write_text(
        "#pragma once\n#include <darwin.h>\n"
        "#ifndef IPPROTO_TCP\n#define IPPROTO_TCP 6\n#endif\n"
        "#ifndef INADDR_LOOPBACK\n#define INADDR_LOOPBACK 0x7f000001U\n#endif\n"
        "struct in6_addr { uint8_t s6_addr[16]; };\n"
        "struct sockaddr_in6 { uint8_t sin6_len; uint8_t sin6_family; uint16_t sin6_port; uint32_t sin6_flowinfo; struct in6_addr sin6_addr; uint32_t sin6_scope_id; };\n",
        encoding="utf-8",
    )

    (sdk_dir / "netdb.h").write_text(
        "#pragma once\n#include <darwin.h>\n"
        "struct addrinfo {\n"
        "    int ai_flags; int ai_family; int ai_socktype; int ai_protocol;\n"
        "    socklen_t ai_addrlen; char *ai_canonname; struct sockaddr *ai_addr; struct addrinfo *ai_next;\n"
        "};\n"
        "int getaddrinfo(const char *, const char *, const struct addrinfo *, struct addrinfo **);\n"
        "void freeaddrinfo(struct addrinfo *);\n"
        "const char *gai_strerror(int);\n",
        encoding="utf-8",
    )

    (sdk_dir / "sys/utsname.h").write_text(
        "#pragma once\n"
        "struct utsname { char sysname[256]; char nodename[256]; char release[256]; char version[256]; char machine[256]; };\n"
        "int uname(struct utsname *);\n",
        encoding="utf-8",
    )

    (sdk_dir / "sys/event.h").write_text(
        "#pragma once\n#include <darwin.h>\n"
        "#ifndef EVFILT_PROC\n#define EVFILT_PROC (-5)\n#endif\n"
        "#ifndef EV_ONESHOT\n#define EV_ONESHOT 0x0010\n#endif\n"
        "#ifndef EV_CLEAR\n#define EV_CLEAR 0x0020\n#endif\n"
        "#ifndef NOTE_EXIT\n#define NOTE_EXIT 0x80000000u\n#endif\n",
        encoding="utf-8",
    )

    (sdk_dir / "IOKit/IOKitLib.h").write_text(
        "#pragma once\n#include <mach/mach.h>\n#include <CoreFoundation/CoreFoundation.h>\n"
        "typedef unsigned int io_object_t, io_service_t, io_connect_t, io_iterator_t;\n"
        "extern const mach_port_t kIOMasterPortDefault;\n"
        "CFMutableDictionaryRef IOServiceMatching(const char *);\n"
        "io_service_t IOServiceGetMatchingService(mach_port_t, CFDictionaryRef);\n"
        "kern_return_t IOObjectRelease(io_object_t);\n",
        encoding="utf-8",
    )

    (sdk_dir / "CoreFoundation/CoreFoundation.h").write_text(
        "#pragma once\n#include <stdbool.h>\n#include <darwin.h>\n"
        "typedef unsigned char Boolean;\n"
        "typedef unsigned char UInt8;\n"
        "typedef uint16_t UniChar;\n"
        "typedef int16_t SInt16;\n"
        "typedef uint16_t UInt16;\n"
        "typedef int32_t SInt32;\n"
        "typedef uint32_t UInt32;\n"
        "typedef double CFTimeInterval;\n"
        "typedef double CFAbsoluteTime;\n"
        "typedef long CFIndex;\n"
        "typedef long CFComparisonResult;\n"
        "typedef unsigned long CFTypeID;\n"
        "typedef unsigned long CFOptionFlags;\n"
        "typedef uint32_t CFStringEncoding;\n"
        "typedef CFIndex CFNumberType;\n"
        "typedef CFOptionFlags CFStringCompareFlags;\n"
        "typedef struct { CFIndex location; CFIndex length; } CFRange;\n"
        "static inline CFRange CFRangeMake(CFIndex loc, CFIndex len) { CFRange r = { loc, len }; return r; }\n"
        "#define kCFNotFound (-1L)\n"
        "enum { kCFCompareEqualTo = 0, kCFCompareCaseInsensitive = 1 };\n"
        "typedef const void *CFTypeRef;\n"
        "typedef const void *CFPropertyListRef;\n"
        "typedef const struct __CFAllocator *CFAllocatorRef;\n"
        "typedef const struct __CFString *CFStringRef;\n"
        "typedef struct __CFString *CFMutableStringRef;\n"
        "typedef const struct __CFNumber *CFNumberRef;\n"
        "typedef const struct __CFBoolean *CFBooleanRef;\n"
        "typedef const struct __CFData *CFDataRef;\n"
        "typedef struct __CFData *CFMutableDataRef;\n"
        "typedef const struct __CFDate *CFDateRef;\n"
        "typedef const struct __CFDictionary *CFDictionaryRef;\n"
        "typedef struct __CFDictionary *CFMutableDictionaryRef;\n"
        "typedef const struct __CFArray *CFArrayRef;\n"
        "typedef struct __CFArray *CFMutableArrayRef;\n"
        "typedef const struct __CFURL *CFURLRef;\n"
        "typedef struct __CFBundle *CFBundleRef;\n"
        "typedef struct __CFRunLoop *CFRunLoopRef;\n"
        "typedef struct __CFRunLoopTimer *CFRunLoopTimerRef;\n"
        "typedef struct __CFUserNotification *CFUserNotificationRef;\n"
        "typedef struct __CFError *CFErrorRef;\n"
        "typedef struct n0ir_callbacks CFDictionaryKeyCallBacks;\n"
        "typedef struct n0ir_value_callbacks CFDictionaryValueCallBacks;\n"
        "typedef struct n0ir_array_callbacks CFArrayCallBacks;\n"
        "extern const CFDictionaryKeyCallBacks kCFTypeDictionaryKeyCallBacks;\n"
        "extern const CFDictionaryValueCallBacks kCFTypeDictionaryValueCallBacks;\n"
        "extern const CFArrayCallBacks kCFTypeArrayCallBacks;\n"
        "extern const CFAllocatorRef kCFAllocatorDefault;\n"
        "extern const CFAllocatorRef kCFAllocatorNull;\n"
        "extern const CFAllocatorRef kCFAllocatorUseContext;\n"
        "extern const CFBooleanRef kCFBooleanTrue;\n"
        "extern const CFBooleanRef kCFBooleanFalse;\n"
        "extern const CFStringRef kCFRunLoopDefaultMode;\n"
        "extern const CFStringRef kCFRunLoopCommonModes;\n"
        "extern const double kCFCoreFoundationVersionNumber;\n"
        "enum { kCFUserNotificationDefaultResponse = 0, kCFUserNotificationAlternateResponse = 1 };\n"
        "enum { kCFStringEncodingUTF8 = 0x08000100u, kCFStringEncodingASCII = 0x0600u };\n"
        "enum { kCFNumberSInt8Type = 1, kCFNumberSInt16Type = 2, kCFNumberSInt32Type = 3, kCFNumberSInt64Type = 4, kCFNumberFloat32Type = 5, kCFNumberFloat64Type = 6, kCFNumberIntType = 9, kCFNumberLongType = 10, kCFNumberLongLongType = 11, kCFNumberFloatType = 12, kCFNumberDoubleType = 13, kCFNumberCFIndexType = 14 };\n"
        "#define CFSTR(text) ((CFStringRef)__builtin___CFStringMakeConstantString(\"\" text \"\"))\n"
        "void CFRelease(CFTypeRef);\n"
        "CFTypeRef CFRetain(CFTypeRef);\n"
        "Boolean CFEqual(CFTypeRef, CFTypeRef);\n"
        "CFTypeID CFGetTypeID(CFTypeRef), CFDataGetTypeID(void), CFDictionaryGetTypeID(void), CFStringGetTypeID(void), CFBooleanGetTypeID(void), CFArrayGetTypeID(void), CFNumberGetTypeID(void);\n"
        "Boolean CFBooleanGetValue(CFBooleanRef);\n"
        "CFIndex CFDataGetLength(CFDataRef);\n"
        "const uint8_t *CFDataGetBytePtr(CFDataRef);\n"
        "CFDataRef CFDataCreate(CFAllocatorRef, const UInt8 *, CFIndex);\n"
        "CFDataRef CFDataCreateWithBytesNoCopy(CFAllocatorRef, const UInt8 *, CFIndex, CFAllocatorRef);\n"
        "CFAbsoluteTime CFAbsoluteTimeGetCurrent(void);\n"
        "CFDateRef CFDateCreate(CFAllocatorRef, CFAbsoluteTime);\n"
        "CFNumberRef CFNumberCreate(CFAllocatorRef, CFIndex, const void *);\n"
        "Boolean CFNumberGetValue(CFNumberRef, CFNumberType, void *);\n"
        "CFStringRef CFStringCreateWithCString(CFAllocatorRef, const char *, CFStringEncoding);\n"
        "CFStringRef CFStringCreateWithFormat(CFAllocatorRef, CFDictionaryRef, CFStringRef, ...);\n"
        "CFMutableStringRef CFStringCreateMutableCopy(CFAllocatorRef, CFIndex, CFStringRef);\n"
        "CFIndex CFStringGetLength(CFStringRef);\n"
        "UniChar CFStringGetCharacterAtIndex(CFStringRef, CFIndex);\n"
        "CFComparisonResult CFStringCompare(CFStringRef, CFStringRef, CFStringCompareFlags);\n"
        "CFRange CFStringFind(CFStringRef, CFStringRef, CFStringCompareFlags);\n"
        "void CFStringReplace(CFMutableStringRef, CFRange, CFStringRef);\n"
        "Boolean CFStringGetCString(CFStringRef, char *, CFIndex, CFStringEncoding);\n"
        "Boolean CFStringGetFileSystemRepresentation(CFStringRef, char *, CFIndex);\n"
        "CFURLRef CFURLCreateWithString(CFAllocatorRef, CFStringRef, CFURLRef);\n"
        "CFStringRef CFURLCopyHostName(CFURLRef);\n"
        "CFStringRef CFURLCopyPath(CFURLRef);\n"
        "CFStringRef CFURLCopyQueryString(CFURLRef, CFStringRef);\n"
        "CFStringRef CFURLCreateStringByAddingPercentEscapes(CFAllocatorRef, CFStringRef, CFStringRef, CFStringRef, CFStringEncoding);\n"
        "CFStringRef CFURLCreateStringByReplacingPercentEscapesUsingEncoding(CFAllocatorRef, CFStringRef, CFStringRef, CFStringEncoding);\n"
        "CFURLRef CFURLCreateFromFileSystemRepresentation(CFAllocatorRef, const UInt8 *, CFIndex, Boolean);\n"
        "Boolean CFURLGetFileSystemRepresentation(CFURLRef, Boolean, UInt8 *, CFIndex);\n"
        "CFBundleRef CFBundleCreate(CFAllocatorRef, CFURLRef);\n"
        "CFBundleRef CFBundleGetMainBundle(void);\n"
        "CFStringRef CFBundleGetIdentifier(CFBundleRef);\n"
        "CFURLRef CFBundleCopyExecutableURL(CFBundleRef);\n"
        "Boolean CFPreferencesGetAppBooleanValue(CFStringRef, CFStringRef, Boolean *);\n"
        "CFPropertyListRef CFPropertyListCreateWithData(CFAllocatorRef, CFDataRef, CFOptionFlags, CFIndex *, CFErrorRef *);\n"
        "CFMutableDictionaryRef CFDictionaryCreateMutable(CFAllocatorRef, CFIndex, const CFDictionaryKeyCallBacks *, const CFDictionaryValueCallBacks *);\n"
        "CFMutableDictionaryRef CFDictionaryCreateMutableCopy(CFAllocatorRef, CFIndex, CFDictionaryRef);\n"
        "CFDictionaryRef CFDictionaryCreate(CFAllocatorRef, const void **, const void **, CFIndex, const CFDictionaryKeyCallBacks *, const CFDictionaryValueCallBacks *);\n"
        "const void *CFDictionaryGetValue(CFDictionaryRef, const void *);\n"
        "Boolean CFDictionaryContainsKey(CFDictionaryRef, const void *);\n"
        "void CFDictionarySetValue(CFMutableDictionaryRef, const void *, const void *);\n"
        "CFArrayRef CFArrayCreate(CFAllocatorRef, const void **, CFIndex, const CFArrayCallBacks *);\n"
        "CFIndex CFArrayGetCount(CFArrayRef);\n"
        "const void *CFArrayGetValueAtIndex(CFArrayRef, CFIndex);\n"
        "CFRunLoopRef CFRunLoopGetCurrent(void);\n"
        "SInt32 CFRunLoopRunInMode(CFStringRef, CFTimeInterval, Boolean);\n",
        encoding="utf-8",
    )

    compat_h = overlay_root / "compat_darwin.h"
    compat_h.write_text(
        "#pragma once\n#include <darwin.h>\n"
        "#ifndef _IOLBF\n#define _IOLBF 1\n#define _IONBF 2\n#define _IOFBF 0\n#endif\n"
        "#ifndef RTLD_LAZY\n#define RTLD_LAZY 0x1\n#define RTLD_NOW 0x2\n#endif\n"
        "#ifndef RTLD_LOCAL\n#define RTLD_LOCAL 0x4\n#define RTLD_GLOBAL 0x8\n#define RTLD_NOLOAD 0x10\n#endif\n"
        "#ifndef SO_NOSIGPIPE\n#define SO_NOSIGPIPE 0x1022\n#endif\n"
        "#ifndef SO_ERROR\n#define SO_ERROR 0x1007\n#endif\n"
        "#ifndef AF_UNSPEC\n#define AF_UNSPEC 0\n#endif\n"
        "#ifndef F_GETFL\n#define F_GETFL 3\n#endif\n"
        "#ifndef F_FULLFSYNC\n#define F_FULLFSYNC 51\n#endif\n"
        "#ifndef PTHREAD_CREATE_DETACHED\n#define PTHREAD_CREATE_DETACHED 2\n#endif\n"
        "int raise(int);\n"
        "char *fgets(char *, int, FILE *);\n"
        "int getsockopt(int, int, int, void *, socklen_t *);\n"
        "mode_t umask(mode_t);\n"
        "int pthread_attr_init(pthread_attr_t *);\n"
        "int pthread_attr_setdetachstate(pthread_attr_t *, int);\n"
        "int pthread_attr_setstacksize(pthread_attr_t *, size_t);\n"
        "int pthread_attr_destroy(pthread_attr_t *);\n"
        "#ifndef SOCK_DGRAM\n#define SOCK_DGRAM 2\n#endif\n"
        "#ifndef AF_INET\n#define AF_INET 2\n#endif\n"
        "#ifndef AF_INET6\n#define AF_INET6 30\n#endif\n"
        "#ifndef EPIPE\n#define EPIPE 32\n#endif\n"
        "#ifndef EWOULDBLOCK\n#define EWOULDBLOCK 35\n#endif\n"
        "#ifndef EINPROGRESS\n#define EINPROGRESS 36\n#endif\n"
        "#ifndef EAFNOSUPPORT\n#define EAFNOSUPPORT 47\n#endif\n"
        "#ifndef ECONNRESET\n#define ECONNRESET 54\n#endif\n"
        "#ifndef ENOTCONN\n#define ENOTCONN 57\n#endif\n"
        "#ifndef ETIMEDOUT\n#define ETIMEDOUT 60\n#endif\n"
        "#ifndef ECONNREFUSED\n#define ECONNREFUSED 61\n#endif\n"
        "int connect(int, const struct sockaddr *, socklen_t);\n"
        "ssize_t send(int, const void *, size_t, int);\n"
        "ssize_t recv(int, void *, size_t, int);\n"
        "#ifndef SEG_LINKEDIT\n#define SEG_LINKEDIT \"__LINKEDIT\"\n#define SEG_TEXT \"__TEXT\"\n#define SEG_DATA \"__DATA\"\n#endif\n"
        "#ifndef DISPATCH_TIME_NOW\n#define DISPATCH_TIME_NOW 0ULL\n#define DISPATCH_TIME_FOREVER (~0ULL)\n#endif\n"
        "#ifndef NSEC_PER_SEC\n#define NSEC_PER_SEC 1000000000ULL\n#define NSEC_PER_MSEC 1000000ULL\n#define NSEC_PER_USEC 1000ULL\n#endif\n"
        "struct uuid_command { uint32_t cmd; uint32_t cmdsize; uint8_t uuid[16]; };\n"
        "typedef void *dispatch_semaphore_t;\n"
        "typedef uint64_t dispatch_time_t;\n"
        "extern struct dispatch_queue_s { char _opaque[64]; } _dispatch_main_q;\n"
        "#ifndef dispatch_get_main_queue\n#define dispatch_get_main_queue() ((void *)&_dispatch_main_q)\n#endif\n"
        "dispatch_time_t dispatch_time(dispatch_time_t, int64_t);\n"
        "void dispatch_after_f(dispatch_time_t, void *, void *, void (*)(void *));\n"
        "dispatch_semaphore_t dispatch_semaphore_create(long);\n"
        "long dispatch_semaphore_wait(dispatch_semaphore_t, dispatch_time_t);\n"
        "long dispatch_semaphore_signal(dispatch_semaphore_t);\n"
        "char *realpath(const char *, char *);\n"
        "int asprintf(char **, const char *, ...);\n"
        "int getpeereid(int, uid_t *, gid_t *);\n"
        "int pthread_detach(pthread_t);\n"
        "int setvbuf(FILE *, char *, int, size_t);\n"
        "char *strndup(const char *, size_t);\n"
        "size_t strnlen(const char *, size_t);\n"
        "size_t strlcpy(char *, const char *, size_t);\n"
        "size_t strlcat(char *, const char *, size_t);\n"
        "char *strcasestr(const char *, const char *);\n"
        "void *memmem(const void *, size_t, const void *, size_t);\n"
        "uint32_t arc4random(void);\n"
        "void arc4random_buf(void *, size_t);\n"
        "uint32_t arc4random_uniform(uint32_t);\n"
        "uid_t geteuid(void);\n"
        "int setreuid(uid_t, uid_t);\n"
        "int setregid(gid_t, gid_t);\n",
        encoding="utf-8",
    )
    return sdk_dir, compat_h
