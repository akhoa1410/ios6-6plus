#!/usr/bin/env bash
# ==============================================================================
# scripts/06_build_rootfs_n56.sh
# Dung anh dia RootFS lai iOS 6.1.4 + Firmware thuan N56AP + Giao dien 5.5"
# cho iPhone 6 Plus (iPhone7,1 / N56AP, Apple A8 T7000, 4 KB page size, no-SEP).
#
# Chay thu cong boi nguoi dung voi quyen sudo tren Linux Mint x86_64 (ext4):
#   sudo bash scripts/06_build_rootfs_n56.sh [--download-cydia] [--keep-stage]
#
# - Khong dung bat ky lenh doc quyen macOS nao (hdiutil, plutil, codesign, sips).
# - Co set -euo pipefail, trap cleanup EXIT dam bao unmount sach moi loop device.
# - Giai nen day du HFS+ decmpfs (0 file bi rong 0-byte) dong thoi mount RO de
#   kiem chung magic H+/HX tren ca 2 anh goc iOS 6.1.4 & iOS 10.2.1.
# - Xuat: out/rootfs_n56.dmg (~3072 MiB HFSX case-sensitive) + out/n56_root.tar
#   + out/n56_data.tar va tu dong chay kiem toan scripts/07_verify_rootfs.py.
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
PY="$ROOT/.venv/bin/python3"
TOOLS="$ROOT/work/tools_bin"
WORK_ROOTFS="$ROOT/work/rootfs_n56"
OUT_DMG="$ROOT/out/rootfs_n56.dmg"
OUT_OWNERS="$WORK_ROOTFS/owners_n56.json"
PKG_CACHE="$ROOT/work/debs_cache"

DOWNLOAD_CYDIA=0
KEEP_STAGE=0
IMG_SIZE_MIB=3072

for arg in "$@"; do
    case "$arg" in
        --download-cydia) DOWNLOAD_CYDIA=1 ;;
        --keep-stage)     KEEP_STAGE=1 ;;
        -h|--help)
            echo "Su dung: sudo bash scripts/06_build_rootfs_n56.sh [--download-cydia] [--keep-stage]"
            exit 0
            ;;
        *)
            echo "LOI: Tham so khong hop le: $arg" >&2
            exit 1
            ;;
    esac
done

# ------------------------------------------------------------------------------
# 0. Pre-flight check
# ------------------------------------------------------------------------------
if [ "$(id -u)" -ne 0 ]; then
    echo "LOI: Script nay can quyen root (sudo) de mount loop HFS+ va giu nguyen UID/GID." >&2
    echo "Chay: sudo bash $0 $*" >&2
    exit 1
fi

for req in "$PY" "$ROOT/boot/keys.env" "$ROOT/repos/DoubleSix/release/overlay.tar" \
           "$ROOT/scripts/_build_n56_bins.py" "$ROOT/scripts/_rootfs_helper_n56.py" \
           "$ROOT/scripts/07_verify_rootfs.py"; do
    if [ ! -e "$req" ]; then
        echo "LOI: Thieu thanh phan bat buoc: $req" >&2
        exit 1
    fi
done

for bin_cmd in 7z dmg2img mkfs.hfsplus mount umount zstd cp tar; do
    if ! command -v "$bin_cmd" >/dev/null 2>&1 && [ ! -x "/sbin/$bin_cmd" ] && [ ! -x "/usr/sbin/$bin_cmd" ]; then
        echo "LOI: Thieu cong cu Linux bat buoc: $bin_cmd" >&2
        exit 1
    fi
done

MKFS_HFSPLUS="$(command -v mkfs.hfsplus || echo /usr/sbin/mkfs.hfsplus)"
FSCK_HFSPLUS="$(command -v fsck.hfsplus || echo /usr/sbin/fsck.hfsplus)"

