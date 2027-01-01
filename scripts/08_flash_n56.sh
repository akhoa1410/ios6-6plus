#!/usr/bin/env bash
# ==============================================================================
# scripts/08_flash_n56.sh
# Pha 4.1 — Do RootFS out/rootfs_n56.dmg xuong NAND iPhone 6 Plus (N56AP)
# qua SSH Ramdisk cong localhost:2222.
#
# CANH BAO: Script nay XOA SACH TOAN BO DU LIEU tren iPhone 6 Plus!
# - Pre-flight check bat buoc: dung SSH Ramdisk + dung board n56ap (iPhone7,1),
#   tinh SHA256 out/rootfs_n56.dmg, yeu cau go chinh xac "FLASH-N56AP".
# - Tu dong ho tro ca 2 bo cuc NAND:
#     * LwVM (disk0s1s1 = /, disk0s1s2 = /private/var) — dung voi iBEC.n56.ios6.img4
#     * Clean GPT (disk0s2 = /, disk0s1 = /private/var via skeuse_gpt.py) khi may
#       dang o iOS 12 APFS — dung voi iBEC.n56.ios6_gpt.img4
# - Sau khi ghi, mount lai xac minh 5 file song con, sync, umount & fsck_hfs -n.
#
# Cach dung:
#   bash scripts/08_flash_n56.sh [--port 2222] [--layout auto|lwvm|gpt]
# ==============================================================================
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="${ROOT_DIR}/.venv/bin/python3"
ROOTFS_DMG="${ROOT_DIR}/out/rootfs_n56.dmg"
WORK_FLASH="${ROOT_DIR}/work/flash_n56"
GPT_TOOL="${ROOT_DIR}/repos/DoubleSix/tools/skeuse_gpt.py"

SSH_PORT=2222
LAYOUT="auto"
FINALIZE_ONLY=0

while [ $# -gt 0 ]; do
    case "$1" in
        --port)          SSH_PORT="$2"; shift 2 ;;
        --layout)        LAYOUT="$2"; shift 2 ;;
        --finalize-only) FINALIZE_ONLY=1; shift ;;
        -h|--help)
            echo "Cach dung: bash $0 [--port 2222] [--layout auto|lwvm|gpt] [--finalize-only]"
            exit 0
            ;;
        *)
            echo "[FAIL] Tham so khong hop le: $1" >&2
            exit 2
            ;;
    esac
done

case "$LAYOUT" in
    auto|lwvm|gpt) ;;
    *) echo "[FAIL] --layout phai la auto, lwvm hoac gpt" >&2; exit 2 ;;
esac

cleanup() {
    local rc=$?
    if [ "$rc" -ne 0 ]; then
        echo "" >&2
        echo "[!] 08_flash_n56.sh dung voi ma loi $rc." >&2
        echo "    Kiem tra lai ket noi iproxy ($SSH_PORT -> 22) va trang thai SSH Ramdisk." >&2
    fi
}
trap cleanup EXIT

# Wrapper SSH vao Ramdisk (tu dong dung sshpass neu co, khong thi nhac mat khau alpine)
SSH_OPTS=(
    -o StrictHostKeyChecking=no
    -o UserKnownHostsFile=/dev/null
    -o LogLevel=ERROR
    -o ConnectTimeout=10
    -o HostKeyAlgorithms=+ssh-rsa
    -o PubkeyAcceptedKeyTypes=+ssh-rsa
    -p "${SSH_PORT}"
)

rssh() {
    if command -v sshpass >/dev/null 2>&1; then
        sshpass -p "${SSHPW:-alpine}" ssh "${SSH_OPTS[@]}" root@localhost "$@"
    else
        ssh "${SSH_OPTS[@]}" root@localhost "$@"
    fi
}

echo "=============================================================================="
echo " [Pha 4.1] PRE-FLIGHT CHECK — FLASH iOS 6.1.4 LEN iPHONE 6 PLUS (N56AP)"
echo "=============================================================================="

# 1. Kiem tra anh RootFS & tinh SHA256
if [ ! -s "${ROOTFS_DMG}" ]; then
    echo "[FAIL] Khong tim thay ${ROOTFS_DMG}. Hay chay sudo bash scripts/06_build_rootfs_n56.sh truoc!" >&2
    exit 1
