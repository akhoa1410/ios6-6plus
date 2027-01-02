#!/usr/bin/env python3
"""
scripts/_rootfs_helper_n56.py
Bo dung RootFS lai iOS 6.1.4 + Firmware thuan N56AP + Giao dien 5.5" (1080x1920 / 360x640pt @3x)
cho iPhone 6 Plus (iPhone7,1 / N56AP, Apple A8 T7000, Hardware Page Size 4 KB, no-SEP).

Duoc goi boi scripts/06_build_rootfs_n56.sh. Khong dung bat ky lenh doc quyen macOS nao.
Ho tro:
  - Ap dung chon loc DoubleSix A8 overlay (GPU PowerVR GX6450, H6ISP Athena IMX237, H264H2 FFmpeg,
    skeuse_mtlcd, skeuse_vtd, skeuse_wifiloader, doublesix_oscar, libSkeuSECompat, BT/GPS/Tweaks)
    bang SKR1 thuan Python va SKZ1 qua /usr/bin/zstd -d -D.
  - Loai bo 100% thanh phan N61 (4.7"), N66/N66m (6s Plus A9), N71 (6s A9), 16KB hacks.
  - Khoi phuc 100% 4KB page size tren dyld_shared_cache_armv7s (cache_4k_5s.py 11/11 sites)
    va doi dinh danh board -> N56\0 (CoreLocation, CoreMotion, locationd, VirtualAudio).
  - Loc cung whitelist firmware thuan N56AP tu 058-66993-028.dmg (Wi-Fi BCM4345 Barbera,
    Bluetooth Barbera + 21a4d740..., N56.mtprops, M8 Oscar, Audio/MediaToolbox N56, ColorSync).
  - Giao dien 5.5" (1080x1920 / 360x640pt @3x): SkeuseFullScreen.dylib (N56), linen CgBI->PNG
    thuan Python/Pillow (khong dung sips), iris 720x1280, CA_DISABLE_DETACHED=1.
  - OpenSSH root bat san ngay tu lan boot dau (ke ca offline 100%), TLS hien dai (skeuse_tlsd +
    TrustStore.sqlite3 + cacert.pem), libA5sLockbot, libA5sInstall, OTA block, fstab LwVM no-SEP.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import plistlib
import re
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
if "/usr/lib/python3/dist-packages" not in sys.path:
    sys.path.append("/usr/lib/python3/dist-packages")

OVERLAY_TAR = ROOT / "repos/DoubleSix/release/overlay.tar"
N56_BINS = ROOT / "work/n56_bins"
N0IR_SSH_DIR = ROOT / "repos/n0ir/vendor/ssh"
SKEUSE_TRUSTSTORE = ROOT / "repos/Skeuse/deploy/rootcas/TrustStore.sqlite3"
SKEUSE_CACERT = ROOT / "repos/Skeuse/deploy/skeuse_tlsd/cacert.pem"
A5S_WIFI_DHCP_SH = ROOT / "repos/ios6-iphone5s/device/a5s_wifi_dhcp.sh"
A5S_WIFI_DHCP_PLIST = ROOT / "repos/ios6-iphone5s/device/com.a5s.wifi-dhcp.plist"

N56_BT_PRODUCT_ID = "21a4d740953b746cec1360a18c6ad1bcff246dd0"

# 11 vi tri 16KB -> 4KB tu repos/ios6-iphone5s/tools/cache_4k_5s.py
DSC_4K_SITES = (
    (0x0F202EA, "4ff44042", "4ff40052", "CoreData trampoline size"),
    (
        0x0F20304,
        "0998810b023189030a9130464ff4804245f15ae9d0b921466ff30d01002007aa08ab8de841000291012103910493059206900aa94ff480420023304645f14ce920b904f440510a98084400e000200a90",
        "09984ff4805200f5805130460a9145f15ce938b1099930464ff4805245f154e9002030e024f00101002007aa08ab01248de8410002910aa903940493002305924ff480520690304645f146e90028e1d1",
        "CoreData trampoline allocator",
    ),
    (0x0F20376, "a1f58042", "a1f58052", "CoreData slot offset"),
    (0x0FE0006, "001f", "401e", "CoreData template 0"),
    (0x0FE100A, "001f", "401e", "CoreData template 1"),
    (0x2DB5176, "43f6ff7a", "40f6ff7a", "QuartzCore shmem mask 1"),
    (0x2DB518C, "6ff30d02", "6ff30b02", "QuartzCore shmem mask 2"),
    (0x2DB5194, "6ff30d06", "6ff30b06", "QuartzCore shmem mask 3"),
    (0x51B4224, "0109a0e31eff2fe1", "04c09fe50cc08fe0", "JavaScriptCore getpagesize"),
)
DSC_4K_OBJC = ((0x8E73C00, 0x600), (0x8E75000, 0x40), (0x8E76000, 0x40))

# 3 cum patch 750x1334 (N61 4.7") trong DSC cua DoubleSix -> BO QUA de giu chuan 5.5"
DSC_SKIP_N61_RUNS = {0x03CDDF05, 0x0640FCA1, 0x0A31D450}

# Stock hashes tu repos/Skeuse/tools/port_rootfs_6s.py
LINEN_SPECS = {
    "FolderSwitcherBG-568h@2x~iphone.png": (
        "327f2c5837fe1aee7e13ba2f4a13d1dc6650b58390e305df755cd41f3e0ef399",
        (720, 834),
        (1080, 1251),  # 3x panel pixels on 5.5" N56AP
    ),
    "BulletinListLinen-568h@2x.png": (
        "1f03fc44f0aae174e302f13ba1f77593b6780c626c2ac5ce096ed8b139d2d047",
        (1280, 1280),
        None,
    ),
}
IRIS_TALL_NAME = "PLCameraClosedIrisSmall-Portrait-568h@2x.png"
IRIS_NAME = "PLCameraClosedIrisSmall-Portrait@2x.png"

# Danh sach N61 / 4.7" / 16KB / GPT trong DoubleSix overlay bi BO QUA khi ap dung len N56AP
SKIP_OVERLAY_PATTERNS = (
    re.compile(r"(^|/)N61(\.|/|AP|DEV)", re.I),
    re.compile(r"iPhone7,2\.plist$", re.I),
    re.compile(r"-667h-375w"),
    re.compile(r"tempranillo", re.I),
    re.compile(r"172a43569a472d69a2e455635e5592b4c42ab4d1", re.I),
    re.compile(r"^Library/MobileSubstrate/DynamicLibraries/DoubleSix\.(dylib|plist)$"),
    re.compile(r"^Library/PreferenceBundles/DoubleSix\.bundle(/|$)"),
    re.compile(r"^Library/PreferenceLoader/Preferences/DoubleSix\.plist$"),
    re.compile(r"^usr/lib/skeuse_vsyncfill\.dylib$"),
    re.compile(r"^usr/libexec/doublesix_fbhold$"),
    re.compile(r"^private/etc/fstab$"),
    re.compile(r"^private/etc/apt/sources\.list\.d/doublesix\.list$"),
    re.compile(r"^Library/LaunchDaemons/com\.openssh\.sshd\.plist$"),
    re.compile(r"^System/Library/LaunchDaemons/com\.apple\.ubd\.plist$"),
)

# HCD Bluetooth Barbera trong iOS 10.2.1 BlueTool (iPhone 6 Plus N56AP)
BARBERA_HCDS = (
    ("BCM4345B0_37.4MHz_Barbera_Murata.hcd", 0x1550FC, 88176, "ba939d6e"),
    ("BCM4345B0_37.4MHz_Barbera_TDK.hcd", 0x16A96D, 88169, "77cb53b9"),
    ("BCM4345B0_37.4MHz_Barbera_USI.hcd", 0x1801D7, 88169, "73d93d99"),
)


def find_tool(name: str) -> str | None:
    for cand in (ROOT / "work/tools_bin" / name, Path("/usr/bin") / name, Path("/usr/local/bin") / name):
        if cand.exists() and os.access(cand, os.X_OK):
            return str(cand)
    p = shutil.which(name)
    return p if p and os.access(p, os.X_OK) else None


LDID_BIN = find_tool("ldid")
ZSTD_BIN = find_tool("zstd")


def sha1_bytes(b: bytes) -> str:
    return hashlib.sha1(b).hexdigest()


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def norm_rel(p: str) -> str:
    while p.startswith("./"):
        p = p[2:]
    return p.strip("/")


def canon_pkg_path(p: str) -> str:
    p = norm_rel(p)
    return "private/" + p if p.startswith(("etc/", "var/", "tmp/")) else p


def apply_runs(src: bytes, blob: bytes, skip_offsets: set[int] | None = None) -> bytes:
    assert blob[:4] == b"SKR1", f"Not SKR1 blob: {blob[:4]!r}"
    out = bytearray(src)
    p = 4
    n_blob = len(blob)
    while p < n_blob:
        o, n = struct.unpack_from("<QI", blob, p)
        p += 12
        if not skip_offsets or o not in skip_offsets:
            out[o : o + n] = blob[p : p + n]
        p += n
    return bytes(out)


def apply_zstd_delta(src: bytes, blob: bytes, work_tmp: Path) -> bytes:
    assert blob[:4] == b"SKZ1", f"Not SKZ1 blob: {blob[:4]!r}"
    try:
        import zstandard  # type: ignore

        d = zstandard.ZstdCompressionDict(src, dict_type=zstandard.DICT_TYPE_RAWCONTENT)
        return zstandard.ZstdDecompressor(dict_data=d, max_window_size=1 << 31).decompress(
            blob[4:], max_output_size=1 << 31
        )
    except ImportError:
        pass
    if not ZSTD_BIN:
        raise RuntimeError("Thieu ca Python zstandard lan /usr/bin/zstd de giai nen SKZ1 delta")
    src_f = work_tmp / "zdict.bin"
    in_f = work_tmp / "zdata.zst"
    out_f = work_tmp / "zout.bin"
    src_f.write_bytes(src)
    in_f.write_bytes(blob[4:])
    r = subprocess.run(
        [ZSTD_BIN, "-d", "-f", "-q", "--long=31", "-D", str(src_f), str(in_f), "-o", str(out_f)],
        capture_output=True,
    )
    if r.returncode != 0:
        raise RuntimeError(f"zstd decompress failed: {r.stderr.decode(errors='replace')}")
    return out_f.read_bytes()


def apply_delta(src: bytes, blob: bytes, work_tmp: Path, skip_offsets: set[int] | None = None) -> bytes:
    if blob[:4] == b"SKR1":
        return apply_runs(src, blob, skip_offsets=skip_offsets)
    if blob[:4] == b"SKZ1":
        return apply_zstd_delta(src, blob, work_tmp)
    raise RuntimeError(f"Unknown delta magic: {blob[:4]!r}")


def resign_preserving_entitlements(path: Path, ident: str) -> None:
    """Ky lai ad-hoc Mach-O (dung ldid neu co, giu nguyen entitlements)."""
    if LDID_BIN:
        r_ent = subprocess.run([LDID_BIN, "-e", str(path)], capture_output=True)
        ent = r_ent.stdout if r_ent.returncode == 0 and b"<plist" in r_ent.stdout else b""
        if ent:
            with tempfile.NamedTemporaryFile(delete=False) as tf:
                tf.write(ent)
                ent_p = tf.name
            try:
                subprocess.run([LDID_BIN, f"-S{ent_p}", f"-I{ident}", str(path)], check=True, capture_output=True)
            finally:
                os.unlink(ent_p)
        else:
            subprocess.run([LDID_BIN, "-S", f"-I{ident}", str(path)], check=True, capture_output=True)
    else:
        from _build_n56_bins import adhoc_sign_macho

        adhoc_sign_macho(path, ident)


def load_deb_packages(pkg_dirs: list[Path]) -> tuple[dict[str, bytes], list[Path]]:
    """Doc cac goi .deb vao bo nho: {sha1: bytes} va danh sach file .deb da tim thay."""
    files_by_sha1: dict[str, bytes] = {}
    deb_paths: list[Path] = []
    seen_names: set[str] = set()
    for d in pkg_dirs:
        if not d.is_dir():
            continue
        for deb in sorted(d.glob("*.deb")):
            if deb.name in seen_names:
                continue
            seen_names.add(deb.name)
            deb_paths.append(deb)
            b = deb.read_bytes()
            if b[:8] != b"!<arch>\n":
                continue
            o = 8
            while o + 60 <= len(b):
                name = b[o : o + 16].decode("latin1").strip(" /")
                size = int(b[o + 48 : o + 58].decode("latin1").strip())
                payload = b[o + 60 : o + 60 + size]
                if ".tar" in name:
                    try:
                        with tarfile.open(fileobj=io.BytesIO(payload)) as tf:
                            for m in tf.getmembers():
                                if m.isreg():
                                    ef = tf.extractfile(m)
                                    if ef is not None:
                                        data = ef.read()
                                        files_by_sha1[sha1_bytes(data)] = data
                    except Exception:
                        pass
                o += 60 + size + (size % 2)
    return files_by_sha1, deb_paths


def extract_deb_to_root(deb: Path, dst_root: Path, owners: dict) -> int:
    """Giai nen truc tiep data.tar.* cua goi .deb (OpenSSH/OpenSSL offline) vao dst_root."""
    b = deb.read_bytes()
    if b[:8] != b"!<arch>\n":
        return 0
    o = 8
    count = 0
    while o + 60 <= len(b):
        name = b[o : o + 16].decode("latin1").strip(" /")
        size = int(b[o + 48 : o + 58].decode("latin1").strip())
        payload = b[o + 60 : o + 60 + size]
        if name.startswith("data.tar"):
            with tarfile.open(fileobj=io.BytesIO(payload)) as tf:
                for m in tf.getmembers():
                    rel = canon_pkg_path(m.name)
                    if not rel or rel == ".":
                        continue
                    target = dst_root / rel
                    if m.isdir():
                        target.mkdir(parents=True, exist_ok=True)
                        owners.setdefault(rel, [m.uid, m.gid, m.mode & 0o7777, stat.S_IFDIR])
                    elif m.issym():
                        target.parent.mkdir(parents=True, exist_ok=True)
                        if target.is_symlink() or target.exists():
                            if not target.is_dir() or target.is_symlink():
                                target.unlink()
                        if not target.exists():
                            os.symlink(m.linkname, target)
                            owners[rel] = [0, 0, 0o755, stat.S_IFLNK]
                    elif m.isreg():
                        target.parent.mkdir(parents=True, exist_ok=True)
                        ef = tf.extractfile(m)
                        if ef is not None:
                            if target.is_symlink() or target.exists():
                                target.unlink()
                            target.write_bytes(ef.read())
                            mode = m.mode & 0o7777
                            os.chmod(target, mode)
                            owners[rel] = [m.uid, m.gid, mode, stat.S_IFREG]
                            count += 1
        o += 60 + size + (size % 2)
    return count


def decode_cgbi_png_bytes(raw: bytes):
    """Giai ma Apple CgBI PNG hoac PNG chuan sang PIL RGBA Image (khong can sips macOS)."""
    from PIL import Image

    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        return Image.open(io.BytesIO(raw)).convert("RGBA")
    pos = 8
    chunks: dict[bytes, bytes] = {}
    is_cgbi = False
    idat = bytearray()
    while pos + 8 <= len(raw):
        length, ctype = struct.unpack_from(">I4s", raw, pos)
        cdata = raw[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if ctype == b"CgBI":
            is_cgbi = True
        elif ctype == b"IDAT":
            idat.extend(cdata)
        elif ctype == b"IEND":
            break
        else:
            chunks[ctype] = cdata
    if not is_cgbi:
        return Image.open(io.BytesIO(raw)).convert("RGBA")

    w0, h0, bit_depth, color_type, _c, _f, _i = struct.unpack(">IIBBBBB", chunks[b"IHDR"])
    bpp = {2: 3, 6: 4, 4: 2, 0: 1}[color_type] * (bit_depth // 8)
    raw_img = zlib.decompress(bytes(idat), -15)
    stride = w0 * bpp

    def paeth(a: int, b: int, c: int) -> int:
        p = a + b - c
        pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
        return a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)

    rows = bytearray()
    prev = bytearray(stride)
    idx = 0
    for _y in range(h0):
        ftype = raw_img[idx]
        idx += 1
        row = bytearray(raw_img[idx : idx + stride])
        idx += stride
        if ftype == 1:
            for x in range(bpp, stride):
                row[x] = (row[x] + row[x - bpp]) & 0xFF
        elif ftype == 2:
            for x in range(stride):
                row[x] = (row[x] + prev[x]) & 0xFF
        elif ftype == 3:
            for x in range(stride):
                a = row[x - bpp] if x >= bpp else 0
                row[x] = (row[x] + ((a + prev[x]) >> 1)) & 0xFF
        elif ftype == 4:
            for x in range(stride):
                a = row[x - bpp] if x >= bpp else 0
                b = prev[x]
                c = prev[x - bpp] if x >= bpp else 0
                row[x] = (row[x] + paeth(a, b, c)) & 0xFF
        prev = row
        if color_type == 6:
            for x in range(0, stride, 4):
                bl, g, r, a = row[x], row[x + 1], row[x + 2], row[x + 3]
                if 0 < a < 255:
                    r = min(255, (r * 255 + a // 2) // a)
                    g = min(255, (g * 255 + a // 2) // a)
                    bl = min(255, (bl * 255 + a // 2) // a)
                row[x], row[x + 1], row[x + 2], row[x + 3] = r, g, bl, a
        elif color_type == 2:
            for x in range(0, stride, 3):
                row[x], row[x + 2] = row[x + 2], row[x]
        rows.extend(row)
    mode = {6: "RGBA", 2: "RGB", 4: "LA", 0: "L"}[color_type]
    return Image.frombytes(mode, (w0, h0), bytes(rows)).convert("RGBA")


def expand_linen_cgbi(png: bytes, width: int, height: int) -> bytes:
    """Mo rong van vai linen tu CgBI PNG goc 6.1.4 (ke thua tu Skeuse port_rootfs_6s.py)."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    out = bytearray(png[:8])
    pos = 8
    compressed = bytearray()
    w = h = 0
    while pos < len(png):
        size, kind = struct.unpack_from(">I4s", png, pos)
        data = png[pos + 8 : pos + 8 + size]
        pos += size + 12
        if kind == b"IHDR":
            w, h = struct.unpack_from(">II", data)
            out += chunk(kind, struct.pack(">II", width, height) + data[8:])
        elif kind == b"IDAT":
            compressed += data
        elif kind not in (b"iDOT", b"IEND"):
            out += chunk(kind, data)

    raw = zlib.decompress(bytes(compressed), -15)
    stride = 1 + 4 * w
    pad = (width - w) // 2
    rows: list[bytes] = []
    for i in range(0, len(raw), stride):
        pixels = memoryview(raw)[i + 1 : i + stride].cast("I")
        rows.append(bytes(pixels[:pad][::-1]) + bytes(pixels) + bytes(pixels[-pad:][::-1]))

    if height > h:
        strip = rows[-(height - h) :]

        def mean(lines: list[bytes], ch: int) -> float:
            return sum(sum(row[ch::4]) for row in lines) / (len(lines) * width)

        offsets = [round(mean(rows[-16:], c) - mean(strip[:16], c)) for c in range(3)]
        tables = [bytes(max(0, min(255, v + delta)) for v in range(256)) for delta in offsets]
        for row in strip:
            extended = bytearray(row)
            for c, table in enumerate(tables):
                extended[c::4] = row[c::4].translate(table)
            rows.append(bytes(extended))

    enc = zlib.compressobj(wbits=-15)
    stream = enc.compress(b"".join(b"\0" + row for row in rows)) + enc.flush()
    for i in range(0, len(stream), 32768):
        out += chunk(b"IDAT", stream[i : i + 32768])
    return bytes(out + chunk(b"IEND", b""))


