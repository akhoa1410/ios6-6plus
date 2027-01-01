#!/usr/bin/env python3
"""
scripts/_ramdisk_helper_n56.py
Helper Python cho scripts/03_build_ramdisk_n56.sh:
1. Giai nen RestoreRamDisk 10.2.1 (058-67088-028.dmg) tu IPSW N56AP va xac minh magic H+/HX.
2. Loc cac file arm64 tu ssh.tar.gz tuong thich dyld iOS 10.2.1 (LC_VERSION_MIN_IPHONEOS, khong co LC_BUILD_VERSION / libiosexec),
   va chuyen LC_BUILD_VERSION -> LC_VERSION_MIN_IPHONEOS (10.0) cho restored_external (SSHRD_Script).
3. Bien dich stub /usr/lib/libiconv.2.dylib (arm64-apple-ios10.0) bang clang + ld64.lld de tar/grep tren ramdisk du phu thuoc.
4. Nap vao ramdisk DMG qua binary hfsplus (luon rm truoc khi add de tranh loi invalid resource map tren decmpfs cua iOS 10),
   sau do kiem toan toan bo binary va dylib bang lief + n0ir/hfs.py.
"""
from __future__ import annotations

import argparse
import os
import stat
import struct
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import lief
import pyimg4

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "repos" / "n0ir"))
from n0ir import hfs, sign  # noqa: E402

FORBIDDEN_TOKENS = ("n66", "n66m", "n66ap", "n66map", "s8000", "s8003")

# Cac file goc cua Apple tren RestoreRamDisk 10.2.1 KHONG duoc ghi de (ngoai tru restored_external)
PRESERVE_STOCK_PATHS = {
    "bin/cat",
    "bin/expr",
    "bin/ln",
    "bin/mkdir",
    "bin/mv",
    "bin/rm",
    "sbin/apfs_hfs_convert",
    "sbin/fsck",
    "sbin/fsck_apfs",
    "sbin/fsck_hfs",
    "sbin/halt",
    "sbin/launchd",
    "sbin/mount",
    "sbin/mount_apfs",
    "sbin/mount_hfs",
    "sbin/newfs_apfs",
    "sbin/newfs_hfs",
    "sbin/reboot",
    "usr/sbin/asr",
    "usr/sbin/fdisk",
    "usr/sbin/hdik",
    "usr/sbin/nvram",
    "usr/sbin/syslogd",
}

# Danh sach whitelist cac tien ich can thiet tu ssh.tar.gz cho SSH Ramdisk N56AP
WANTED_FROM_SSHTAR = {
    "bin/bash",
    "bin/chmod",
    "bin/cp",
    "bin/date",
    "bin/dd",
    "bin/hostname",
    "bin/kill",
    "bin/launchctl",
    "bin/ls",
    "bin/pwd",
    "bin/rmdir",
    "bin/sh",
    "bin/sleep",
    "bin/stty",
    "bin/sync",
    "sbin/umount",
    "usr/bin/clear",
    "usr/bin/cut",
    "usr/bin/du",
    "usr/bin/false",
    "usr/bin/find",
    "usr/bin/grep",
    "usr/bin/gunzip",
    "usr/bin/gzip",
    "usr/bin/head",
    "usr/bin/hexdump",
    "usr/bin/id",
    "usr/bin/killall",
    "usr/bin/less",
    "usr/bin/login",
    "usr/bin/more",
    "usr/bin/passwd",
    "usr/bin/plconvert",
    "usr/bin/printf",
    "usr/bin/scp",
    "usr/bin/sed",
    "usr/bin/seq",
    "usr/bin/sftp",
    "usr/bin/split",
    "usr/bin/stat",
    "usr/bin/tail",
    "usr/bin/tar",
    "usr/bin/tee",
    "usr/bin/true",
    "usr/bin/uname",
    "usr/bin/wc",
    "usr/bin/which",
    "usr/bin/xargs",
    "usr/bin/xxd",
    "usr/lib/libncurses.5.4.dylib",
    "usr/lib/libncurses.5.dylib",
    "usr/lib/libncurses.6.dylib",
    "usr/lib/libncurses5.dylib",
    "usr/lib/libncursesw.5.dylib",
    "usr/lib/libncursesw5.dylib",
    "usr/lib/libresolv.9.dylib",
    "usr/libexec/sftp-server",
    "usr/local/bin/dbclient",
    "usr/local/bin/dropbear",
    "usr/local/bin/dropbearconvert",
    "usr/local/bin/dropbearkey",
    "usr/local/bin/ssh",
    "usr/sbin/chown",
    "usr/sbin/ioreg",
    "usr/sbin/kextstat",
    "usr/sbin/netstat",
    "usr/sbin/sysctl",
    "private/etc/profile",
    "private/etc/dropbear/dropbear_dss_host_key",
    "private/etc/dropbear/dropbear_ecdsa_host_key",
    "private/etc/dropbear/dropbear_rsa_host_key",
}