# Nap key tu boot/keys.env (KHONG hardcode key trong script)
# shellcheck disable=SC1091
source "$ROOT/boot/keys.env"
if [ -z "${IOS6_ROOTFS_KEY:-}" ] || [ "${#IOS6_ROOTFS_KEY}" -ne 72 ]; then
    echo "LOI: IOS6_ROOTFS_KEY trong boot/keys.env khong hop le (can 72 ky tu hex)." >&2
    exit 1
fi

IPSW6="$ROOT/ipsw/iPhone5,1_6.1.4_10B350_Restore.ipsw"
IPSW10="$ROOT/ipsw/iPhone_5.5_10.2.1_14D27_Restore.ipsw"
for f in "$IPSW6" "$IPSW10"; do
    if [ ! -f "$f" ]; then
        echo "LOI: Khong tim thay IPSW: $f" >&2
        exit 1
    fi
done

# Kiem tra dung luong trong (can >= 12 GB)
FREE_KB=$(df -Pk "$ROOT" | awk 'NR==2 {print $4}')
if [ "$FREE_KB" -lt 12582912 ]; then
    echo "LOI: Dung luong dia trong khong du ($((FREE_KB / 1048576)) GB < 12 GB)." >&2
    exit 1
fi

# ------------------------------------------------------------------------------
# Trap cleanup: LUON unmount sach moi loop mount khi thoat / gap loi
# ------------------------------------------------------------------------------
MNT6="$WORK_ROOTFS/mnt_ios6_ro"
MNT10="$WORK_ROOTFS/mnt_ios10_ro"
MNT_DST="$WORK_ROOTFS/mnt_dst_rw"
EXT6="$WORK_ROOTFS/ext_ios6"
EXT10="$WORK_ROOTFS/ext_ios10"

cleanup() {
    local rc=$?
    set +e
    sync
    for mp in "$MNT_DST" "$MNT10" "$MNT6"; do
        if [ -d "$mp" ] && mountpoint -q "$mp"; then
            echo "[CLEANUP] Unmounting $mp ..."
            umount "$mp" || umount -l "$mp"
        fi
    done
    if [ "$KEEP_STAGE" -eq 0 ] && [ "$rc" -eq 0 ]; then
        rm -rf "$EXT6" "$EXT10" "$MNT6" "$MNT10" "$MNT_DST"
    fi
    exit "$rc"
}
trap cleanup EXIT INT TERM

mkdir -p "$WORK_ROOTFS" "$ROOT/out" "$MNT6" "$MNT10" "$MNT_DST"

# ------------------------------------------------------------------------------
# 1. Bien dich / xac minh bo binary dac thu N56AP (khong phu thuoc macOS)
# ------------------------------------------------------------------------------
echo "=== [1/6] Kiem tra & bien dich bo binary N56AP (work/n56_bins/) ==="
"$PY" "$ROOT/scripts/_build_n56_bins.py"

# Tuy chon tai cac goi Cydia + Substrate + OpenSSH neu co --download-cydia
if [ "$DOWNLOAD_CYDIA" -eq 1 ]; then
    echo "=== [OPT] Tai cac goi Cydia / Substrate / OpenSSH (packages.txt) ==="
    mkdir -p "$PKG_CACHE"
    while read -r sum url; do
        [ -n "${sum:-}" ] || continue
        fname="${url##*/}"
        if [ ! -f "$PKG_CACHE/$fname" ]; then
            echo "  Downloading $fname ..."
            curl -fsSL --retry 3 --connect-timeout 20 -o "$PKG_CACHE/$fname.part" "$url"
            echo "$sum  $PKG_CACHE/$fname.part" | sha256sum -c --status
            mv "$PKG_CACHE/$fname.part" "$PKG_CACHE/$fname"
        fi
    done < "$ROOT/repos/DoubleSix/files/packages.txt"
fi