fi
DMG_BYTES="$(stat -c %s "${ROOTFS_DMG}")"
DMG_MIB="$((DMG_BYTES / 1048576))"
echo "  [*] Dang tinh SHA256 cho ${ROOTFS_DMG} (${DMG_MIB} MiB)..."
DMG_SHA256="$(sha256sum "${ROOTFS_DMG}" | awk '{print $1}')"
echo "  [OK] RootFS DMG : ${ROOTFS_DMG}"
echo "  [OK] Size       : ${DMG_BYTES} bytes (${DMG_MIB} MiB)"
echo "  [OK] SHA256     : ${DMG_SHA256}"

# 2. Kiem tra ket noi SSH Ramdisk cong localhost:$SSH_PORT
echo "  [*] Dang kiem tra ket noi SSH Ramdisk tai root@localhost:${SSH_PORT}..."
PROBE="$(rssh 'printf "MODEL=%s\nMACHINE=%s\nBOOTARGS=%s\nRDISK0=%s\n" \
    "$(/usr/sbin/sysctl -n hw.model 2>/dev/null || echo unknown)" \
    "$(/usr/sbin/sysctl -n hw.machine 2>/dev/null || echo unknown)" \
    "$(/usr/sbin/sysctl -n kern.bootargs 2>/dev/null || echo unknown)" \
    "$([ -c /dev/rdisk0 ] && echo yes || echo no)"' | tr -d '\r')"

DEV_MODEL="$(awk '/^MODEL=/{sub(/^MODEL=/,""); print}' <<<"$PROBE")"
DEV_MACHINE="$(awk '/^MACHINE=/{sub(/^MACHINE=/,""); print}' <<<"$PROBE")"
DEV_BOOTARGS="$(awk '/^BOOTARGS=/{sub(/^BOOTARGS=/,""); print}' <<<"$PROBE")"
DEV_RDISK0="$(awk '/^RDISK0=/{sub(/^RDISK0=/,""); print}' <<<"$PROBE")"

echo "  [*] Thiet bi phat hien qua SSH:"
echo "      hw.model      = ${DEV_MODEL}"
echo "      hw.machine    = ${DEV_MACHINE}"
echo "      kern.bootargs = ${DEV_BOOTARGS}"
echo "      /dev/rdisk0   = ${DEV_RDISK0}"

# KHOA CUNG N56AP / iPhone7,1 va xac nhan dung SSH Ramdisk (rd=md0)
if [ "${DEV_RDISK0}" != "yes" ]; then
    echo "[FAIL] Khong thay /dev/rdisk0 — day khong phai SSH Ramdisk!" >&2
    exit 1
fi
if ! grep -q 'rd=md0' <<<"${DEV_BOOTARGS}"; then
    echo "[FAIL] Thiet bi KHONG chay tu SSH Ramdisk (kern.bootargs khong co rd=md0). Huy ngay!" >&2
    exit 1
fi
if ! grep -qiE '^N56(AP|DEV)?$' <<<"${DEV_MODEL}" && [ "${DEV_MACHINE}" != "iPhone7,1" ]; then
    echo "[FAIL] SAI THIET BI! Phat hien ${DEV_MODEL} / ${DEV_MACHINE} — CHI CHO PHEP iPhone 6 Plus (N56AP / iPhone7,1). Huy ngay!" >&2
    exit 1
fi
echo "  [OK] Xac nhan DUNG SSH Ramdisk tren iPhone 6 Plus (N56AP / iPhone7,1)."

# 3. Quet danh sach phan vung /dev/disk0* tren Ramdisk
DISKS="$(rssh 'ls -la /dev/disk0* /dev/rdisk0* 2>/dev/null || true' | tr -d '\r')"
echo ""
echo "--- Phan vung NAND hien tai tren iPhone 6 Plus ---"
echo "${DISKS}"
echo "-------------------------------------------------"

mkdir -p "${WORK_FLASH}"

