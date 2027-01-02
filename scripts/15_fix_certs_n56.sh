#!/usr/bin/env bash
# ==============================================================================
# scripts/15_fix_certs_n56.sh
# Install ALL 122+ modern Root CA certificates (ISRG Root X1/X2, DigiCert G2-G5,
# Google GTS Root R1/R3/R4, Apple Root CA G2/G3, GlobalSign, Sectigo/USERTrust,
# Amazon, Microsoft, SSL.com, GoDaddy, etc.) directly into iOS 6.1.4 TrustStore
# AND repair /private/var/Keychains (64:0 _securityd:wheel) + ConfigurationProfiles
# (501:501 mobile) so manual profile/certificate installs from Safari (including
# tlsroot.litten.ca) verify and install cleanly on iPhone 6 Plus (N56AP).
#
# Modes:
#   bash scripts/15_fix_certs_n56.sh             # Live iOS 6 (or active SSH Ramdisk)
#   bash scripts/15_fix_certs_n56.sh --dfu       # Full DFU flow (boot Ramdisk -> repair NAND -> unmount)
#   bash scripts/15_fix_certs_n56.sh --inspect   # Read-only inspection (TrustStore rows, Keychains perms, clock)
#   Options: --host <ip> (default localhost), --port <port> (default 2222)
# ==============================================================================
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="${ROOT_DIR}/.venv/bin/python3"
TS_BUILDER="${ROOT_DIR}/scripts/_truststore_n56.py"
CACERT_PEM="${ROOT_DIR}/repos/Skeuse/deploy/skeuse_tlsd/cacert.pem"
LAYOUT_FILE="${ROOT_DIR}/work/flash_n56/active_layout"

SSH_HOST="localhost"
SSH_PORT=2222
MODE="fix"
FROM_DFU=0

while [ $# -gt 0 ]; do
    case "$1" in
        --dfu)     FROM_DFU=1; shift ;;
        --inspect) MODE="inspect"; shift ;;
        --fix)     MODE="fix"; shift ;;
        --host)    SSH_HOST="$2"; shift 2 ;;
        --port)    SSH_PORT="$2"; shift 2 ;;
        -h|--help)
            sed -n '2,18p' "$0"
            exit 0
            ;;
        *) echo "Invalid option: $1" >&2; exit 2 ;;
    esac
done

[ -x "${PY}" ] || { echo "[FAIL] Missing ${PY}. Run ./ios6-6plus.sh setup first." >&2; exit 1; }
[ -f "${TS_BUILDER}" ] || { echo "[FAIL] Missing ${TS_BUILDER}" >&2; exit 1; }
[ -s "${CACERT_PEM}" ] || { echo "[FAIL] Missing ${CACERT_PEM}. Run ./ios6-6plus.sh setup first." >&2; exit 1; }

TMP_WORK="$(mktemp -d)"
cleanup() {
    rm -rf "${TMP_WORK:-}"
}
trap cleanup EXIT