def resample_png_bytes(png_bytes: bytes, width: int, height: int) -> bytes:
    """Chuyen CgBI/PNG -> PNG chuan kich thuoc width x height bang Pillow (khong can sips)."""
    from PIL import Image

    im = decode_cgbi_png_bytes(png_bytes)
    im = im.resize((width, height), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def should_skip_overlay(rel: str) -> bool:
    return any(rx.search(rel) for rx in SKIP_OVERLAY_PATTERNS)


def put_file(dst: Path, owners: dict, rel: str, data: bytes, mode: int = 0o644, uid: int = 0, gid: int = 0) -> None:
    p = dst / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.is_symlink() or p.exists():
        p.unlink()
    p.write_bytes(data)
    os.chmod(p, mode)
    owners[rel] = [uid, gid, mode, stat.S_IFREG]


def put_symlink(dst: Path, owners: dict, rel: str, target: str) -> None:
    p = dst / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.is_symlink() or p.exists():
        if p.is_dir() and not p.is_symlink():
            shutil.rmtree(p)
        else:
            p.unlink()
    os.symlink(target, p)
    owners[rel] = [0, 0, 0o755, stat.S_IFLNK]


def read_src_from_roots(roots: dict, src: str, ranges: list[list[int]] | None = None) -> bytes | None:
    kind, rel = src.split(":", 1)
    if kind == "package":
        return roots["package"].get(rel)
    base: Path = roots[kind]
    p = base / rel
    if not p.exists():
        return None
    if ranges:
        out = bytearray()
        with p.open("rb") as fh:
            for o, n in ranges:
                fh.seek(o)
                out.extend(fh.read(n))
        return bytes(out)
    b = p.read_bytes()
    if rel.endswith(".gz") and b[:2] == b"\x1f\x8b":
        return gzip.decompress(b)
    return b


def layer2_apply_overlay_and_4k_dsc(
    ios6: Path,
    ios10: Path,
    dst: Path,
    owners: dict,
    pkg_files: dict[str, bytes],
    work_tmp: Path,
    has_cydia: bool = False,
) -> dict:
    """Ap dung chon loc DoubleSix A8 overlay, khoi phuc 4KB DSC va doi board -> N56."""
    print("[L2] Applying selective A8 DoubleSix overlay (excluding N61/16KB/GPT)...")
    stats = {"whole": 0, "delta": 0, "copy10": 0, "copy_pkg": 0, "skipped_n61": 0, "skipped_pkg": 0}
    roots = {"ios6": ios6, "ios10": ios10, "package": pkg_files}

    with tarfile.open(OVERLAY_TAR) as tf:
        manifest = json.load(tf.extractfile("manifest.json"))
        # Xoa cac file trong deletes
        for drel in manifest.get("deletes", []):
            dp = dst / norm_rel(drel)
            if dp.is_symlink() or dp.is_file():
                dp.unlink()
                owners.pop(norm_rel(drel), None)

        for e in manifest["entries"]:
            rel = norm_rel(e["p"])
            if not rel or rel == ".":
                continue
            if should_skip_overlay(rel):
                stats["skipped_n61"] += 1
                continue

            et = e.get("t", "f")
            how = e.get("how")
            uid, gid, mode = int(e.get("u", 0)), int(e.get("g", 0)), int(e.get("m", 0o644))

            if et == "d":
                (dst / rel).mkdir(parents=True, exist_ok=True)
                owners[rel] = [uid, gid, mode, stat.S_IFDIR]
                continue
            if et == "l":
                to = e.get("l") or e.get("to") or e.get("link")
                if to:
                    # Bo qua symlink cua goi Cydia/BigBoss neu chay offline (khong co --download-cydia)
                    if not has_cydia and rel.startswith(("Applications/Cydia.app/", "Library/Frameworks/CydiaSubstrate.framework/")):
                        stats["skipped_pkg"] += 1
                        continue
                    put_symlink(dst, owners, rel, to)
                    owners[rel] = [uid, gid, mode, stat.S_IFLNK]
                continue
            if et == "h":
                to = norm_rel(e.get("l") or e.get("to") or "")
                if to and (dst / to).exists():
                    tp = dst / rel
                    tp.parent.mkdir(parents=True, exist_ok=True)
                    if tp.exists() or tp.is_symlink():
                        tp.unlink()
                    os.link(dst / to, tp)
                    owners[rel] = [uid, gid, mode, stat.S_IFREG]
                continue

            if how == "same":
                # Giu nguyen file iOS 6.1.4 da copy o Lop 1, cap nhat owner/mode chuan
                owners[rel] = [uid, gid, mode, stat.S_IFREG]
                continue

            if how == "whole":
                blob = tf.extractfile(f"blobs/{e['blob']}").read()
                put_file(dst, owners, rel, blob, mode=mode, uid=uid, gid=gid)
                stats["whole"] += 1
                continue

            if how == "copy":
                src = e["src"]
                data = read_src_from_roots(roots, src, e.get("ranges"))
                if data is None:
                    if src.startswith("package:"):
                        stats["skipped_pkg"] += 1
                        continue
                    raise RuntimeError(f"Missing copy source {src} for {rel}")
                put_file(dst, owners, rel, data, mode=mode, uid=uid, gid=gid)
                if src.startswith("ios10:"):
                    stats["copy10"] += 1
                elif src.startswith("package:"):
                    stats["copy_pkg"] += 1
                continue

            if how == "delta":
                src = e["src"]
                base_data = read_src_from_roots(roots, src, e.get("ranges"))
                if base_data is None:
                    if src.startswith("package:"):
                        stats["skipped_pkg"] += 1
                        continue
                    raise RuntimeError(f"Missing delta base {src} for {rel}")
                blob = tf.extractfile(f"blobs/{e['blob']}").read()
                skip_offs = DSC_SKIP_N61_RUNS if rel.endswith("dyld_shared_cache_armv7s") else None
                out_data = apply_delta(base_data, blob, work_tmp, skip_offsets=skip_offs)
                put_file(dst, owners, rel, out_data, mode=mode, uid=uid, gid=gid)
                stats["delta"] += 1
                continue

            if how == "slice":
                # Chi co Tempranillo BT HCD trong overlay; da bi loc boi SKIP_OVERLAY_PATTERNS
                stats["skipped_n61"] += 1
                continue

    print(
        f"  [OK] Overlay applied: whole={stats['whole']}, delta={stats['delta']}, "
        f"ios10_copy={stats['copy10']}, pkg_copy={stats['copy_pkg']}, "
        f"skipped_n61={stats['skipped_n61']}, skipped_offline_pkg={stats['skipped_pkg']}"
    )

    # ---- Khoi phuc 100% 4KB Hardware Page Size tren dyld_shared_cache_armv7s ----
    print("[L2] Restoring 4KB page size (11/11 sites) & patching board ID -> N56 in DSC/locationd/VirtualAudio...")
    dsc_rel = "System/Library/Caches/com.apple.dyld/dyld_shared_cache_armv7s"
    dsc_p = dst / dsc_rel
    stock_dsc_p = ios6 / dsc_rel
    restored = 0
    with dsc_p.open("r+b") as f, stock_dsc_p.open("rb") as sf:
        for off, hex16, hex4, desc in DSC_4K_SITES:
            b16, b4 = bytes.fromhex(hex16), bytes.fromhex(hex4)
            f.seek(off)
            cur = f.read(len(b4))
            if cur == b16:
                f.seek(off)
                f.write(b4)
                restored += 1
            elif cur != b4:
                raise RuntimeError(f"DSC 4K restore mismatch at {off:#x} ({desc}): got {cur.hex()}")
        for off, sz in DSC_4K_OBJC:
            sf.seek(off)
            orig = sf.read(sz)
            f.seek(off)
            if f.read(sz) != orig:
                f.seek(off)
                f.write(orig)
                restored += 1

        # Board ID: CoreLocation (0x165CC5E) va CoreMotion (0x17770E1) -> N56\0
        for off, desc in ((0x165CC5E, "CoreLocation"), (0x17770E1, "CoreMotion")):
            f.seek(off)
            cur = f.read(4)
            if cur not in (b"N61\0", b"N69\0", b"N41\0", b"N56\0"):
                raise RuntimeError(f"DSC board ID unexpected at {off:#x} ({desc}): {cur!r}")
            f.seek(off)
            f.write(b"N56\0")
    print(f"  [OK] dyld_shared_cache_armv7s: restored {restored} 16K->4K sites, board ID = N56")

    # Board ID trong locationd & VirtualAudio + ky lai ad-hoc
    for rel, off, ident in (
        ("usr/libexec/locationd", 0x38A07D, "com.apple.locationd"),
        ("Library/Audio/Plug-Ins/HAL/VirtualAudio.plugin/VirtualAudio", 0x20D3D9, "VirtualAudio"),
    ):
        p = dst / rel
        if not p.exists():
            raise RuntimeError(f"Missing required binary: {rel}")
        b = bytearray(p.read_bytes())
        cur = bytes(b[off : off + 4])
        if cur not in (b"N61\0", b"N69\0", b"N41\0", b"N56\0"):
            raise RuntimeError(f"{rel} board ID unexpected at {off:#x}: {cur!r}")
        b[off : off + 4] = b"N56\0"
        p.write_bytes(b)
        os.chmod(p, 0o755)
        resign_preserving_entitlements(p, ident)
        owners[rel] = [0, 0, 0o755, stat.S_IFREG]
        print(f"  [OK] {rel}: board ID -> N56 & ad-hoc re-signed")

    return stats


def layer3_n56_hardware_firmware(ios6: Path, ios10: Path, dst: Path, owners: dict) -> None:
    """Lop 3: Loc cung whitelist firmware phan cung thuan N56AP (0 file N66/N66m/N61/A9)."""
    print("[L3] Installing STRICT N56AP hardware firmware whitelist...")

    # 3.1 Wi-Fi BCM4345 Barbera (C-4345__s-B1/*barbera* ONLY)
    wifi_dst = dst / "usr/share/firmware/wifi"
    if wifi_dst.exists():
        shutil.rmtree(wifi_dst)
    for k in [k for k in owners if k.startswith("usr/share/firmware/wifi")]:
        owners.pop(k, None)

    wifi_src = ios10 / "usr/share/firmware/wifi/C-4345__s-B1"
    if not wifi_src.is_dir():
        raise RuntimeError(f"Khong tim thay thu muc Wi-Fi C-4345__s-B1 trong {ios10}")
    wifi_files = sorted(f for f in wifi_src.iterdir() if f.is_file() and "barbera" in f.name.lower())
    if len(wifi_files) < 4:
        raise RuntimeError(f"Thieu firmware Wi-Fi Barbera (tim thay {len(wifi_files)} file)")
    (dst / "usr/share/firmware/wifi/C-4345__s-B1").mkdir(parents=True, exist_ok=True)
    owners["usr/share/firmware/wifi"] = [0, 0, 0o755, stat.S_IFDIR]
    owners["usr/share/firmware/wifi/C-4345__s-B1"] = [0, 0, 0o755, stat.S_IFDIR]
    for wf in wifi_files:
        rel = f"usr/share/firmware/wifi/C-4345__s-B1/{wf.name}"
        put_file(dst, owners, rel, wf.read_bytes(), mode=0o644)
    print(f"  [OK] Wi-Fi BCM4345 Barbera: {len(wifi_files)} files (0 C-4350/tempranillo/pinotnoir)")

    # 3.2 Wi-Fi Loader sandbox-free backup (wifiFirmwareLoaderLegacy) + DHCP helper
    legacy_src = ios10 / "usr/libexec/wifiFirmwareLoaderLegacy"
    if legacy_src.is_file():
        b = bytearray(legacy_src.read_bytes())
        if struct.unpack_from("<I", b, 0)[0] == 0xFEEDFACF:
            ncmds = struct.unpack_from("<I", b, 16)[0]
            q = 32
            for _ in range(ncmds):
                c, n = struct.unpack_from("<II", b, q)
                if c == 0xE and b[q + 12 : q + 26] == b"/usr/lib/dyld\0":
                    b[q + 12 : q + 28] = b"/usr/lib/dyld64\0"
                q += n
            # Va lenh BL _sandbox_init -> mov w0, #0 neu khop mau 10.2.1
            patched_sb = 0
            for i in range(0x4000, min(0x6800, len(b) - 4), 4):
                w = struct.unpack_from("<I", b, i)[0]
                if (w >> 26) == 0x25:
                    imm = ((w & 0x3FFFFFF) ^ 0x2000000) - 0x2000000
                    if i + imm * 4 == 0x6950:
                        struct.pack_into("<I", b, i, 0x52800000)
                        patched_sb += 1
            rel_wl = "usr/libexec/wifiFirmwareLoaderLegacy"
            put_file(dst, owners, rel_wl, bytes(b), mode=0o755)
            resign_preserving_entitlements(dst / rel_wl, "com.apple.wifiFirmwareLoaderLegacy")
            print(f"  [OK] wifiFirmwareLoaderLegacy: dyld64 + sandbox_init patched ({patched_sb} sites)")

    if (N56_BINS / "a5s_wifi_link").is_file():
        put_file(dst, owners, "usr/libexec/a5s_wifi_link", (N56_BINS / "a5s_wifi_link").read_bytes(), mode=0o755)
    if A5S_WIFI_DHCP_SH.is_file():
        put_file(dst, owners, "usr/libexec/a5s_wifi_dhcp.sh", A5S_WIFI_DHCP_SH.read_bytes(), mode=0o755)
    if A5S_WIFI_DHCP_PLIST.is_file():
        put_file(dst, owners, "System/Library/LaunchDaemons/com.a5s.wifi-dhcp.plist", A5S_WIFI_DHCP_PLIST.read_bytes(), mode=0o644)

    # 3.3 Bluetooth BCM4345B0 Barbera (.hcd tu BlueTool + 21a4d740... scripts)
    bt_dir = dst / "private/etc/bluetool"
    if bt_dir.exists():
        shutil.rmtree(bt_dir)
    for k in [k for k in owners if k.startswith("private/etc/bluetool")]:
        owners.pop(k, None)
    bt_dir.mkdir(parents=True, exist_ok=True)
    owners["private/etc/bluetool"] = [0, 0, 0o755, stat.S_IFDIR]

    bluetool_data = (ios10 / "usr/sbin/BlueTool").read_bytes()
    hcd_names: list[str] = []
    for name, off, sz, sha_pfx in BARBERA_HCDS:
        blob = bluetool_data[off : off + sz]
        got_sha = sha256_bytes(blob)
        if not got_sha.startswith(sha_pfx):
            raise RuntimeError(
                f"BlueTool Barbera HCD mismatch cho {name} tai 0x{off:x}: sha256={got_sha[:16]}, expected={sha_pfx}"
            )
        put_file(dst, owners, f"private/etc/bluetool/{name}", blob, mode=0o644)
        hcd_names.append(name)

    sleep_cmd = "bcm -s 0x01,0x00,0x00,0x01,0x01,0x00,0x01,0x00,0x00,0x00,0x00,0x01"
    boot_script = (
        "device -D\nwake on\npower off\nmsleep 100\npower on\nmsleep 100\n"
        "hci reset\nbcm -B\nmsleep 200\n"
        f"bcm -w /etc/bluetool/{hcd_names[0]}\n"
        "msleep 200\ndevice -s 115200\nmsleep 200\nbcm -B\nmsleep 200\n"
        f"hci reset\nbcm -A\nbcm -N\n{sleep_cmd}\nmsleep 200\nquit\n"
    ).encode("utf-8")
    deepsleep_script = f"device -D -S\nwake on\nhci reset\n{sleep_cmd}\nwake off\nquit\n".encode("utf-8")
    put_file(dst, owners, f"private/etc/bluetool/{N56_BT_PRODUCT_ID}.boot.script", boot_script, mode=0o644)
    put_file(dst, owners, f"private/etc/bluetool/{N56_BT_PRODUCT_ID}.init.script", b"quit\n", mode=0o644)
    put_file(dst, owners, f"private/etc/bluetool/{N56_BT_PRODUCT_ID}.deepsleep.script", deepsleep_script, mode=0o644)
    print(f"  [OK] Bluetooth Barbera: {len(hcd_names)} HCDs + scripts {N56_BT_PRODUCT_ID[:12]}...")

    # 3.4 Multitouch 5.5" N56.mtprops (DisablePowerForUILock = True)
    mt_dir = dst / "usr/share/firmware/multitouch"
    for f in list(mt_dir.glob("*.mtprops")) if mt_dir.is_dir() else []:
        if f.name.upper().startswith(("N61", "N66", "N69", "N71", "N51", "N53")):
            f.unlink()
            owners.pop(f"usr/share/firmware/multitouch/{f.name}", None)
    mt_src = ios10 / "usr/share/firmware/multitouch/N56.mtprops"
    if not mt_src.is_file():
        raise RuntimeError(f"Thieu {mt_src}")
    mt_plist = plistlib.loads(mt_src.read_bytes())
    n_ctl = 0
    for v in mt_plist.values():
        if isinstance(v, dict):
            v["DisablePowerForUILock"] = True
            n_ctl += 1
    assert n_ctl > 0, "N56.mtprops khong co controller dict"
    put_file(dst, owners, "usr/share/firmware/multitouch/N56.mtprops", plistlib.dumps(mt_plist, fmt=plistlib.FMT_XML), mode=0o644)
    print(f"  [OK] Multitouch: N56.mtprops ({n_ctl} controllers, DisablePowerForUILock=true)")

    # 3.5 M8 Oscar + SmartIO T7000 + xoa CompassPlugIn cu
    for rel in (
        "usr/standalone/firmware/oscar/coremotion-oscar2-iphone7.image",
        "usr/standalone/firmware/SmartIOFirmwareT7000.bin",
    ):
        sp = ios10 / rel
        if sp.is_file():
            put_file(dst, owners, rel, sp.read_bytes(), mode=0o644)
    compass_old = dst / "System/Library/HIDPlugins/CompassPlugIn.plugin"
    if compass_old.exists():
        shutil.rmtree(compass_old)
        for k in [k for k in owners if k.startswith("System/Library/HIDPlugins/CompassPlugIn.plugin")]:
            owners.pop(k, None)
    print("  [OK] M8 Oscar (coremotion-oscar2-iphone7.image) + SmartIO T7000; removed old CompassPlugIn")

    # 3.6 Audio Tunings & MediaToolbox cho N56 (khong co N61/N66/N71)
    for base_rel in ("Library/Audio/Tunings", "System/Library/Frameworks/MediaToolbox.framework"):
        base_d = dst / base_rel
        for bad in ("N61", "N66", "N66m", "N71", "N71m", "N51", "N53"):
            bp = base_d / bad
            if bp.is_symlink() or bp.exists():
                if bp.is_dir() and not bp.is_symlink():
                    shutil.rmtree(bp)
                else:
                    bp.unlink()
                for k in [k for k in owners if k == f"{base_rel}/{bad}" or k.startswith(f"{base_rel}/{bad}/")]:
                    owners.pop(k, None)
        n41_src = base_d / "N41"
        n56_dst = base_d / "N56"
        if n56_dst.is_symlink() or n56_dst.exists():
            if n56_dst.is_dir() and not n56_dst.is_symlink():
                shutil.rmtree(n56_dst)
            else:
                n56_dst.unlink()
        if n41_src.is_dir():
            shutil.copytree(n41_src, n56_dst, symlinks=True)
            for root_p, ds, fs in os.walk(n56_dst):
                for nm in [""] + ds + fs:
                    fp = Path(root_p) / nm if nm else Path(root_p)
                    rel = fp.relative_to(dst).as_posix()
                    st = os.lstat(fp)
                    owners[rel] = [0, 0, stat.S_IMODE(st.st_mode), stat.S_IFMT(st.st_mode)]
    # Tat HDR/EIS trong MediaToolbox/N56/AVCaptureSession.plist
    avc_rel = "System/Library/Frameworks/MediaToolbox.framework/N56/AVCaptureSession.plist"
    avc_p = dst / avc_rel
    if avc_p.is_file():
        avc = plistlib.loads(avc_p.read_bytes())

        def disable_hdr_eis(obj):
            if isinstance(obj, dict):
                for k in list(obj.keys()):
                    if k in ("HDR", "hdrSupported", "stabilizationSupported"):
                        obj[k] = False
                    elif k == "SupportedStabilizationMethod":
                        del obj[k]
                    elif isinstance(k, str) and ("HDR" in k or "EIS" in k or "VideoStabilization" in k):
                        if isinstance(obj[k], bool):
                            obj[k] = False
                    else:
                        disable_hdr_eis(obj[k])
            elif isinstance(obj, list):
                for item in obj:
                    disable_hdr_eis(item)

        disable_hdr_eis(avc)
        put_file(dst, owners, avc_rel, plistlib.dumps(avc, fmt=plistlib.FMT_BINARY), mode=0o644)
    print("  [OK] Audio/MediaToolbox: N56 configured (HDR/EIS disabled)")

    # 3.7 ColorSync profiles tu iOS 10.2.1 (tranh crash WebKit/Safari)
    cs_src = ios10 / "System/Library/ColorSync"
    cs_added = 0
    if cs_src.is_dir():
        for root_p, _, fs in os.walk(cs_src):
            for f in fs:
                sp = Path(root_p) / f
                rel = sp.relative_to(ios10).as_posix()
                if not (dst / rel).exists() and sp.is_file():
                    put_file(dst, owners, rel, sp.read_bytes(), mode=0o644)
                    cs_added += 1
    print(f"  [OK] ColorSync profiles added: {cs_added}")

    # 3.8 Dam bao khong ton tai AGXMetalA9 / adc-poseidon / IMX247 / IMX314
    for bad_rel in (
        "System/Library/Extensions/AGXMetalA9.bundle",
        "System/Library/MediaCapture/H6ISP/adc-poseidon.bin",
    ):
        bp = dst / bad_rel
        if bp.is_symlink() or bp.exists():
            if bp.is_dir() and not bp.is_symlink():
                shutil.rmtree(bp)
            else:
                bp.unlink()
            owners.pop(bad_rel, None)


def layer4_55inch_ui_and_n56_identity(ios6: Path, dst: Path, owners: dict) -> None:
    """Lop 4: Giao dien 5.5" (1080x1920 / 360x640pt @3x) + danh tinh N56AP / iPhone7,1."""
    print("[L4] Configuring 5.5\" (1080x1920 / 360x640pt @3x) UI & N56AP/iPhone7,1 identity...")

    sb_rel = "System/Library/CoreServices/SpringBoard.app"
    sb_dir = dst / sb_rel

    # 4.1 SpringBoard capabilities: N56AP, N56DEV, iPhone7,1, default~iphone, default~n
    for bad_cap in ("N61AP.plist", "N61DEV.plist", "iPhone7,2.plist", "N66AP.plist", "N66mAP.plist", "N66DEV.plist", "N66mDEV.plist", "iPhone8,2.plist", "N71AP.plist", "iPhone8,1.plist"):
        bp = sb_dir / bad_cap
        if bp.is_symlink() or bp.exists():
            bp.unlink()
            owners.pop(f"{sb_rel}/{bad_cap}", None)

    n41_plist_p = sb_dir / "N41AP.plist"
    caps = plistlib.loads(n41_plist_p.read_bytes())
    cap_dict = caps.get("capabilities", caps)
    if isinstance(cap_dict, dict):
        cap_dict["camera-panorama"] = True
        cap_dict["wifi"] = True
        cap_dict["bluetooth"] = True
        cap_dict["front-facing-camera"] = True
        cap_dict["rear-facing-camera"] = True
        cap_dict["camera-flash"] = True
        cap_dict["gyroscope"] = True
        cap_dict["accelerometer"] = True
        cap_dict["magnetometer"] = True
    caps_bytes = plistlib.dumps(caps, fmt=plistlib.FMT_BINARY)
    for name in ("N56AP.plist", "N56DEV.plist", "iPhone7,1.plist", "default~iphone.plist", "default~n.plist"):
        put_file(dst, owners, f"{sb_rel}/{name}", caps_bytes, mode=0o644)
    print("  [OK] SpringBoard capabilities: N56AP, N56DEV, iPhone7,1, default~iphone, default~n")

    # 4.2 SpringBoard 5.5" artwork (-640h-360w@2x) + linen 1080x1251 & 1280x1280 (pure Python + Pillow)
    suffix_55 = "-640h-360w@2x"
    links = 0
    for f in sorted(sb_dir.iterdir()):
        nm = f.name
        if "-568h@2x" not in nm or not nm.endswith(".png"):
            continue
        tall = nm.replace("-568h@2x", suffix_55)
        if nm in LINEN_SPECS:
            exp_sha, (ew, eh), final_sz = LINEN_SPECS[nm]
            raw = f.read_bytes()
            if sha256_bytes(raw) == exp_sha:
                expanded = expand_linen_cgbi(raw, ew, eh)
                if final_sz is not None:
                    expanded = resample_png_bytes(expanded, final_sz[0], final_sz[1])
                put_file(dst, owners, f"{sb_rel}/{tall}", expanded, mode=0o644)
                plain = tall.replace("~iphone", "")
                if plain != tall:
                    put_symlink(dst, owners, f"{sb_rel}/{plain}", tall)
                print(f"  [OK] Linen {tall}: {final_sz or (ew, eh)}")
                continue
        for alias in dict.fromkeys((tall, tall.replace("~iphone", ""))):
            if not (sb_dir / alias).exists() and not (sb_dir / alias).is_symlink():
                put_symlink(dst, owners, f"{sb_rel}/{alias}", nm)
                links += 1

    # Default wallpaper & Compass 5.5" links
    if (dst / "Library/Wallpaper/iPhone/default-568h@2x.png").is_file():
        put_symlink(dst, owners, "Library/Wallpaper/iPhone/default-640h-360w.png", "default-568h@2x.png")
    if (dst / "Applications/Compass.app/Background-568h@2x.png").is_file():
        put_symlink(dst, owners, "Applications/Compass.app/Background@2x.png", "Background-568h@2x.png")

    # Resample Camera Closed Iris -> 720x1280 (pure Python + Pillow)
    plf = "System/Library/PrivateFrameworks/PhotoLibrary.framework"
    iris_src = dst / plf / IRIS_TALL_NAME
    if iris_src.is_file():
        iris_resampled = resample_png_bytes(iris_src.read_bytes(), 720, 1280)
        for nm in (IRIS_NAME, IRIS_TALL_NAME):
            if (dst / plf / nm).is_file():
                put_file(dst, owners, f"{plf}/{nm}", iris_resampled, mode=0o644)
        print("  [OK] Camera iris artwork resampled -> 720x1280")
    print(f"  [OK] SpringBoard 5.5\" symlinks created: {links} (-640h-360w@2x)")

    # 4.3 Cai dat SkeuseFullScreen.dylib v3.7 (N56 360x640pt @3x) + SkeuseN56Enhancements + SkeuseTorchFix + N56Display.bundle
    dl_rel = "Library/MobileSubstrate/DynamicLibraries"
    for nm in (
        "SkeuseFullScreen.dylib",
        "SkeuseFullScreen.plist",
        "SkeuseN56Enhancements.dylib",
        "SkeuseN56Enhancements.plist",
        "SkeuseTorchFix.dylib",
        "SkeuseTorchFix.plist",
    ):
        sp = N56_BINS / nm
        if not sp.is_file():
            raise RuntimeError(f"Thieu binary bien dich san {sp} (chay scripts/_build_n56_bins.py truoc)")
        mode = 0o755 if nm.endswith(".dylib") else 0o644
        put_file(dst, owners, f"{dl_rel}/{nm}", sp.read_bytes(), mode=mode)

    # 4.3b Cai dat Settings -> N56AP Display PreferenceBundle (chon co tung app/game)
    n56_bundle = N56_BINS / "N56Display.bundle"
    n56_pref_entry = N56_BINS / "N56Display.plist"
    if n56_bundle.is_dir() and n56_pref_entry.is_file():
        for fp in sorted(n56_bundle.iterdir()):
            if fp.is_file():
                mode = 0o755 if fp.name == "N56Display" else 0o644
                put_file(dst, owners, f"Library/PreferenceBundles/N56Display.bundle/{fp.name}", fp.read_bytes(), mode=mode)
        put_file(dst, owners, "Library/PreferenceLoader/Preferences/N56Display.plist", n56_pref_entry.read_bytes(), mode=0o644)
        print("  [OK] Installed Settings -> N56AP Display (N56Display.bundle)")

    # 4.4 Cau hinh backboardd (CA_DISABLE_DETACHED=1, GPU ON, go bo skeuse_vsyncfill.dylib 4.7")
    bb_rel = "System/Library/LaunchDaemons/com.apple.backboardd.plist"
    bb = plistlib.loads((dst / bb_rel).read_bytes())
    env = bb.setdefault("EnvironmentVariables", {})
    env["CA_DISABLE_DETACHED"] = "1"
    env["CA_NO_ACCEL"] = "0"
    env["CA_ENABLE_OGL"] = "1"
    # Giu doublesix_appport.dylib (chua skeuse_mtpower.c cho touch sleep/wake) + libSkeuSECompat, BO skeuse_vsyncfill
    old_ins = [x for x in env.get("DYLD_INSERT_LIBRARIES", "").split(":") if x]
    new_ins = [x for x in old_ins if "skeuse_vsyncfill" not in x]
    for want_lib in ("/usr/lib/doublesix_appport.dylib",):
        if (dst / want_lib.lstrip("/")).is_file() and want_lib not in new_ins:
            new_ins.insert(0, want_lib)
    if new_ins:
        env["DYLD_INSERT_LIBRARIES"] = ":".join(new_ins)
    put_file(dst, owners, bb_rel, plistlib.dumps(bb, fmt=plistlib.FMT_BINARY), mode=0o644)
    print(f"  [OK] backboardd.plist: CA_DISABLE_DETACHED=1, DYLD_INSERT_LIBRARIES={env.get('DYLD_INSERT_LIBRARIES','')}")

    # 4.5 USBDeviceConfiguration.plist -> them stdMuxPTPEthValIDA (DeviceTree.n56ap)
    usb_rel = "System/Library/AppleUSBDevice/USBDeviceConfiguration.plist"
    usb_p = dst / usb_rel
    if usb_p.is_file():
        usb = plistlib.loads(usb_p.read_bytes())
        # Cap nhat trong standardMuxOnly / configuration map
        if isinstance(usb, dict):
            cfgs = usb.get("configurations") if isinstance(usb.get("configurations"), dict) else usb
            if "standardMuxOnly" in cfgs and "stdMuxPTPEthValIDA" not in cfgs:
                cfgs["stdMuxPTPEthValIDA"] = cfgs["standardMuxOnly"]
            elif "stdMuxPTPEthValIDA" not in cfgs:
                for k in list(cfgs.keys()):
                    if isinstance(cfgs[k], dict) and "mux" in k.lower():
                        cfgs["stdMuxPTPEthValIDA"] = cfgs[k]
                        break
        put_file(dst, owners, usb_rel, plistlib.dumps(usb, fmt=plistlib.FMT_BINARY), mode=0o644)
        print("  [OK] USBDeviceConfiguration.plist: added stdMuxPTPEthValIDA")


def layer5_usb_tls_ssh_and_fstab(dst: Path, owners: dict, host_ssh_pub: Path | None) -> None:
    """Lop 5: libA5sLockbot, libA5sInstall, skeuse_tlsd + Root CAs, OpenSSH root, OTA block, fstab LwVM."""
    print("[L5] Installing USB/IPA helpers, modern TLS, OpenSSH root, OTA block & no-SEP fstab...")

    # 5.1 libA5sLockbot & libA5sInstall
    for lib_name, ld_name in (
        ("libA5sLockbot.dylib", "com.apple.mobile.lockbot.plist"),
        ("libA5sInstall.dylib", "com.apple.mobile.installd.plist"),
    ):
        sp = N56_BINS / lib_name
        if sp.is_file():
            put_file(dst, owners, f"usr/lib/{lib_name}", sp.read_bytes(), mode=0o755)
            ld_rel = f"System/Library/LaunchDaemons/{ld_name}"
            if (dst / ld_rel).is_file():
                d = plistlib.loads((dst / ld_rel).read_bytes())
                env = d.setdefault("EnvironmentVariables", {})
                cur = [x for x in env.get("DYLD_INSERT_LIBRARIES", "").split(":") if x]
                for need in ("/usr/lib/libSkeuSECompat.dylib", f"/usr/lib/{lib_name}"):
                    if need not in cur:
                        cur.append(need)
                env["DYLD_INSERT_LIBRARIES"] = ":".join(cur)
                put_file(dst, owners, ld_rel, plistlib.dumps(d, fmt=plistlib.FMT_BINARY), mode=0o644)
    print("  [OK] libA5sLockbot.dylib & libA5sInstall.dylib (Native AppSync v2) configured")

    # 5.1b Register virtual AppSync Unified shim in dpkg/status so Cydia packages
    # (e.g. Veteris) satisfy Depends: net.angelxwind.appsyncunified without installing
    # conflicting FrontBoard/SpringBoard dylibs.
    dpkg_status = dst / "private/var/lib/dpkg/status"
    if dpkg_status.is_file():
        st_txt = dpkg_status.read_text(encoding="utf-8", errors="replace")
        if "Package: net.angelxwind.appsyncunified" not in st_txt:
            shim_stanza = (
                "Package: net.angelxwind.appsyncunified\n"
                "Status: install ok installed\n"
                "Priority: optional\n"
                "Section: Tweaks\n"
                "Installed-Size: 16\n"
                "Maintainer: N56AP Native AppSync <local@localhost>\n"
                "Architecture: iphoneos-arm\n"
                "Version: 116.0\n"
                "Provides: appsync, net.angelxwind.appsyncunified\n"
                "Replaces: appsync\n"
                "Description: Native installd AppSync (libA5sInstall.dylib) built into N56AP iOS 6.1.4.\n"
                " Satisfies Cydia dependencies (such as Veteris) without conflicting SpringBoard dylibs.\n"
                "Name: AppSync Unified (N56AP Native)\n"
            )
            new_st = st_txt.rstrip() + "\n\n" + shim_stanza + "\n"
            put_file(dst, owners, "private/var/lib/dpkg/status", new_st.encode("utf-8"), mode=0o644)
            put_file(
                dst,
                owners,
                "private/var/lib/dpkg/info/net.angelxwind.appsyncunified.list",
                b"/.\n/usr/lib/libA5sInstall.dylib\n",
                mode=0o644,
            )
            print("  [OK] Registered virtual net.angelxwind.appsyncunified (116.0) in dpkg/status")

    # 5.2 Modern TLS: skeuse_tlsd (arm64 BearSSL) + cacert.pem + TrustStore.sqlite3
    if (N56_BINS / "skeuse_tlsd").is_file():
        put_file(dst, owners, "usr/libexec/skeuse_tlsd", (N56_BINS / "skeuse_tlsd").read_bytes(), mode=0o755)
        tlsd_plist = {
            "Label": "com.skeuse.tlsd",
            "ProgramArguments": ["/usr/libexec/skeuse_tlsd"],
            "RunAtLoad": True,
            "KeepAlive": True,
            "ThrottleInterval": 10,
            "StandardErrorPath": "/private/var/mobile/Library/Logs/skeuse_tlsd.log",
        }
        put_file(dst, owners, "System/Library/LaunchDaemons/com.skeuse.tlsd.plist", plistlib.dumps(tlsd_plist, fmt=plistlib.FMT_XML), mode=0o644)
    if SKEUSE_CACERT.is_file():
        put_file(dst, owners, "usr/share/skeuse/cacert.pem", SKEUSE_CACERT.read_bytes(), mode=0o644)
        put_file(dst, owners, "private/etc/ssl/certs/cacert.pem", SKEUSE_CACERT.read_bytes(), mode=0o644)
    # Build unified 122+ modern Root CA TrustStore.sqlite3 (Mozilla NSS + Apple G2/G3)
    # AND set proper _securityd:wheel (64:0) ownership on /private/var/Keychains + mobile (501:501) on ConfigurationProfiles!
    from _truststore_n56 import build_truststore_bytes

    ts_bytes, ts_count = build_truststore_bytes()
    put_file(
        dst,
        owners,
        "System/Library/Security/Certificates.bundle/TrustStore.sqlite3",
        ts_bytes,
        mode=0o644,
        uid=0,
        gid=0,
    )
    (dst / "private/var/Keychains").mkdir(parents=True, exist_ok=True)
    owners["private/var/Keychains"] = [64, 0, 0o755, stat.S_IFDIR]
    put_file(
        dst,
        owners,
        "private/var/Keychains/TrustStore.sqlite3",
        ts_bytes,
        mode=0o644,
        uid=64,
        gid=0,
    )
    (dst / "private/var/mobile/Library/ConfigurationProfiles").mkdir(parents=True, exist_ok=True)
    owners["private/var/mobile/Library/ConfigurationProfiles"] = [501, 501, 0o755, stat.S_IFDIR]
    print(f"  [OK] Modern TLS: skeuse_tlsd + cacert.pem + TrustStore.sqlite3 ({ts_count} Root CAs, Keychains=64:0)")

    # 5.2b Anti-hang APT config + BearSSL TLS 1.2 HTTPS method (keep stock http untouched!)
    apt_http_bin = N56_BINS / "n56_apt_http"
    if not apt_http_bin.is_file():
        raise RuntimeError(f"Thieu {apt_http_bin} — chay scripts/_build_n56_bins.py truoc!")
    if (dst / "usr/lib/apt/methods").is_dir():
        # Keep stock /usr/lib/apt/methods/http untouched; use BearSSL TLS 1.2 for https:// repos
        put_file(dst, owners, "usr/lib/apt/methods/https", apt_http_bin.read_bytes(), mode=0o755)
        apt_cfg = (
            'Acquire::http::Timeout "15";\n'
            'Acquire::https::Timeout "15";\n'
            'Acquire::ftp::Timeout "15";\n'
            'Acquire::http::Pipeline-Depth "0";\n'
            'Acquire::https::Pipeline-Depth "0";\n'
            'Acquire::Retries "1";\n'
            'Acquire::http::No-Cache "true";\n'
        ).encode("utf-8")
        put_file(dst, owners, "private/etc/apt/apt.conf.d/90n56-apt", apt_cfg, mode=0o644)
        print("  [OK] Configured 90n56-apt + BearSSL TLS 1.2 https method (stock http preserved)")

        # Comment out dead legacy Cydia repos if pre-populated so Cydia never stalls on first refresh
        dead_rx = re.compile(r"^\s*deb\s+.*(modmyi\.com|zodttd\.com|ultrasn0w\.com|macciti\.com)", re.I)
        for src_rel in (
            "private/etc/apt/sources.list.d/cydia.list",
            "private/var/mobile/Library/Caches/com.saurik.Cydia/sources.list",
        ):
            sp_list = dst / src_rel
            if sp_list.is_file() and not sp_list.is_symlink():
                lines = sp_list.read_text(encoding="utf-8", errors="replace").splitlines(True)
                changed = 0
                new_lines = []
                for ln in lines:
                    if dead_rx.search(ln):
                        new_lines.append("# [n56-dead-repo] " + ln)
                        changed += 1
                    else:
                        new_lines.append(ln)
                if changed:
                    uid = 501 if "/mobile/" in src_rel else 0
                    put_file(dst, owners, src_rel, "".join(new_lines).encode("utf-8"), mode=0o644, uid=uid, gid=uid)
                    print(f"  [OK] Commented out {changed} dead legacy repo(s) in /{src_rel}")

    # 5.2c Replace DoubleSix 16KB skeuse_tweaks.dylib with TRUE 4KB N56AP build (fixes SIGBUS in MSHookFunction!)
    tw_bin = N56_BINS / "skeuse_tweaks.dylib"
    if not tw_bin.is_file():
        raise RuntimeError(f"Thieu {tw_bin} — chay scripts/_build_n56_bins.py truoc!")
    put_file(dst, owners, "usr/lib/skeuse_tweaks.dylib", tw_bin.read_bytes(), mode=0o755)
    print("  [OK] Installed TRUE 4KB skeuse_tweaks.dylib (fixes 16KB _poke self-unmap SIGBUS on MSHookFunction)")

    # 5.3 Dam bao OpenSSH (sshd) + OpenSSL luon co mat (ke ca offline 100%)
    if not (dst / "usr/sbin/sshd").is_file():
        print("  [INFO] OpenSSH not in packages cache -> extracting offline vendor .debs from repos/n0ir/vendor/ssh/...")
        for deb_name in ("openssl_0.9.8zg-13_iphoneos-arm.deb", "openssh_6.7p1-13_iphoneos-arm.deb"):
            dp = N0IR_SSH_DIR / deb_name
            if dp.is_file():
                n = extract_deb_to_root(dp, dst, owners)
                print(f"    extracted {deb_name}: {n} files")
    if not (dst / "usr/sbin/sshd").is_file():
        raise RuntimeError("OpenSSH (/usr/sbin/sshd) van thieu sau khi giai nen vendor .deb!")

    # Cau hinh sshd_config + sinh san host keys tren Linux host de boot dau SSH lap tuc len
    ssh_dir = dst / "private/etc/ssh"
    ssh_dir.mkdir(parents=True, exist_ok=True)
    owners["private/etc/ssh"] = [0, 0, 0o755, stat.S_IFDIR]
    sshd_cfg = (
        "Port 22\n"
        "ListenAddress 0.0.0.0\n"
        "Protocol 2\n"
        "HostKey /etc/ssh/ssh_host_ed25519_key\n"
        "HostKey /etc/ssh/ssh_host_rsa_key\n"
        "HostKey /etc/ssh/ssh_host_ecdsa_key\n"
        "UsePrivilegeSeparation no\n"
        "StrictModes no\n"
        "PermitRootLogin yes\n"
        "PasswordAuthentication yes\n"
        "PermitEmptyPasswords no\n"
        "PubkeyAuthentication yes\n"
        "AuthorizedKeysFile .ssh/authorized_keys\n"
        "ChallengeResponseAuthentication no\n"
        "UsePAM no\n"
        "UseDNS no\n"
        "ClientAliveInterval 30\n"
        "ClientAliveCountMax 3\n"
        "LogLevel INFO\n"
        "Subsystem sftp /usr/libexec/sftp-server\n"
    ).encode("utf-8")
    put_file(dst, owners, "private/etc/ssh/sshd_config", sshd_cfg, mode=0o644)

    for d_rel in ("private/var/empty", "private/var/log"):
        (dst / d_rel).mkdir(parents=True, exist_ok=True)
        owners[d_rel] = [0, 0, 0o755, stat.S_IFDIR]

    keygen = find_tool("ssh-keygen")
    if keygen:
        for ktype, kfile, extra in (
            ("rsa", "ssh_host_rsa_key", ["-m", "PEM", "-b", "2048"]),
            ("ecdsa", "ssh_host_ecdsa_key", ["-m", "PEM", "-b", "256"]),
            ("ed25519", "ssh_host_ed25519_key", []),
        ):
            kp = ssh_dir / kfile
            if not kp.exists():
                subprocess.run([keygen, "-q", *extra, "-t", ktype, "-N", "", "-f", str(kp)], check=True)
                os.chmod(kp, 0o600)
                os.chmod(ssh_dir / f"{kfile}.pub", 0o644)
                owners[f"private/etc/ssh/{kfile}"] = [0, 0, 0o600, stat.S_IFREG]
                owners[f"private/etc/ssh/{kfile}.pub"] = [0, 0, 0o644, stat.S_IFREG]

    # SSH public key cua may host -> /private/var/root/.ssh/authorized_keys
    if host_ssh_pub and host_ssh_pub.is_file():
        (dst / "private/var/root/.ssh").mkdir(parents=True, exist_ok=True)
        owners["private/var/root/.ssh"] = [0, 0, 0o700, stat.S_IFDIR]
        put_file(dst, owners, "private/var/root/.ssh/authorized_keys", host_ssh_pub.read_bytes(), mode=0o600)

    # Remove duplicate /Library/LaunchDaemons/com.openssh.sshd.plist from openssh .deb (prevents port 22 conflict!)
    dup_sshd = dst / "Library/LaunchDaemons/com.openssh.sshd.plist"
    if dup_sshd.exists() or dup_sshd.is_symlink():
        dup_sshd.unlink()
        owners.pop("Library/LaunchDaemons/com.openssh.sshd.plist", None)

    # LaunchDaemon OpenSSH trong System/Library/LaunchDaemons de luon chay ngay tu boot dau
    sshd_plist = {
        "Label": "com.openssh.sshd",
        "ProgramArguments": ["/usr/sbin/sshd", "-D", "-e"],
        "RunAtLoad": True,
        "KeepAlive": True,
        "ThrottleInterval": 5,
        "StandardErrorPath": "/private/var/log/sshd.log",
    }
    sshd_plist_bytes = plistlib.dumps(sshd_plist, fmt=plistlib.FMT_XML)
    put_file(dst, owners, "System/Library/LaunchDaemons/com.openssh.sshd.plist", sshd_plist_bytes, mode=0o644)
    print("  [OK] OpenSSH root enabled at boot (System/Library/LaunchDaemons/com.openssh.sshd.plist, duplicate removed)")

    # 5.4 Go bo cc_fips_test & ubd & OTA daemons
    for rm_ld in (
        "System/Library/LaunchDaemons/com.apple.ubd.plist",
        "System/Library/LaunchDaemons/com.apple.cc_fips_test.plist",
        "System/Library/LaunchDaemons/com.apple.mobile.softwareupdated.plist",
        "System/Library/LaunchDaemons/com.apple.softwareupdateservicesd.plist",
        "System/Library/LaunchDaemons/com.apple.OTATaskingAgent.plist",
    ):
        p = dst / rm_ld
        if p.exists() or p.is_symlink():
            p.unlink()
            owners.pop(rm_ld, None)

    # Chan OTA trong /private/etc/hosts
    hosts_rel = "private/etc/hosts"
    hosts_b = (dst / hosts_rel).read_bytes() if (dst / hosts_rel).is_file() else b"127.0.0.1 localhost\n"
    if b"# n56-ota-block" not in hosts_b:
        hosts_b += (
            b"\n# n56-ota-block\n"
            b"0.0.0.0 mesu.apple.com\n"
            b"0.0.0.0 updates.cdn-apple.com\n"
            b"0.0.0.0 appldnld.apple.com\n"
            b"0.0.0.0 oscdn.apple.com\n"
            b"0.0.0.0 gdmf.apple.com\n"
        )
        put_file(dst, owners, hosts_rel, hosts_b, mode=0o644)

    # 5.5 /private/etc/fstab chuan LwVM no-SEP (disk0s1s1 & disk0s1s2)
    fstab = b"/dev/disk0s1s1 / hfs rw 0 1\n/dev/disk0s1s2 /private/var hfs rw,nosuid,nodev 0 2\n"
    put_file(dst, owners, "private/etc/fstab", fstab, mode=0o644)
    print("  [OK] /private/etc/fstab written (LwVM no-SEP: disk0s1s1 / & disk0s1s2 /private/var)")

    # 5.6 Tao goi seed /usr/share/n56_var_seed.tar.gz tu /private/var de phuc hoi nhanh khi flash
    var_dir = dst / "private/var"
    seed_rel = "usr/share/n56_var_seed.tar.gz"
    if var_dir.is_dir():
        seed_buf = io.BytesIO()
        with tarfile.open(fileobj=seed_buf, mode="w:gz") as tf:
            for root_p, ds, fs in os.walk(var_dir):
                for nm in sorted(ds) + sorted(fs):
                    fp = Path(root_p) / nm
                    rel_v = fp.relative_to(var_dir).as_posix()
                    rel_full = f"private/var/{rel_v}"
                    st = os.lstat(fp)
                    ti = tarfile.TarInfo("./" + rel_v)
                    own = owners.get(rel_full)
                    ti.uid = own[0] if own else 0
                    ti.gid = own[1] if own else 0
                    ti.mode = own[2] if own else stat.S_IMODE(st.st_mode)
                    ti.mtime = int(st.st_mtime)
                    if fp.is_symlink():
                        ti.type = tarfile.SYMTYPE
                        ti.linkname = os.readlink(fp)
                        tf.addfile(ti)
                    elif fp.is_dir():
                        ti.type = tarfile.DIRTYPE
                        tf.addfile(ti)
                    elif fp.is_file():
                        ti.type = tarfile.REGTYPE
                        ti.size = st.st_size
                        with fp.open("rb") as fh:
                            tf.addfile(ti, fh)
        put_file(dst, owners, seed_rel, seed_buf.getvalue(), mode=0o644)
        print(f"  [OK] Created /{seed_rel} ({len(seed_buf.getvalue()) // 1024} KiB)")


def apply_owners_if_root(dst: Path, owners: dict) -> None:
    if os.geteuid() != 0:
        print("  [INFO] Non-root mode: skipped lchown (will be applied when run via sudo 06_build_rootfs_n56.sh)")
        return
    applied = 0
    for rel, (uid, gid, mode, fmt) in owners.items():
        p = dst / rel
        if not p.exists() and not p.is_symlink():
            continue
        try:
            os.lchown(p, uid, gid)
            if fmt != stat.S_IFLNK and not p.is_symlink():
                os.chmod(p, mode)
            applied += 1
        except OSError:
            pass
    # Dam bao LaunchDaemons luon root:wheel 0644
    for ld_dir in (dst / "System/Library/LaunchDaemons", dst / "Library/LaunchDaemons"):
        if ld_dir.is_dir():
            for f in ld_dir.glob("*.plist"):
                if f.is_file() and not f.is_symlink():
                    os.chown(f, 0, 0)
                    os.chmod(f, 0o644)
    print(f"  [OK] Applied numeric UID/GID & chmod on {applied} entries")


def main() -> int:
    ap = argparse.ArgumentParser(description="Build hybrid iOS 6.1.4 + pure N56AP RootFS")
    ap.add_argument("--ios6", required=True, type=Path, help="Extracted decmpfs-inflated iOS 6.1.4 rootfs")
    ap.add_argument("--ios10", required=True, type=Path, help="Extracted decmpfs-inflated iOS 10.2.1 rootfs (N56)")
    ap.add_argument("--dst", required=True, type=Path, help="Target mounted HFSX rootfs (out/rootfs_n56.dmg)")
    ap.add_argument("--packages", type=Path, default=None, help="Optional directory with Cydia/OpenSSH .deb files")
    ap.add_argument("--owners-out", type=Path, default=None, help="Optional JSON path to save ownership map")
    ap.add_argument("--host-ssh-pub", type=Path, default=None, help="Optional host SSH public key for root login")
    args = ap.parse_args()

    for name, p in (("ios6", args.ios6), ("ios10", args.ios10), ("dst", args.dst)):
        if not (p / "System").is_dir():
            raise SystemExit(f"ERROR: --{name} ({p}) khong chua thu muc System/")
    if not OVERLAY_TAR.is_file():
        raise SystemExit(f"ERROR: Thieu {OVERLAY_TAR}")

    pkg_dirs = [d for d in (args.packages, N0IR_SSH_DIR) if d is not None]
    pkg_files, debs = load_deb_packages(pkg_dirs)
    has_cydia = any("cydia" in d.name.lower() for d in debs)
    print(f"[INIT] Loaded {len(debs)} .deb package(s) ({len(pkg_files)} unique files indexed, cydia={has_cydia})")

    owners: dict[str, list[int]] = {}
    with tempfile.TemporaryDirectory(prefix="n56_rootfs_tmp_") as td:
        tmp = Path(td)
        layer2_apply_overlay_and_4k_dsc(args.ios6, args.ios10, args.dst, owners, pkg_files, tmp, has_cydia=has_cydia)
        layer3_n56_hardware_firmware(args.ios6, args.ios10, args.dst, owners)
        layer4_55inch_ui_and_n56_identity(args.ios6, args.dst, owners)
        layer5_usb_tls_ssh_and_fstab(args.dst, owners, args.host_ssh_pub)
        apply_owners_if_root(args.dst, owners)

    if args.owners_out:
        args.owners_out.parent.mkdir(parents=True, exist_ok=True)
        args.owners_out.write_text(json.dumps(owners), encoding="utf-8")
    print("[DONE] Hybrid iOS 6.1.4 + N56AP RootFS assembly complete!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