# Phat hien chinh xac GPT (iOS 12 APFS / Clean GPT) hay LwVM thuan (iOS 10)
IS_GPT=0
rssh "/bin/dd if=/dev/rdisk0 bs=4096 count=2 2>/dev/null" > "${WORK_FLASH}/probe_head.bin" || true
if "${PY}" - "${WORK_FLASH}/probe_head.bin" <<'PY'
import sys
b = open(sys.argv[1], "rb").read()
sys.exit(0 if len(b) >= 4104 and b[4096:4104] == b"EFI PART" else 1)
PY
then
    IS_GPT=1
fi

HAS_LWVM=0
if [ "${IS_GPT}" -eq 0 ] && rssh '[ -c /dev/rdisk0s1s1 ] && [ -c /dev/rdisk0s1s2 ] && /bin/dd if=/dev/rdisk0s1s1 bs=4096 count=1 >/dev/null 2>&1 && echo YES || echo NO' | grep -q YES; then
    HAS_LWVM=1
fi

if [ "${LAYOUT}" = "auto" ]; then
    if [ "${IS_GPT}" -eq 1 ]; then
        LAYOUT="gpt"
        echo "  [OK] Phat hien bang phan vung GPT (EFI PART tai byte 4096) -> chon che do Clean GPT (disk0s2=/, disk0s1=/private/var)."
    elif [ "${HAS_LWVM}" -eq 1 ]; then
        LAYOUT="lwvm"
        echo "  [OK] Phat hien phan vung LwVM doc/ghi duoc -> chon che do LwVM (disk0s1s1=/, disk0s1s2=/private/var)."
    else
        LAYOUT="gpt"
        echo "  [WARN] Khong doc duoc /dev/rdisk0s1s1 -> chuyen sang che do Clean GPT."
    fi
fi
echo "  [*] Che do bo cuc NAND duoc chon: ${LAYOUT^^}"

# 4. Canh bao xoa sach du lieu & yeu cau xac nhan FLASH-N56AP
cat <<EOF

!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
 CANH BAO NGUY HIEM:
 Thao tac nay se FORMAT & XOA SACH TOAN BO DU LIEU tren iPhone 6 Plus (N56AP)!
   - Bo cuc NAND : ${LAYOUT^^}
   - Anh RootFS  : ${ROOTFS_DMG} (${DMG_MIB} MiB)
   - SHA256      : ${DMG_SHA256}
!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
EOF
read -r -p "Go chinh xac 'FLASH-N56AP' de tiep tuc (Enter de huy): " CONFIRM
if [ "${CONFIRM}" != "FLASH-N56AP" ]; then
    echo "[ABORT] Da huy theo yeu cau. Khong co du lieu nao bi ghi xuong NAND."
    exit 1
fi

# ------------------------------------------------------------------------------
# 5. Xu ly phan vung theo bo cuc (LwVM hoac Clean GPT)
# ------------------------------------------------------------------------------
SYS_RDEV=""
SYS_BDEV=""
DATA_RDEV=""
DATA_BDEV=""
FSTAB_CONTENT=""

if [ "${LAYOUT}" = "lwvm" ]; then
    if [ "${HAS_LWVM}" -ne 1 ]; then
        echo "[FAIL] Khong thay /dev/rdisk0s1s1 & /dev/rdisk0s1s2 tren Ramdisk. Dung --layout gpt cho NAND iOS 12 APFS!" >&2
        exit 1
    fi
    SYS_RDEV="/dev/rdisk0s1s1"
    SYS_BDEV="/dev/disk0s1s1"
    DATA_RDEV="/dev/rdisk0s1s2"
    DATA_BDEV="/dev/disk0s1s2"
    FSTAB_CONTENT=$'/dev/disk0s1s1 / hfs rw 0 1\n/dev/disk0s1s2 /private/var hfs rw,nosuid,nodev 0 2\n'