SSH_OPTS=(
    -o StrictHostKeyChecking=no
    -o UserKnownHostsFile=/dev/null
    -o LogLevel=ERROR
    -o ConnectTimeout=6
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

if [ "${FROM_DFU}" -eq 1 ]; then
    echo "=== [0/4] DFU Mode -> Booting N56AP SSH Ramdisk in RAM ==="
    bash "${ROOT_DIR}/scripts/03_boot_ramdisk_test.sh"

    echo ""
    echo "=== Waiting for SSH Ramdisk on root@${SSH_HOST}:${SSH_PORT} (up to 120s) ==="
    echo "  (Make sure Tab 2 runs: sudo /usr/sbin/usbmuxd -f -v --no-preflight"
    echo "   and Tab 3 runs: iproxy ${SSH_PORT} 22)"
    SSH_UP=0
    for _ in $(seq 1 40); do
        if rssh "echo OK" >/dev/null 2>&1; then
            SSH_UP=1
            break
        fi
        printf "."
        sleep 3
    done
    echo ""
    if [ "${SSH_UP}" -ne 1 ]; then
        echo "[FAIL] Timed out waiting for SSH Ramdisk on ${SSH_HOST}:${SSH_PORT}." >&2
        exit 1
    fi
    echo "  [OK] SSH Ramdisk connected!"
fi

echo "=== [Root CA & TrustStore Fix N56AP] Connecting via SSH to root@${SSH_HOST}:${SSH_PORT} ==="
DEV_INFO="$(rssh '/usr/sbin/sysctl -n hw.model; /usr/sbin/sysctl -n kern.bootargs' || true)"
DEV_MODEL="$(echo "${DEV_INFO}" | sed -n '1p' | tr -d '\r')"
BOOTARGS="$(echo "${DEV_INFO}" | sed -n '2p' | tr -d '\r')"
echo "  [*] hw.model      = ${DEV_MODEL:-unknown}"
echo "  [*] kern.bootargs = ${BOOTARGS:-unknown}"

if ! grep -qiE '^N56(AP|DEV)?$' <<<"${DEV_MODEL}"; then
    echo "[FAIL] Device is not iPhone 6 Plus (N56AP) or SSH connection failed!" >&2
    exit 1
fi

IS_RAMDISK=0
if grep -q 'rd=md0' <<<"${BOOTARGS}"; then
    IS_RAMDISK=1
    LAYOUT="$(cat "${LAYOUT_FILE}" 2>/dev/null || echo gpt)"
    if [ "${LAYOUT}" = "gpt" ]; then
        SYS_B="/dev/disk0s2"; SYS_R="/dev/rdisk0s2"
        DATA_B="/dev/disk0s1"; DATA_R="/dev/rdisk0s1"
    else
        SYS_B="/dev/disk0s1s1"; SYS_R="/dev/rdisk0s1s1"
        DATA_B="/dev/disk0s1s2"; DATA_R="/dev/rdisk0s1s2"
    fi
    echo "  [*] Mode          = SSH Ramdisk (${SYS_B} -> /mnt1, ${DATA_B} -> /mnt2)"
    rssh "set -e; /sbin/umount /mnt2 2>/dev/null || true; /sbin/umount /mnt1 2>/dev/null || true; /bin/mkdir -p /mnt1 /mnt2; /sbin/fsck_hfs -fy ${SYS_R} >/dev/null 2>&1 || true; /sbin/fsck_hfs -fy ${DATA_R} >/dev/null 2>&1 || true; /sbin/mount_hfs ${SYS_B} /mnt1; /sbin/mount_hfs ${DATA_B} /mnt2"
    SYS_ROOT="/mnt1"
    VAR_ROOT="/mnt2"
else
    echo "  [*] Mode          = Live iOS 6.1.4"
    SYS_ROOT=""
    VAR_ROOT="/private/var"
fi

unmount_if_ramdisk() {
    if [ "${IS_RAMDISK}" -eq 1 ]; then
        rssh "/bin/sync; /sbin/umount /mnt2 2>/dev/null || true; /sbin/umount /mnt1 2>/dev/null || true; /bin/sync" || true
    fi
}

echo ""
echo "=== [1/4] Inspecting current Keychains, TrustStore, ConfigurationProfiles & clock ==="
rssh "
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
echo '--- Device clock ---'
date
echo '--- /var/Keychains ---'
ls -la '${VAR_ROOT}/Keychains' 2>/dev/null || echo '  (missing)'
echo '--- /var/mobile/Library/ConfigurationProfiles ---'
ls -ld '${VAR_ROOT}/mobile/Library/ConfigurationProfiles' 2>/dev/null || echo '  (missing)'
echo '--- securityd / profiled / skeuse_tlsd ---'
ps aux 2>/dev/null | grep -E 'securityd|profiled|skeuse_tlsd' | grep -v grep || true
"

# Pull existing TrustStore.sqlite3 from device to count/preserve user-installed roots
DEV_TS="${TMP_WORK}/device_TrustStore.sqlite3"
rssh "/bin/cat '${VAR_ROOT}/Keychains/TrustStore.sqlite3' 2>/dev/null || true" > "${DEV_TS}" || true
if [ -s "${DEV_TS}" ]; then
    "${PY}" - "${DEV_TS}" <<'PY'
import sqlite3, sys
p = sys.argv[1]
try:
    con = sqlite3.connect(p)
    cnt = con.execute("SELECT COUNT(*) FROM tsettings").fetchone()[0]
    chk = con.execute("PRAGMA integrity_check").fetchone()[0]
    con.close()
    print(f"  [*] Existing device TrustStore.sqlite3: {cnt} root CA(s), integrity={chk}")
except Exception as e:
    print(f"  [WARN] Existing device TrustStore.sqlite3 unreadable/corrupt: {e}")
PY
else
    echo "  [*] Device TrustStore.sqlite3 is currently missing or empty"
fi

if [ "${MODE}" = "inspect" ]; then
    unmount_if_ramdisk
    echo "[DONE] Read-only certificate inspection finished."
    exit 0
fi

echo ""
echo "=== [2/4] Building unified 122+ modern Root CA TrustStore.sqlite3 (Mozilla NSS + Apple G2/G3 + existing) ==="
NEW_TS="${TMP_WORK}/TrustStore_n56.sqlite3"
if [ -s "${DEV_TS}" ]; then
    "${PY}" "${TS_BUILDER}" --existing "${DEV_TS}" --out "${NEW_TS}"
else
    "${PY}" "${TS_BUILDER}" --out "${NEW_TS}"
fi

echo ""
echo "=== [3/4] Deploying TrustStore.sqlite3 + cacert.pem & fixing _securityd (64:0) / mobile (501:501) ownership ==="
if [ "${IS_RAMDISK}" -eq 0 ]; then
    # Stop securityd & profiled briefly before atomic swap so SQLite locks are clean
    rssh "export PATH=/usr/sbin:/usr/bin:/sbin:/bin; killall -9 securityd profiled 2>/dev/null || true"
fi

rssh "export PATH=/usr/sbin:/usr/bin:/sbin:/bin; mkdir -p '${VAR_ROOT}/Keychains' '${VAR_ROOT}/mobile/Library/ConfigurationProfiles' '${SYS_ROOT}/usr/share/skeuse' '${SYS_ROOT}/private/etc/ssl/certs' '${SYS_ROOT}/System/Library/Security/Certificates.bundle'"

# Backup old TrustStore if present
rssh "export PATH=/usr/sbin:/usr/bin:/sbin:/bin; [ -f '${VAR_ROOT}/Keychains/TrustStore.sqlite3' ] && cp -f '${VAR_ROOT}/Keychains/TrustStore.sqlite3' '${VAR_ROOT}/Keychains/TrustStore.sqlite3.bak_n56' || true"

# Remove stale root-owned SQLite journal/wal/shm files that block _securityd (UID 64)
rssh "export PATH=/usr/sbin:/usr/bin:/sbin:/bin; rm -f '${VAR_ROOT}/Keychains/TrustStore.sqlite3-journal' '${VAR_ROOT}/Keychains/TrustStore.sqlite3-wal' '${VAR_ROOT}/Keychains/TrustStore.sqlite3-shm' 2>/dev/null || true"

# Atomic deploy of unified 122+ root TrustStore.sqlite3
cat "${NEW_TS}" | rssh "export PATH=/usr/sbin:/usr/bin:/sbin:/bin; cat > '${VAR_ROOT}/Keychains/TrustStore.sqlite3.n56_new' && mv -f '${VAR_ROOT}/Keychains/TrustStore.sqlite3.n56_new' '${VAR_ROOT}/Keychains/TrustStore.sqlite3'"
cat "${NEW_TS}" | rssh "export PATH=/usr/sbin:/usr/bin:/sbin:/bin; cat > '${SYS_ROOT}/System/Library/Security/Certificates.bundle/TrustStore.sqlite3.n56_new' && mv -f '${SYS_ROOT}/System/Library/Security/Certificates.bundle/TrustStore.sqlite3.n56_new' '${SYS_ROOT}/System/Library/Security/Certificates.bundle/TrustStore.sqlite3' && chmod 644 '${SYS_ROOT}/System/Library/Security/Certificates.bundle/TrustStore.sqlite3' && chown 0:0 '${SYS_ROOT}/System/Library/Security/Certificates.bundle/TrustStore.sqlite3'"

# Deploy latest Mozilla cacert.pem for skeuse_tlsd & BearSSL HTTPS APT
cat "${CACERT_PEM}" | rssh "export PATH=/usr/sbin:/usr/bin:/sbin:/bin; cat > '${SYS_ROOT}/usr/share/skeuse/cacert.pem' && chmod 644 '${SYS_ROOT}/usr/share/skeuse/cacert.pem' && chown 0:0 '${SYS_ROOT}/usr/share/skeuse/cacert.pem'"
cat "${CACERT_PEM}" | rssh "export PATH=/usr/sbin:/usr/bin:/sbin:/bin; cat > '${SYS_ROOT}/private/etc/ssl/certs/cacert.pem' && chmod 644 '${SYS_ROOT}/private/etc/ssl/certs/cacert.pem' && chown 0:0 '${SYS_ROOT}/private/etc/ssl/certs/cacert.pem'"

# Fix ownership & permissions (matches real iOS 6 _securityd:wheel = 64:0):
#   - /private/var/Keychains -> 64:0 (_securityd:wheel) so securityd can READ & WRITE TrustStore + keychain-2.db!
#   - /private/var/mobile/Library/ConfigurationProfiles -> 501:501 (mobile:mobile) so profiled can install profiles!
rssh "
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
chown -R 64:0 '${VAR_ROOT}/Keychains'
chmod 755 '${VAR_ROOT}/Keychains'
chmod 644 '${VAR_ROOT}/Keychains/TrustStore.sqlite3'
[ -f '${VAR_ROOT}/Keychains/keychain-2.db' ] && chmod 600 '${VAR_ROOT}/Keychains/keychain-2.db' || true
[ -f '${VAR_ROOT}/Keychains/caissuercache.sqlite3' ] && chmod 600 '${VAR_ROOT}/Keychains/caissuercache.sqlite3' || true
chown -R 501:501 '${VAR_ROOT}/mobile/Library/ConfigurationProfiles'
chmod 755 '${VAR_ROOT}/mobile/Library/ConfigurationProfiles'
sync
"

echo ""
echo "=== [4/4] Verifying permissions & reloading securityd / profiled / skeuse_tlsd ==="
rssh "
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
ls -ld '${VAR_ROOT}/Keychains' '${VAR_ROOT}/Keychains/TrustStore.sqlite3' '${VAR_ROOT}/mobile/Library/ConfigurationProfiles'
"

if [ "${IS_RAMDISK}" -eq 0 ]; then
    rssh "export PATH=/usr/sbin:/usr/bin:/sbin:/bin; killall -9 securityd profiled skeuse_tlsd 2>/dev/null || true"
    echo "  [OK] Reloaded securityd, profiled & skeuse_tlsd — all 122+ modern Root CAs are active immediately!"
else
    unmount_if_ramdisk
    echo "  [OK] Cleanly unmounted NAND. Enter DFU and run: ./ios6-6plus.sh boot"
fi

echo ""
echo "=============================================================================="
echo " [DONE] 122+ Modern Root CAs + Keychains (64:0) + profiled (501:501) FIXED!"
echo "   - Every modern Root CA (ISRG X1/X2, DigiCert G2-G5, Google GTS R1/R3/R4,"
echo "     Apple G2/G3, Sectigo, GlobalSign, Amazon, Microsoft, SSL.com) is now"
echo "     installed directly in TrustStore.sqlite3 — no need to tap certs on"
echo "     tlsroot.litten.ca manually!"
echo "   - Manual profile/cert installs from Safari & Settings also work now."
echo "   - Note: Verify Settings -> General -> Date & Time is set accurately."
echo "=============================================================================="