def extract_stock_ramdisk(ipsw_path: Path, member: str, out_dmg: Path) -> None:
    low = member.lower()
    for tok in FORBIDDEN_TOKENS:
        if tok in low:
            raise RuntimeError(f"[FATAL] Duong dan RestoreRamDisk chua chuoi cam '{tok}': {member}")

    with zipfile.ZipFile(ipsw_path, "r") as zf:
        im4p_bytes = zf.read(member)
    im4p = pyimg4.IM4P(im4p_bytes)
    if im4p.fourcc != "rdsk":
        raise RuntimeError(f"Sai fourcc RestoreRamDisk: {im4p.fourcc!r} != 'rdsk'")
    if im4p.payload.encrypted:
        raise RuntimeError("RestoreRamDisk iOS 10.2.1 bi ma hoa bat thuong!")

    raw_dmg = bytes(im4p.payload.output().data)
    magic = raw_dmg[0x400:0x402]
    if magic not in (b"H+", b"HX"):
        raise RuntimeError(f"[MAGIC FAIL] RestoreRamDisk khong co HFS+ magic H+/HX tai 0x400 (got {magic!r})")

    out_dmg.parent.mkdir(parents=True, exist_ok=True)
    out_dmg.write_bytes(raw_dmg)
    print(f"  [OK] Trich xuat {member} -> {out_dmg.name} ({len(raw_dmg)} B, HFS+ magic={magic.decode()})")


def build_libiconv_ios10(work_dir: Path, clang_bin: str, ld64_bin: str, ldid_bin: str) -> Path:
    src = work_dir / "libiconv_ios10.c"
    obj = work_dir / "libiconv_ios10.o"
    dylib = work_dir / "libiconv.2.dylib"
    sdk = ROOT_DIR / "repos" / "n0ir" / "tools" / "sdk"
    tbd = ROOT_DIR / "repos" / "n0ir" / "tools" / "ipod" / "symbols" / "libSystem_arm64.tbd"

    src.write_text(
        "#include <errno.h>\n"
        "#include <stddef.h>\n"
        "#include <string.h>\n"
        "typedef void *iconv_t;\n"
        "iconv_t iconv_open(const char *t, const char *f) { (void)t; (void)f; return (iconv_t)1; }\n"
        "size_t iconv(iconv_t c, char **ib, size_t *ibl, char **ob, size_t *obl) {\n"
        "    (void)c;\n"
        "    if (!ib || !*ib) return 0;\n"
        "    size_t n = *ibl < *obl ? *ibl : *obl;\n"
        "    memcpy(*ob, *ib, n);\n"
        "    *ib += n; *ibl -= n; *ob += n; *obl -= n;\n"
        "    if (*ibl > 0) { errno = 7; return (size_t)-1; }\n"
        "    return 0;\n"
        "}\n"
        "int iconv_close(iconv_t c) { (void)c; return 0; }\n"
        "iconv_t libiconv_open(const char *t, const char *f) { return iconv_open(t, f); }\n"
        "size_t libiconv(iconv_t c, char **ib, size_t *ibl, char **ob, size_t *obl) { return iconv(c, ib, ibl, ob, obl); }\n"
        "int libiconv_close(iconv_t c) { return iconv_close(c); }\n",
        encoding="utf-8",
    )
    subprocess.run(
        [
            clang_bin,
            "-nostdlibinc",
            "-isystem",
            str(sdk),
            "-target",
            "arm64-apple-ios10.0",
            "-Os",
            "-fno-stack-protector",
            "-c",
            str(src),
            "-o",
            str(obj),
        ],
        check=True,
    )
    subprocess.run(
        [
            ld64_bin,
            "-arch",
            "arm64",
            "-platform_version",
            "ios",
            "10.0.0",
            "10.0.0",
            "-no_adhoc_codesign",
            "-dylib",
            "-install_name",
            "/usr/lib/libiconv.2.dylib",
            "-compatibility_version",
            "7.0.0",
            "-current_version",
            "7.0.0",
            "-o",
            str(dylib),
            str(obj),
            str(tbd),
        ],
        check=True,
    )
    subprocess.run([ldid_bin, "-S", str(dylib)], check=True)
    return dylib