else
    # Che do Clean GPT (iOS 12 APFS -> 2 phan vung HFS+ no-SEP: disk0s2 = /, disk0s1 = /private/var)
    [ -x "${PY}" ] && [ -f "${GPT_TOOL}" ] || { echo "[FAIL] Thieu ${GPT_TOOL} hoac ${PY}" >&2; exit 1; }
    read_gpt() {
        rssh "/bin/dd if=/dev/rdisk0 bs=4096 count=6 2>/dev/null" > "${WORK_FLASH}/head.bin"
        ALT_LBA="$("${PY}" -c 'import struct,sys; print(struct.unpack_from("<Q", open(sys.argv[1],"rb").read(), 4096+32)[0])' "${WORK_FLASH}/head.bin")"
        rssh "/bin/dd if=/dev/rdisk0 bs=4096 skip=$((ALT_LBA - 4)) count=5 2>/dev/null" > "${WORK_FLASH}/tail.bin"
    }
    read_gpt
    GPT_STATE="$("${PY}" "${GPT_TOOL}" state "${WORK_FLASH}/head.bin" "${WORK_FLASH}/tail.bin")"
    "${PY}" "${GPT_TOOL}" show "${WORK_FLASH}/head.bin"
    echo "  [*] GPT state hien tai: ${GPT_STATE}"

    case "${GPT_STATE}" in
        stock|dualboot|replaced)
            if rssh '/sbin/mount' | grep -qE 'disk0s|disk1s'; then
                echo "[FAIL] Co phan vung NAND dang duoc mount tren Ramdisk; hay umount truoc!" >&2
                exit 1
            fi
            TS="$(date +%Y%m%d-%H%M%S)"
            cp "${WORK_FLASH}/head.bin" "${WORK_FLASH}/gpt_${GPT_STATE}_${TS}_head.bin"
            cp "${WORK_FLASH}/tail.bin" "${WORK_FLASH}/gpt_${GPT_STATE}_${TS}_tail.bin"
            echo "  [OK] Da sao luu GPT goc tai ${WORK_FLASH}/gpt_${GPT_STATE}_${TS}_*.bin"

            # Cap 3200 MiB cho disk0s2 (du rong cho anh 3072 MiB out/rootfs_n56.dmg)
            "${PY}" "${GPT_TOOL}" build "${WORK_FLASH}/head.bin" clean "${WORK_FLASH}/new_gpt" --root-mib 3200

            # Trial write kiem chung NAND ghi duoc truoc khi doi GPT
            echo "  [*] Trial write kiem chung quyen ghi NAND..."
            tail -c 20480 "${WORK_FLASH}/tail.bin" | rssh "/bin/dd of=/dev/rdisk0 ibs=4096 obs=4096 seek=$((ALT_LBA - 4)) conv=notrunc 2>/dev/null"
            rssh "/bin/sync"
            cp "${WORK_FLASH}/tail.bin" "${WORK_FLASH}/tail.before"
            read_gpt
            cmp -s "${WORK_FLASH}/tail.bin" "${WORK_FLASH}/tail.before" || { echo "[FAIL] Trial write khong khop; chua thay doi bang phan vung!" >&2; exit 1; }

            echo "  [*] Dang ghi bang phan vung Clean GPT (disk0s2=3200MiB Root, disk0s1=Data)..."
            rssh "/bin/dd of=/dev/rdisk0 ibs=4096 obs=4096 seek=1 conv=notrunc 2>/dev/null" < "${WORK_FLASH}/new_gpt/primary.bin"
            rssh "/bin/dd of=/dev/rdisk0 ibs=4096 obs=4096 seek=$((ALT_LBA - 4)) conv=notrunc 2>/dev/null" < "${WORK_FLASH}/new_gpt/backup.bin"
            rssh "/bin/sync"
            read_gpt
            cmp -s <(tail -c +4097 "${WORK_FLASH}/head.bin" | head -c 20480) "${WORK_FLASH}/new_gpt/primary.bin" \
                && cmp -s "${WORK_FLASH}/tail.bin" "${WORK_FLASH}/new_gpt/backup.bin" \
                || { echo "[FAIL] Read-back GPT khong khop! Ban sao luu nam tai ${WORK_FLASH}/gpt_${GPT_STATE}_${TS}_*.bin" >&2; exit 1; }

            echo "gpt" > "${WORK_FLASH}/active_layout"
            echo ""
            echo "=============================================================================="
            echo " [BUOC 1/2 XONG] Da ghi & xac minh Clean GPT thanh cong!"
            echo " Dang khoi dong lai iPhone de nhan phan vung /dev/disk0s1 va /dev/disk0s2..."
            echo " Buoc tiep theo:"
            echo "   1. Dua may ve DFU va chay lai: bash scripts/03_boot_ramdisk_test.sh"
            echo "   2. Mo iproxy 2222 22 va chay lai: bash scripts/08_flash_n56.sh"
            echo "=============================================================================="
            rssh "/sbin/reboot" || true
            exit 0
            ;;
        clean)
            echo "  [OK] Bang phan vung da la Clean GPT (disk0s2 = Root, disk0s1 = Data)."
            ;;
        *)
            echo "[FAIL] Trang thai GPT khong xac dinh (${GPT_STATE}). Huy de an toan!" >&2
            exit 1
            ;;
    esac

    SYS_RDEV="/dev/rdisk0s2"
    SYS_BDEV="/dev/disk0s2"
    DATA_RDEV="/dev/rdisk0s1"
    DATA_BDEV="/dev/disk0s1"
    FSTAB_CONTENT=$'/dev/disk0s2 / hfs rw 0 1\n/dev/disk0s1 /private/var hfs rw,nosuid,nodev 0 2\n'