# ------------------------------------------------------------------------------
# 2. Lop 1: Giai ma & chuyen doi 2 anh RootFS DMG + xac minh magic H+/HX
# ------------------------------------------------------------------------------
echo "=== [2/6] Giai ma RootFS 6.1.4 & tach RootFS 10.2.1 (N56AP) ==="
IOS6_ENC="$WORK_ROOTFS/048-2939-001.dmg.enc"
IOS6_DMG="$WORK_ROOTFS/048-2939-001.dec.dmg"
IOS6_IMG="$WORK_ROOTFS/ios6_rootfs.img"
IOS10_DMG="$WORK_ROOTFS/058-66993-028.dmg"
IOS10_IMG="$WORK_ROOTFS/ios10_rootfs.img"

if [ ! -f "$IOS6_ENC" ]; then
    "$PY" -c "
import zipfile, shutil
with zipfile.ZipFile('$IPSW6') as z, z.open('048-2939-001.dmg') as src, open('$IOS6_ENC', 'wb') as dst:
    shutil.copyfileobj(src, dst, 4*1024*1024)
"
fi
if [ ! -f "$IOS6_DMG" ]; then
    "$PY" "$ROOT/repos/DoubleSix/tools/vfdecrypt.py" "$IOS6_ENC" "$IOS6_DMG.part" "$IOS6_ROOTFS_KEY"
    mv "$IOS6_DMG.part" "$IOS6_DMG"
fi
if [ ! -f "$IOS6_IMG" ]; then
    dmg2img -i "$IOS6_DMG" -o "$IOS6_IMG"
fi

if [ ! -f "$IOS10_DMG" ]; then
    "$PY" -c "
import zipfile, shutil
with zipfile.ZipFile('$IPSW10') as z, z.open('058-66993-028.dmg') as src, open('$IOS10_DMG', 'wb') as dst:
    shutil.copyfileobj(src, dst, 4*1024*1024)
"
fi
if [ ! -f "$IOS10_IMG" ]; then
    dmg2img -i "$IOS10_DMG" -o "$IOS10_IMG"
fi

# Xac minh bat buoc magic HFS+/HFSX ('H+' hoac 'HX') — ho tro raw HFS+, GPT (EFI PART) va APM (ER)
verify_hfs_magic() {
    local img="$1" label="$2"
    "$PY" - "$img" "$label" <<'PY'
import struct, sys
p, label = sys.argv[1], sys.argv[2]
with open(p, "rb") as f:
    head = f.read(4096)
    # 1. Raw HFS+ / HFSX tai offset 0x400
    if head[0x400:0x402] in (b"H+", b"HX"):
        print(f"  [OK] {label}: raw HFS magic {head[0x400:0x404]!r} at 0x400")
        sys.exit(0)
    # 2. GPT (EFI PART tai LBA 1 = 0x200 hoac 0x1000)
    for lba_sz in (512, 4096):
        if len(head) >= lba_sz + 92 and head[lba_sz:lba_sz + 8] == b"EFI PART":
            pe_lba, n_pe, pe_sz = struct.unpack_from("<QII", head, lba_sz + 72)
            f.seek(pe_lba * lba_sz)
            pes = f.read(n_pe * pe_sz)
            for i in range(n_pe):
                ent = pes[i * pe_sz : (i + 1) * pe_sz]
                if len(ent) < 56 or ent[:16] == b"\x00" * 16:
                    continue
                s_lba = struct.unpack_from("<Q", ent, 32)[0]
                f.seek(s_lba * lba_sz + 0x400)
                m = f.read(4)
                if m[:2] in (b"H+", b"HX"):
                    print(f"  [OK] {label}: GPT part {i} HFS magic {m!r} at {s_lba * lba_sz + 0x400:#x}")
                    sys.exit(0)
    # 3. APM (Apple Partition Map: 'ER' tai 0x0, block_size tai +2)
    if head[:2] == b"ER":
        bs = struct.unpack_from(">H", head, 2)[0] or 512
        for i in range(1, 32):
            f.seek(i * bs)
            pm = f.read(bs)
            if pm[:2] != b"PM":
                break
            pstart = struct.unpack_from(">I", pm, 8)[0]
            f.seek(pstart * bs + 0x400)
            m = f.read(4)
            if m[:2] in (b"H+", b"HX"):
                print(f"  [OK] {label}: APM part {i} HFS magic {m!r} at {pstart * bs + 0x400:#x}")
                sys.exit(0)
sys.exit(f"LOI: {label} ({p}) khong co magic H+/HX hop le!")
PY
}
verify_hfs_magic "$IOS6_IMG" "iOS 6.1.4 RootFS"
verify_hfs_magic "$IOS10_IMG" "iOS 10.2.1 RootFS"

