#!/usr/bin/env bash
# ==============================================================================
# scripts/11_deploy_ui_fix_n56.sh
# Day truc tiep SkeuseFullScreen.dylib v2 (5.5" 360x640pt @3x) + sua khoa PEM
# cho OpenSSH 6.7p1 tren iPhone 6 Plus (KHONG CAN FLASH LAI!).
#
# Ho tro 3 che do:
#   1. Live qua USB iproxy  : bash scripts/11_deploy_ui_fix_n56.sh
#   2. Live qua Wi-Fi IP    : bash scripts/11_deploy_ui_fix_n56.sh --host 192.168.x.x --port 22
#   3. Qua SSH Ramdisk      : bash scripts/11_deploy_ui_fix_n56.sh --ramdisk
#      (mount /dev/disk0s2 & /dev/disk0s1, cai SkeuseFullScreen.dylib v2 + sinh khoa
#       host PEM cho OpenSSH 6.7p1 + /var/empty, unmount sach trong 5 giay!)
# ==============================================================================
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DYLIB="${ROOT_DIR}/work/n56_bins/SkeuseFullScreen.dylib"
PLIST="${ROOT_DIR}/work/n56_bins/SkeuseFullScreen.plist"
LDID="${ROOT_DIR}/work/tools_bin/ldid"
LAYOUT_FILE="${ROOT_DIR}/work/flash_n56/active_layout"

SSH_HOST="localhost"
SSH_PORT=2222
RAMDISK_MODE=0

while [ $# -gt 0 ]; do
    case "$1" in
        --host)    SSH_HOST="$2"; shift 2 ;;
        --port)    SSH_PORT="$2"; shift 2 ;;
        --ramdisk) RAMDISK_MODE=1; shift ;;
        -h|--help)
            echo "Cach dung: bash $0 [--host localhost] [--port 2222] [--ramdisk]"
            exit 0
            ;;
        *) echo "Tham so khong hop le: $1" >&2; exit 2 ;;
    esac
done

[ -s "${DYLIB}" ] || { echo "[FAIL] Thieu ${DYLIB}. Chay ./.venv/bin/python3 scripts/_build_n56_bins.py" >&2; exit 1; }
if [ -x "${LDID}" ]; then
    "${LDID}" -S "${DYLIB}"
fi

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
        sshpass -p "${SSHPW:-alpine}" ssh "${SSH_OPTS[@]}" "root@${SSH_HOST}" "$@"
    else
        ssh "${SSH_OPTS[@]}" "root@${SSH_HOST}" "$@"
    fi
}

# Sinh san cap khoa PEM chuan OpenSSH 6.7p1 de dam bao sshd tren iOS 6 luon len
TMP_KEYS="$(mktemp -d)"
trap 'rm -rf "${TMP_KEYS}"' EXIT
ssh-keygen -q -m PEM -t rsa -N "" -f "${TMP_KEYS}/ssh_host_rsa_key"
ssh-keygen -q -m PEM -t ecdsa -N "" -f "${TMP_KEYS}/ssh_host_ecdsa_key"

echo "=== [UI Fix 5.5\" N56AP] Ket noi SSH toi root@${SSH_HOST}:${SSH_PORT} ==="
DEV_MODEL="$(rssh '/usr/sbin/sysctl -n hw.model 2>/dev/null || echo unknown' | tr -d '\r')"
echo "  [*] hw.model = ${DEV_MODEL}"
if ! grep -qiE '^N56(AP|DEV)?$' <<<"${DEV_MODEL}"; then
    echo "[FAIL] Khong phai iPhone 6 Plus (N56AP)!" >&2
    exit 1
fi