fi

# ------------------------------------------------------------------------------
# 6. Format phan vung HFS+ no-SEP & do out/rootfs_n56.dmg qua SSH
# ------------------------------------------------------------------------------
if [ "${FINALIZE_ONLY}" -eq 0 ]; then
echo "=== [1/3] Format phan vung he thong (${SYS_RDEV}) & du lieu (${DATA_RDEV}) HFS+ no-SEP ==="
rssh /bin/sh -s "${SYS_RDEV}" "${DATA_RDEV}" <<'EOF'
set -e
SYS_R="$1"
DATA_R="$2"
[ -c "$SYS_R" ] && [ -c "$DATA_R" ] || { echo "Thieu thiet bi $SYS_R hoac $DATA_R"; exit 1; }
for m in /mnt1 /mnt2; do
    /sbin/umount "$m" 2>/dev/null || true
    [ -d "$m" ] || /bin/mkdir -p "$m"
done
# Xoa 8 MiB header cu de sach hoan toan APFS/HFS cu (hien thi ro loi neu co)
/bin/dd if=/dev/zero of="$SYS_R" bs=1048576 count=8
/bin/dd if=/dev/zero of="$DATA_R" bs=1048576 count=8
/sbin/newfs_hfs -s -v System "$SYS_R"
/sbin/newfs_hfs -s -J -v Data "$DATA_R"
EOF

echo "=== [2/3] Dang do out/rootfs_n56.dmg (${DMG_MIB} MiB) -> ${SYS_RDEV} qua SSH (gzip stream) ==="
if command -v pv >/dev/null 2>&1; then
    pv "${ROOTFS_DMG}" | gzip -1 | rssh "/usr/bin/gunzip -c | /bin/dd of=${SYS_RDEV} bs=1048576"
else
    gzip -1 -c "${ROOTFS_DMG}" | rssh "/usr/bin/gunzip -c | /bin/dd of=${SYS_RDEV} bs=1048576"
fi
else
    echo "=== [SKIP 1/3 & 2/3] Che do --finalize-only: dung du lieu da ghi san tren ${SYS_RDEV} ==="
fi

# ------------------------------------------------------------------------------
# 7. Mount lai xac minh 5 file song con, seed /private/var, cap nhat fstab & fsck
# ------------------------------------------------------------------------------
echo "=== [3/3] Mount lai ${SYS_BDEV} & ${DATA_BDEV}, chuyen sang HFSX native Apple, seed /private/var & fsck ==="
rssh /bin/sh -s "${SYS_BDEV}" "${DATA_BDEV}" "${SYS_RDEV}" "${DATA_RDEV}" "${LAYOUT}" <<'EOF'
set -e
SYS_B="$1"
DATA_B="$2"
SYS_R="$3"
DATA_R="$4"
LAY="$5"

/sbin/mount_hfs "$SYS_B" /mnt1
/sbin/mount_hfs "$DATA_B" /mnt2