def convert_restored_external_ios10(sshtar_path: Path, work_dir: Path, ldid_bin: str) -> Path:
    with tarfile.open(sshtar_path, "r:gz") as tf:
        raw = tf.extractfile("./usr/local/bin/restored_external").read()

    data = sign.unsigned(raw)
    ncmds, sizeofcmds = struct.unpack_from("<II", data, 16)
    pos = 32
    cmds_blob = bytearray()
    for _ in range(ncmds):
        cmd, sz = struct.unpack_from("<II", data, pos)
        if cmd == 0x32:  # LC_BUILD_VERSION -> LC_VERSION_MIN_IPHONEOS (10.0.0)
            ver_10 = 10 << 16
            cmds_blob += struct.pack("<IIII", 0x25, 16, ver_10, ver_10)
        else:
            cmds_blob += data[pos : pos + sz]
        pos += sz

    old_end = 32 + sizeofcmds
    if len(cmds_blob) > old_end - 32:
        raise RuntimeError("Khong du cho chuyen doi LC_BUILD_VERSION tren restored_external")
    data[32:old_end] = cmds_blob.ljust(old_end - 32, b"\x00")
    struct.pack_into("<II", data, 16, ncmds, len(cmds_blob))

    out_re = work_dir / "restored_external.ios10"
    out_re.write_bytes(data)
    ent_plist = ROOT_DIR / "repos" / "n0ir" / "tools" / "ipod" / "entitlements" / "n0ir_installer.plist"
    subprocess.run([ldid_bin, f"-S{ent_plist}", str(out_re)], check=True)
    return out_re


def verify_macho_ios10(raw: bytes, rel_name: str) -> None:
    if raw[:4] != b"\xcf\xfa\xed\xfe":
        return
    b = lief.parse(list(raw))
    if b is None:
        raise RuntimeError(f"LIEF khong parse duoc Mach-O: {rel_name}")
    cmds = [str(c.command).split(".")[-1] for c in b.commands]
    for forbidden_lc in ("BUILD_VERSION", "DYLD_CHAINED_FIXUPS", "DYLD_EXPORTS_TRIE"):
        if forbidden_lc in cmds:
            raise RuntimeError(f"{rel_name} chua load command iOS 12+ ({forbidden_lc}), dyld 10.2.1 se tu choi!")
    for lib in b.libraries:
        if "iosexec" in lib.name:
            raise RuntimeError(f"{rel_name} phu thuoc libiosexec ({lib.name}) khong tuong thich iOS 10.2.1!")


def hfs_run(hfsplus_bin: str, dmg_path: Path, *args: str, check: bool = True) -> None:
    subprocess.run(
        [hfsplus_bin, str(dmg_path), *args],
        check=check,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL if not check else None,
    )