if [ "${RAMDISK_MODE}" -eq 1 ]; then
    LAYOUT="$(cat "${LAYOUT_FILE}" 2>/dev/null || echo gpt)"
    if [ "${LAYOUT}" = "gpt" ]; then
        SYS_B="/dev/disk0s2"; SYS_R="/dev/rdisk0s2"
        DATA_B="/dev/disk0s1"; DATA_R="/dev/rdisk0s1"
    else
        SYS_B="/dev/disk0s1s1"; SYS_R="/dev/rdisk0s1s1"
        DATA_B="/dev/disk0s1s2"; DATA_R="/dev/rdisk0s1s2"
    fi
    echo "=== [RAMDISK MODE] fsck_hfs -fy & Mount ${SYS_B} & ${DATA_B} ==="
    rssh "set -e; /sbin/umount /mnt1 2>/dev/null || true; /sbin/umount /mnt2 2>/dev/null || true; /bin/mkdir -p /mnt1 /mnt2; /sbin/fsck_hfs -fy ${SYS_R}; /sbin/fsck_hfs -fy ${DATA_R} || true; /sbin/mount_hfs ${SYS_B} /mnt1; /sbin/mount_hfs ${DATA_B} /mnt2"

    DST_DIR="/mnt1/Library/MobileSubstrate/DynamicLibraries"
    echo "=== [1/3] Cap nhat SkeuseFullScreen.dylib v2 ($(stat -c %s "${DYLIB}") B) ==="
    rssh "/bin/cp -f ${DST_DIR}/SkeuseFullScreen.dylib ${DST_DIR}/SkeuseFullScreen.dylib.bak 2>/dev/null || true"
    cat "${DYLIB}" | rssh "/bin/cat > ${DST_DIR}/SkeuseFullScreen.dylib && /bin/chmod 755 ${DST_DIR}/SkeuseFullScreen.dylib && /usr/sbin/chown 0:0 ${DST_DIR}/SkeuseFullScreen.dylib"
    cat "${PLIST}" | rssh "/bin/cat > ${DST_DIR}/SkeuseFullScreen.plist && /bin/chmod 644 ${DST_DIR}/SkeuseFullScreen.plist && /usr/sbin/chown 0:0 ${DST_DIR}/SkeuseFullScreen.plist"

    echo "=== [2/3] Sua khoa host PEM cho OpenSSH 6.7p1 + /var/empty + xoa cache ban phim ==="
    for k in ssh_host_rsa_key ssh_host_ecdsa_key; do
        cat "${TMP_KEYS}/${k}" | rssh "/bin/cat > /mnt1/private/etc/ssh/${k} && /bin/chmod 600 /mnt1/private/etc/ssh/${k} && /usr/sbin/chown 0:0 /mnt1/private/etc/ssh/${k}"
        cat "${TMP_KEYS}/${k}.pub" | rssh "/bin/cat > /mnt1/private/etc/ssh/${k}.pub && /bin/chmod 644 /mnt1/private/etc/ssh/${k}.pub && /usr/sbin/chown 0:0 /mnt1/private/etc/ssh/${k}.pub"
    done
    rssh "/bin/mkdir -p /mnt2/empty && /bin/chmod 755 /mnt2/empty && /usr/sbin/chown 0:0 /mnt2/empty; /bin/rm -rf /mnt2/mobile/Library/Caches/com.apple.keyboards/* /mnt2/tmp/doublesix_appsize.log 2>/dev/null || true"

    echo "=== [3/3] Sync & unmount sach ==="
    rssh "/bin/sync; /sbin/umount /mnt2; /sbin/umount /mnt1; /bin/sync"

    echo ""
    echo "=============================================================================="
    echo " [XONG] Da cai SkeuseFullScreen.dylib v2 + sua OpenSSH PEM thanh cong!"
    echo " Bay gio dua may ve DFU va boot lai ban full:"
    echo "   bash scripts/09_boot_ios6_n56.sh full"
    echo "=============================================================================="
    exit 0
fi

# Che do Live iOS 6 (qua USB iproxy hoac Wi-Fi IP)
DST_DIR="/Library/MobileSubstrate/DynamicLibraries"
echo "=== [1/3] Sao luu ban cu & day SkeuseFullScreen.dylib v2 ($(stat -c %s "${DYLIB}") B) ==="
rssh "cp -f ${DST_DIR}/SkeuseFullScreen.dylib ${DST_DIR}/SkeuseFullScreen.dylib.bak 2>/dev/null || true"
cat "${DYLIB}" | rssh "cat > ${DST_DIR}/SkeuseFullScreen.dylib.new && chmod 755 ${DST_DIR}/SkeuseFullScreen.dylib.new && chown 0:0 ${DST_DIR}/SkeuseFullScreen.dylib.new && mv -f ${DST_DIR}/SkeuseFullScreen.dylib.new ${DST_DIR}/SkeuseFullScreen.dylib"
cat "${PLIST}" | rssh "cat > ${DST_DIR}/SkeuseFullScreen.plist && chmod 644 ${DST_DIR}/SkeuseFullScreen.plist && chown 0:0 ${DST_DIR}/SkeuseFullScreen.plist"

echo "=== [2/3] Xoa cache ban phim cu & sync ==="
rssh "rm -rf /var/mobile/Library/Caches/com.apple.keyboards/* /private/var/tmp/doublesix_appsize.log 2>/dev/null || true; sync"

echo "=== [3/3] Respring SpringBoard de ap dung ngay giao dien 5.5\" moi ==="
rssh "killall -9 SpringBoard Preferences 2>/dev/null || true"

echo ""
echo "=============================================================================="
echo " [XONG] Da cap nhat SkeuseFullScreen.dylib v2 (5.5\" 360x640pt @3x) & Respring!"
echo "=============================================================================="