# Chuyen toan bo file sang HFSX native tao boi Apple newfs_hfs (tranh lech sector 512B/4096B cua Linux mkfs.hfsplus)
echo "  [*] Dong goi tam RootFS sang /mnt2/.n56_root_tmp.tar (toc do NAND noi bo)..."
( cd /mnt1 && COPYFILE_DISABLE=1 /usr/bin/tar -cf /mnt2/.n56_root_tmp.tar . )
/bin/sync
/sbin/umount /mnt1

echo "  [*] Format lai ${SYS_R} bang Apple native newfs_hfs -s -v System..."
/sbin/newfs_hfs -s -v System "$SYS_R"
/sbin/mount_hfs "$SYS_B" /mnt1

echo "  [*] Giai nen RootFS vao HFSX native cua Apple..."
( cd /mnt1 && /usr/bin/tar --numeric-owner -xpf /mnt2/.n56_root_tmp.tar )
/bin/rm -f /mnt2/.n56_root_tmp.tar

# Ghi /private/etc/fstab dung chinh xac layout (khong truyen qua tham so SSH de tranh tach dong)
if [ "$LAY" = "gpt" ]; then
    printf '/dev/disk0s2 / hfs rw 0 1\n/dev/disk0s1 /private/var hfs rw,nosuid,nodev 0 2\n' > /mnt1/private/etc/fstab
else
    printf '/dev/disk0s1s1 / hfs rw 0 1\n/dev/disk0s1s2 /private/var hfs rw,nosuid,nodev 0 2\n' > /mnt1/private/etc/fstab
fi
/bin/chmod 644 /mnt1/private/etc/fstab

# Giai nen goi seed /private/var sang phan vung Data (giu nguyen numeric UID/GID)
if [ -s /mnt1/usr/share/n56_var_seed.tar.gz ]; then
    echo "  [*] Dang giai nen /usr/share/n56_var_seed.tar.gz -> /mnt2 (/private/var)..."
    ( cd /mnt2 && /usr/bin/gunzip -c /mnt1/usr/share/n56_var_seed.tar.gz | /usr/bin/tar --numeric-owner -xpf - )
else
    echo "  [WARN] Khong thay /mnt1/usr/share/n56_var_seed.tar.gz; dang copy /mnt1/private/var -> /mnt2..."
    ( cd /mnt1/private/var && /usr/bin/tar -cf - . ) | ( cd /mnt2 && /usr/bin/tar --numeric-owner -xpf - )
fi

# Xac minh 5 file song con bat buoc
echo "  [*] Xac minh 5 file song con tren ${SYS_B}:"
for f in \
    /mnt1/sbin/launchd \
    /mnt1/private/etc/fstab \
    /mnt1/System/Library/CoreServices/SpringBoard.app/SpringBoard \
    /mnt1/System/Library/Caches/com.apple.dyld/dyld_shared_cache_armv7s \
    /mnt1/private/etc/ssh/sshd_config
do
    [ -s "$f" ] || { echo "[FAIL] THIEU HOAC RONG FILE SONG CON: $f" >&2; exit 1; }
    ls -lh "$f"
done

echo "  [*] Noi dung /private/etc/fstab sau khi ghi:"
cat /mnt1/private/etc/fstab

/bin/sync
/sbin/umount /mnt2
/sbin/umount /mnt1
/bin/sync

echo "  [*] Chay fsck_hfs -n kiem tra toan ven ca 2 phan vung:"
/sbin/fsck_hfs -n "$SYS_R"
/sbin/fsck_hfs -n "$DATA_R"
EOF

echo "${LAYOUT}" > "${WORK_FLASH}/active_layout"

echo ""
echo "=============================================================================="
echo " [HOAN TAT FLASH] iOS 6.1.4 + N56AP da ghi & kiem chung 100% PASS!"
echo "   - Layout da ghi : ${LAYOUT^^} (luu tai work/flash_n56/active_layout)"
echo "   - RootFS SHA256 : ${DMG_SHA256}"
echo ""
echo " Buoc tiep theo — Boot thu moc dau tien (che do minimal):"
echo "   1. Dua iPhone 6 Plus ve DFU (giu Nguon+Home 10s, tha Nguon giu Home ~10s)."
echo "   2. Chay: bash scripts/09_boot_ios6_n56.sh minimal"
echo "=============================================================================="