# Mount read-only kiem chung (neu kernel co module hfsplus va img la raw HFS+)
mount -t hfsplus -o ro,loop "$IOS6_IMG" "$MNT6" 2>/dev/null && echo "  [OK] Mounted iOS 6.1.4 RO at $MNT6" || true
mount -t hfsplus -o ro,loop "$IOS10_IMG" "$MNT10" 2>/dev/null && echo "  [OK] Mounted iOS 10.2.1 RO at $MNT10" || true

# Giai nen decmpfs-inflated bang 7z -snld (khac phuc 30,265 file decmpfs 0-byte cua Linux hfsplus driver)
extract_dmg_decmpfs() {
    local dmg="$1" dest="$2" log="$WORK_ROOTFS/7z_extract.log" rc=0
    if [ -d "$dest/System/Library/CoreServices" ]; then
        echo "  [CACHE] Reusing extracted tree: $dest"
        return 0
    fi
    rm -rf "$dest"
    mkdir -p "$dest"
    7z x -snld -y -o"$dest" "$dmg" >"$log" 2>&1 || rc=$?
    "$PY" - "$log" "$dest" "$rc" <<'PY'
import os, re, sys
log_p, mnt, rc = sys.argv[1], os.path.abspath(sys.argv[2]), int(sys.argv[3])
link_re = re.compile(r"^ERROR:\s*Dangerous link[^:]*:\s*(.+?)\s*:\s*(.+?)\s*$")
restored = 0
errs = []
for line in open(log_p, encoding="utf-8", errors="replace"):
    m = link_re.match(line.rstrip("\r\n"))
    if m:
        rel, tgt = m.group(1), m.group(2)
        dst = os.path.abspath(os.path.join(mnt, rel))
        if not dst.startswith(mnt + os.sep):
            errs.append(line.strip())
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.lexists(dst):
            os.unlink(dst)
        os.symlink(tgt, dst)
        restored += 1
    elif line.startswith(("ERROR:", "System ERROR:")):
        errs.append(line.strip())
if restored:
    print(f"  [OK] Restored {restored} chained symlinks skipped by 7z")
if errs:
    print("\n".join(errs[:20]), file=sys.stderr)
    sys.exit(1)
if rc not in (0, 2) or (rc == 2 and restored == 0):
    sys.exit(rc or 1)
PY
    rm -f "$log"
}