def populate_and_audit_ramdisk(
    dmg_path: Path,
    sshtar_path: Path,
    hfsplus_bin: str,
    clang_bin: str,
    ld64_bin: str,
    ldid_bin: str,
    work_dir: Path,
) -> None:
    # Grow ramdisk len dung 96 MiB = 100663296 bytes (boi so chan cua 4096-byte HFS+ allocation block!)
    # Luu y: neu dung so le khong chia het cho 4096 (nhu 96000000), Alternate Volume Header o EOF-1024 se lech va fsck.hfsplus bao loi ma 8!
    hfs_run(hfsplus_bin, dmg_path, "grow", str(96 * 1024 * 1024))

    stage_dir = work_dir / "stage_files"
    stage_dir.mkdir(parents=True, exist_ok=True)

    # Chi tao cac thu muc CHUA ton tai (libxpwn hfsplus mkdir tren thu muc da co se tang nham directory item count!)
    existing_dirs: set[str] = set()
    img0 = hfs.Image(str(dmg_path))
    try:
        vol0 = hfs.Volume(img0)
        for cand_d in (
            "usr/local",
            "usr/local/bin",
            "usr/libexec",
            "private/etc/dropbear",
            "private/var/root",
            "private/var/run",
            "private/var/log",
        ):
            try:
                vol0.entry(cand_d)
                existing_dirs.add(cand_d)
            except Exception:
                pass
    finally:
        img0.close()

    for d in (
        "usr/local",
        "usr/local/bin",
        "usr/libexec",
        "private/etc/dropbear",
        "private/var/root",
        "private/var/run",
        "private/var/log",
    ):
        if d not in existing_dirs:
            hfs_run(hfsplus_bin, dmg_path, "mkdir", d)

    def put_file(local_file: Path, dst_rel: str, mode_oct: str = "100755") -> None:
        # Theo ios6-iphone5s/build-ramdisk.sh: luon rm truoc khi add de khong hong decmpfs resource map
        hfs_run(hfsplus_bin, dmg_path, "rm", dst_rel, check=False)
        hfs_run(hfsplus_bin, dmg_path, "add", str(local_file), dst_rel)
        hfs_run(hfsplus_bin, dmg_path, "chmod", mode_oct, dst_rel)
        hfs_run(hfsplus_bin, dmg_path, "chown", "0", "0", dst_rel)

    # 1. Bien dich va cai /usr/lib/libiconv.2.dylib (iOS 10.0 arm64)
    libiconv_path = build_libiconv_ios10(work_dir, clang_bin, ld64_bin, ldid_bin)
    verify_macho_ios10(libiconv_path.read_bytes(), "usr/lib/libiconv.2.dylib")
    put_file(libiconv_path, "usr/lib/libiconv.2.dylib", "100755")

    # 2. Chuyen doi va cai /usr/local/bin/restored_external (SSHRD USB mux + dropbear listener port 22)
    re_ios10 = convert_restored_external_ios10(sshtar_path, work_dir, ldid_bin)
    verify_macho_ios10(re_ios10.read_bytes(), "usr/local/bin/restored_external")
    put_file(re_ios10, "usr/local/bin/restored_external", "100755")

    # 3. Cai cac file whitelist tu ssh.tar.gz
    installed_count = 0
    with tarfile.open(sshtar_path, "r:gz") as tf:
        members_by_rel = {m.name.lstrip("./"): m for m in tf.getmembers()}
        for rel in sorted(WANTED_FROM_SSHTAR):
            if rel in PRESERVE_STOCK_PATHS:
                continue
            m = members_by_rel.get(rel)
            if m is None or not m.isfile():
                raise RuntimeError(f"Khong tim thay file '{rel}' trong {sshtar_path}")
            raw = tf.extractfile(m).read()
            verify_macho_ios10(raw, rel)
            tmp_f = stage_dir / rel.replace("/", "__")
            tmp_f.write_bytes(raw)
            is_exec = bool(m.mode & 0o111) or rel.endswith(".dylib")
            # Re-sign ad-hoc neu la Mach-O 64-bit chua co chu ky hop le
            if raw[:4] == b"\xcf\xfa\xed\xfe":
                b = lief.parse(list(raw))
                cmds = [str(c.command).split(".")[-1] for c in b.commands]
                if "CODE_SIGNATURE" not in cmds:
                    subprocess.run([ldid_bin, "-S", str(tmp_f)], check=True)
            put_file(tmp_f, rel, "100755" if is_exec else "100644")
            installed_count += 1

    print(f"  [OK] Da nap libiconv.2.dylib + restored_external (iOS 10.0) + {installed_count} file cong cu SSH vao ramdisk")

    # 4. Kiem toan doc lap toan bo ramdisk bang n0ir.hfs + lief
    img = hfs.Image(str(dmg_path))
    try:
        vol = hfs.Volume(img)
        must_exist = (
            "sbin/launchd",
            "sbin/newfs_hfs",
            "sbin/mount_hfs",
            "sbin/fsck_hfs",
            "sbin/umount",
            "sbin/reboot",
            "usr/sbin/asr",
            "usr/sbin/fdisk",
            "usr/sbin/sysctl",
            "bin/sh",
            "bin/bash",
            "bin/dd",
            "bin/cat",
            "usr/bin/tar",
            "usr/bin/gzip",
            "usr/bin/xxd",
            "usr/bin/stat",
            "usr/lib/libiconv.2.dylib",
            "usr/local/bin/dropbear",
            "usr/local/bin/restored_external",
            "private/etc/dropbear/dropbear_rsa_host_key",
        )
        for req in must_exist:
            e = vol.entry(req)
            raw = vol.read(e)
            if raw[:4] == b"\xcf\xfa\xed\xfe":
                verify_macho_ios10(raw, req)
                b = lief.parse(list(raw))
                for dep in b.libraries:
                    dep_rel = dep.name.lstrip("/")
                    try:
                        vol.entry(dep_rel)
                    except Exception as exc:
                        raise RuntimeError(f"[AUDIT FAIL] {req} thieu dylib phu thuoc /{dep_rel} tren ramdisk!") from exc
        print(f"  [OK] LIEF + HFS+ Audit PASS: {len(must_exist)} cong cu cot loi & 100% dylib phu thuoc hop le cho iOS 10.2.1!")
    finally:
        img.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ipsw", required=True)
    ap.add_argument("--member", required=True)
    ap.add_argument("--sshtar", required=True)
    ap.add_argument("--work-dir", required=True)
    ap.add_argument("--out-dmg", required=True)
    ap.add_argument("--hfsplus-bin", required=True)
    ap.add_argument("--clang-bin", required=True)
    ap.add_argument("--ld64-bin", required=True)
    ap.add_argument("--ldid-bin", required=True)
    args = ap.parse_args()

    work_dir = Path(args.work_dir)
    out_dmg = Path(args.out_dmg)
    extract_stock_ramdisk(Path(args.ipsw), args.member, out_dmg)
    populate_and_audit_ramdisk(
        out_dmg,
        Path(args.sshtar),
        args.hfsplus_bin,
        args.clang_bin,
        args.ld64_bin,
        args.ldid_bin,
        work_dir,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