find_sysroot_dir() {
    local base="$1"
    if [ -f "$base/System/Library/CoreServices/SystemVersion.plist" ]; then
        echo "$base"
        return 0
    fi
    for p in "$base"/*/System/Library/CoreServices/SystemVersion.plist; do
        if [ -f "$p" ]; then
            echo "${p%/System/Library/CoreServices/SystemVersion.plist}"
            return 0
        fi
    done
    return 1
}

echo "=== [3/6] Giai nen decmpfs 2 anh goc (dam bao 0 file 0-byte) ==="
extract_dmg_decmpfs "$IOS6_DMG" "$EXT6"
extract_dmg_decmpfs "$IOS10_DMG" "$EXT10"
SRC6="$(find_sysroot_dir "$EXT6")" || { echo "LOI: Khong tim thay SystemVersion.plist trong $EXT6" >&2; exit 1; }
SRC10="$(find_sysroot_dir "$EXT10")" || { echo "LOI: Khong tim thay SystemVersion.plist trong $EXT10" >&2; exit 1; }
echo "  [OK] SRC6  = $SRC6"
echo "  [OK] SRC10 = $SRC10"

# ------------------------------------------------------------------------------
# 3. Tao anh dia dich HFSX case-sensitive (out/rootfs_n56.dmg, 3072 MiB) & cp -a
# ------------------------------------------------------------------------------
echo "=== [4/6] Tao anh HFSX case-sensitive ($OUT_DMG, ${IMG_SIZE_MIB} MiB) & dong bo iOS 6.1.4 ==="
rm -f "$OUT_DMG" "$OUT_DMG.part"
truncate -s "${IMG_SIZE_MIB}M" "$OUT_DMG.part"
"$MKFS_HFSPLUS" -s -v System "$OUT_DMG.part"
verify_hfs_magic "$OUT_DMG.part" "Target HFSX out/rootfs_n56.dmg"

mount -t hfsplus -o rw,loop "$OUT_DMG.part" "$MNT_DST"

# Dong bo toan bo userland iOS 6.1.4 (bo thu muc ao HFS+ Private cua 7z)
cp -a "$SRC6/." "$MNT_DST/"
rm -rf "$MNT_DST/.HFS+ Private Directory Data"* "$MNT_DST/[HFS+ Private Data]" "$MNT_DST/.Trashes" "$MNT_DST/.fseventsd"

# ------------------------------------------------------------------------------
# 4. Lop 2 - Lop 5: Ap dung lai A8 + 4KB DSC + Firmware N56AP + UI 5.5" + OpenSSH
# ------------------------------------------------------------------------------
echo "=== [5/6] Lap rap RootFS lai N56AP (Lop 2-5) ==="
HOST_PUB=""
REAL_USER="${SUDO_USER:-$USER}"
REAL_HOME="$(eval echo "~$REAL_USER")"
for k in "$REAL_HOME/.ssh/id_ed25519.pub" "$REAL_HOME/.ssh/id_rsa.pub" "$REAL_HOME/.ssh/id_ecdsa.pub"; do
    if [ -f "$k" ]; then
        HOST_PUB="$k"
        break
    fi
done

HELPER_ARGS=(
    --ios6 "$SRC6"
    --ios10 "$SRC10"
    --dst "$MNT_DST"
    --owners-out "$OUT_OWNERS"
)
if [ -d "$PKG_CACHE" ]; then
    HELPER_ARGS+=(--packages "$PKG_CACHE")
fi
if [ -n "$HOST_PUB" ]; then
    HELPER_ARGS+=(--host-ssh-pub "$HOST_PUB")
fi

"$PY" "$ROOT/scripts/_rootfs_helper_n56.py" "${HELPER_ARGS[@]}"

# ------------------------------------------------------------------------------
# 5. Lop 6: Kiem toan doc lap toan bo RootFS truoc khi unmount
# ------------------------------------------------------------------------------
echo "=== [6/6] Kiem toan RootFS bang scripts/07_verify_rootfs.py ==="
"$PY" "$ROOT/scripts/07_verify_rootfs.py" --rootfs "$MNT_DST" --stock-dsc "$SRC6/System/Library/Caches/com.apple.dyld/dyld_shared_cache_armv7s"

sync
umount "$MNT_DST"
if [ -x "$FSCK_HFSPLUS" ]; then
    "$FSCK_HFSPLUS" -n "$OUT_DMG.part" || true
fi
mv "$OUT_DMG.part" "$OUT_DMG"
if [ -n "${SUDO_UID:-}" ] && [ -n "${SUDO_GID:-}" ]; then
    chown "$SUDO_UID:$SUDO_GID" "$OUT_DMG"
fi

echo
echo "=============================================================================="
echo "HOAN TAT PHA 3: $OUT_DMG"
ls -lh "$OUT_DMG"
sha256sum "$OUT_DMG"
echo "=============================================================================="
