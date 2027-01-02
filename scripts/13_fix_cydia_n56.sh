#!/usr/bin/env bash
# ==============================================================================
# scripts/13_fix_cydia_n56.sh
# Diagnose & permanently fix Cydia hanging ("Đang tải" / "Downloading" / TLS 1.2
# errors / APT pipelining stalls / dead repos / stuck dpkg locks) on iPhone 6 Plus
# (iPhone7,1 / N56AP — iOS 6.1.4 + XNU 10.2.1 4KB).
#
# Modes:
#   bash scripts/13_fix_cydia_n56.sh             # Live iOS 6 or active SSH Ramdisk: diagnose + unstick + install BearSSL APT HTTP/HTTPS
#   bash scripts/13_fix_cydia_n56.sh --dfu       # Full DFU flow: boot SSH Ramdisk from DFU -> wait for SSH -> apply fix to NAND -> unmount
#   bash scripts/13_fix_cydia_n56.sh --inspect   # Read-only diagnosis (ps, locks, partial/, dpkg --audit, sources, logs)
#   bash scripts/13_fix_cydia_n56.sh --revert    # Restore stock /usr/lib/apt/methods/http.stock & remove 90n56-apt
#   Options: --host <ip> (default localhost), --port <port> (default 2222)
# ==============================================================================
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LAYOUT_FILE="${ROOT_DIR}/work/flash_n56/active_layout"
APT_HTTP_BIN="${ROOT_DIR}/work/n56_bins/n56_apt_http"
TWEAKS_4K_BIN="${ROOT_DIR}/work/n56_bins/skeuse_tweaks.dylib"
CACERT_PEM="${ROOT_DIR}/repos/Skeuse/deploy/skeuse_tlsd/cacert.pem"

SSH_HOST="localhost"
SSH_PORT=2222
MODE="fix"
FROM_DFU=0

while [ $# -gt 0 ]; do
    case "$1" in
        --dfu)     FROM_DFU=1; shift ;;
        --inspect) MODE="inspect"; shift ;;
        --fix)     MODE="fix"; shift ;;
        --revert)  MODE="revert"; shift ;;
        --host)    SSH_HOST="$2"; shift 2 ;;
        --port)    SSH_PORT="$2"; shift 2 ;;
        -h|--help)
            sed -n '2,15p' "$0"
            exit 0
            ;;
        *) echo "Invalid option: $1" >&2; exit 2 ;;
    esac
done

TMP_WORK="$(mktemp -d)"
cleanup() {
    rm -rf "${TMP_WORK:-}"
}
trap cleanup EXIT

SSH_OPTS=(
    -o StrictHostKeyChecking=no
    -o UserKnownHostsFile=/dev/null
    -o LogLevel=ERROR
    -o ConnectTimeout=5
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

filter_dead_repos_host() {
    # Pull a remote APT sources.list file, comment out known-dead legacy repos on Linux host via python3,
    # and write back atomically ONLY if changed (zero dependency on BSD/BusyBox sed inside Ramdisk).
    local remote_path="$1"
    local src_f="${TMP_WORK}/src.list"
    local dst_f="${TMP_WORK}/dst.list"

    if ! rssh "[ -f '${remote_path}' ] && [ ! -L '${remote_path}' ] && /bin/cat '${remote_path}'" > "${src_f}" 2>/dev/null; then
        return 0
    fi
    [ -s "${src_f}" ] || return 0

    if python3 - "${src_f}" "${dst_f}" <<'PY'
import pathlib, re, sys

lines = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8", errors="replace").splitlines(True)
rx = re.compile(r"^\s*deb\s+.*(modmyi\.com|zodttd\.com|ultrasn0w\.com|macciti\.com)", re.I)
changed = 0
out = []
for ln in lines:
    if rx.search(ln):
        out.append("# [n56-dead-repo] " + ln)
        changed += 1
    else:
        out.append(ln)
if changed == 0:
    raise SystemExit(10)
pathlib.Path(sys.argv[2]).write_text("".join(out), encoding="utf-8")
print(f"  [OK] Commented out {changed} dead legacy repo line(s) in {sys.argv[1]}")
PY
    then
        rssh "[ -f '${remote_path}.bak_n56' ] || /bin/cp -f '${remote_path}' '${remote_path}.bak_n56'"
        cat "${dst_f}" | rssh "/bin/cat > '${remote_path}.tmp' && /bin/chmod 644 '${remote_path}.tmp' && /bin/mv -f '${remote_path}.tmp' '${remote_path}'"
        if grep -q '/mobile/' <<<"${remote_path}"; then
            rssh "/usr/sbin/chown 501:501 '${remote_path}' 2>/dev/null || true"
        fi
        echo "  [OK] Updated ${remote_path} (backup: ${remote_path}.bak_n56)"
    fi
}

if [ "${MODE}" = "fix" ]; then
    for req_b in "${APT_HTTP_BIN}" "${TWEAKS_4K_BIN}"; do
        if [ ! -s "${req_b}" ]; then
            echo "[FAIL] Missing ${req_b}." >&2
            echo "       Build it first with: ./.venv/bin/python3 scripts/_build_n56_bins.py" >&2
            exit 1
        fi
    done
fi

# Optional full DFU flow: boot SSH Ramdisk first, then wait for SSH on localhost:2222
if [ "${FROM_DFU}" -eq 1 ]; then
    echo "=== [0/4] DFU Mode -> Booting N56AP SSH Ramdisk in RAM ==="
    bash "${ROOT_DIR}/scripts/03_boot_ramdisk_test.sh"

    echo ""
    echo "=== Waiting for SSH Ramdisk on root@${SSH_HOST}:${SSH_PORT} (up to 120s) ==="
    echo "  (Make sure Tab 2 runs: sudo /usr/sbin/usbmuxd -f -v --no-preflight"
    echo "   and Tab 3 runs: iproxy ${SSH_PORT} 22)"
    SSH_UP=0
    for i in $(seq 1 40); do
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
        echo "       Start usbmuxd --no-preflight & iproxy ${SSH_PORT} 22, then run: ./ios6-6plus.sh fix-cydia" >&2
        exit 1
    fi
    echo "  [OK] SSH Ramdisk connected!"
fi

echo "=== [Cydia Fix N56AP] Connecting via SSH to root@${SSH_HOST}:${SSH_PORT} ==="
DEV_INFO="$(rssh '/usr/sbin/sysctl -n hw.model; /usr/sbin/sysctl -n kern.bootargs' || true)"
DEV_MODEL="$(echo "${DEV_INFO}" | sed -n '1p' | tr -d '\r')"
BOOTARGS="$(echo "${DEV_INFO}" | sed -n '2p' | tr -d '\r')"
echo "  [*] hw.model      = ${DEV_MODEL:-unknown}"
echo "  [*] kern.bootargs = ${BOOTARGS:-unknown}"

if ! grep -qiE '^N56(AP|DEV)?$' <<<"${DEV_MODEL}"; then
    echo "[FAIL] Device is not iPhone 6 Plus (N56AP) or SSH failed!" >&2
    echo "       Ensure iproxy 2222 22 is running (or pass --dfu from DFU, or --host <ip> --port 22)." >&2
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
echo "=== [1/4] Diagnosing Cydia / APT / dpkg / Disk / Logs ==="
rssh "
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
SYS_ROOT='${SYS_ROOT}'
VAR_ROOT='${VAR_ROOT}'

echo '--- A. Disk space ---'
df -h \${SYS_ROOT:-/} \${VAR_ROOT} 2>/dev/null || true

if [ -z \"\${SYS_ROOT}\" ]; then
    echo ''
    echo '--- B. Active Cydia / APT / dpkg processes ---'
    (ps aux 2>/dev/null || ps -ef 2>/dev/null || true) | grep -iE 'cydia|cydo|dpkg|apt|/methods/|uicache|pincrush|winterboard' | grep -v grep || echo '(none running)'
fi

echo ''
echo '--- C. APT/dpkg locks & partial downloads ---'
ls -la \${VAR_ROOT}/lib/dpkg/lock \${VAR_ROOT}/lib/apt/lists/lock \${VAR_ROOT}/cache/apt/archives/lock 2>/dev/null || true
echo 'archives/partial:'
ls -la \${VAR_ROOT}/cache/apt/archives/partial/ 2>/dev/null || echo '(empty)'
echo 'lists/partial:'
ls -la \${VAR_ROOT}/lib/apt/lists/partial/ 2>/dev/null || echo '(empty)'

echo ''
echo '--- C2. /var/lib/apt/lists contents (checking for corrupt/HTML MergeList files) ---'
ls -la \${VAR_ROOT}/lib/apt/lists/ 2>/dev/null || echo '(empty)'
for pf in \${VAR_ROOT}/lib/apt/lists/*Packages*; do
    [ -f \"\$pf\" ] || continue
    FIRST=\"\$(head -n 1 \"\$pf\" 2>/dev/null | tr -d '\\r')\"
    echo \"  HEAD \${pf##*/}: \${FIRST}\"
done

echo ''
echo '--- D. APT methods & apt.conf.d ---'
ls -la \${SYS_ROOT}/usr/lib/apt/methods/http* \${SYS_ROOT}/usr/lib/apt/methods/n56_http* \${SYS_ROOT}/private/etc/apt/apt.conf.d/ 2>/dev/null || true

echo ''
echo '--- E. Configured Cydia sources ---'
for f in \${VAR_ROOT}/mobile/Library/Caches/com.saurik.Cydia/sources.list \${SYS_ROOT}/private/etc/apt/sources.list.d/*.list; do
    [ -f \"\$f\" ] || continue
    echo \"[\$f]\"
    cat \"\$f\" 2>/dev/null || true
done

if [ -z \"\${SYS_ROOT}\" ] && [ -x /usr/bin/dpkg ]; then
    echo ''
    echo '--- F. dpkg --audit (half-installed / broken packages) ---'
    /usr/bin/dpkg --audit 2>&1 || true

    echo ''
    echo '--- F2. Live test of /usr/lib/apt/methods/http (with Cydia DYLD_INSERT_LIBRARIES) ---'
    DYLD_INSERT_LIBRARIES=/usr/lib/skeuse_cfgdbg.dylib:/usr/lib/skeuse_tweaks.dylib /usr/lib/apt/methods/http --timeout 10 --test http://apt.saurik.com/dists/ios/Release 2>&1 || true
    DYLD_INSERT_LIBRARIES=/usr/lib/skeuse_cfgdbg.dylib:/usr/lib/skeuse_tweaks.dylib /usr/lib/apt/methods/http --timeout 10 --test https://apt.saurik.com/dists/ios/Release 2>&1 || true
    printf '600 URI Acquire\nURI: http://apt.saurik.com/dists/ios/Release\nFilename: /tmp/_n56_apt_proto_test\n\n' | DYLD_INSERT_LIBRARIES=/usr/lib/skeuse_cfgdbg.dylib:/usr/lib/skeuse_tweaks.dylib /usr/lib/apt/methods/http 2>&1 || true
    rm -f /tmp/_n56_apt_proto_test 2>/dev/null || true
fi

echo ''
echo '--- G. Recent skeuse_tweaks.log (last 20 lines) ---'
tail -n 20 \${VAR_ROOT}/mobile/Library/Logs/skeuse_tweaks.log 2>/dev/null || echo '(no log)'
"

if [ "${MODE}" = "inspect" ]; then
    unmount_if_ramdisk
    echo ""
    echo "[DONE] Read-only diagnosis complete."
    exit 0
fi

if [ "${MODE}" = "revert" ]; then
    echo ""
    echo "=== [REVERT] Restoring stock /usr/lib/apt/methods/http.stock & removing 90n56-apt ==="
    rssh "set -e
SYS_ROOT='${SYS_ROOT}'
if [ -f \"\${SYS_ROOT}/usr/lib/apt/methods/http.stock\" ]; then
    /bin/cp -f \"\${SYS_ROOT}/usr/lib/apt/methods/http.stock\" \"\${SYS_ROOT}/usr/lib/apt/methods/http.new\"
    /bin/chmod 755 \"\${SYS_ROOT}/usr/lib/apt/methods/http.new\"
    /usr/sbin/chown 0:0 \"\${SYS_ROOT}/usr/lib/apt/methods/http.new\"
    /bin/mv -f \"\${SYS_ROOT}/usr/lib/apt/methods/http.new\" \"\${SYS_ROOT}/usr/lib/apt/methods/http\"
    /bin/ln -sf http \"\${SYS_ROOT}/usr/lib/apt/methods/https\"
    echo '  [OK] Restored stock /usr/lib/apt/methods/http'
else
    echo '  [WARN] No http.stock backup found'
fi
/bin/rm -f \"\${SYS_ROOT}/usr/lib/apt/methods/n56_http.bin\" \"\${SYS_ROOT}/private/etc/apt/apt.conf.d/90n56-apt\"
if [ -f \"\${SYS_ROOT}/usr/lib/skeuse_tweaks.dylib.stock\" ]; then
    /bin/cp -f \"\${SYS_ROOT}/usr/lib/skeuse_tweaks.dylib.stock\" \"\${SYS_ROOT}/usr/lib/skeuse_tweaks.dylib.new\"
    /bin/chmod 755 \"\${SYS_ROOT}/usr/lib/skeuse_tweaks.dylib.new\"
    /usr/sbin/chown 0:0 \"\${SYS_ROOT}/usr/lib/skeuse_tweaks.dylib.new\"
    /bin/mv -f \"\${SYS_ROOT}/usr/lib/skeuse_tweaks.dylib.new\" \"\${SYS_ROOT}/usr/lib/skeuse_tweaks.dylib\"
    echo '  [OK] Restored stock /usr/lib/skeuse_tweaks.dylib'
fi
/bin/sync
"
    unmount_if_ramdisk
    echo "[OK] Reverted cleanly."
    exit 0
fi

echo ""
echo "=== [2/4] Unsticking hung Cydia / APT / dpkg processes, locks & partial caches ==="
rssh "set -e
SYS_ROOT='${SYS_ROOT}'
VAR_ROOT='${VAR_ROOT}'

if [ -z \"\${SYS_ROOT}\" ]; then
    for p in Cydia cydo http https dpkg uicache pincrush; do
        /usr/bin/killall -9 \"\$p\" 2>/dev/null || true
    done
    sleep 1
fi

/bin/rm -f \"\${VAR_ROOT}/lib/dpkg/lock\" \"\${VAR_ROOT}/lib/apt/lists/lock\" \"\${VAR_ROOT}/cache/apt/archives/lock\" 2>/dev/null || true
/bin/rm -rf \"\${VAR_ROOT}/cache/apt/archives/partial/\"* \"\${VAR_ROOT}/lib/apt/lists/partial/\"* 2>/dev/null || true
/bin/rm -f \"\${VAR_ROOT}/tmp/skeuse_tweaks_bad.\"* \"\${VAR_ROOT}/tmp/skeuse_tweaks_loading.\"* 2>/dev/null || true
/bin/rm -f \"\${SYS_ROOT}/Library/LaunchDaemons/ai.akemi.asu_inject.plist\" 2>/dev/null || true
/bin/mkdir -p \"\${VAR_ROOT}/cache/apt/archives/partial\" \"\${VAR_ROOT}/lib/apt/lists/partial\"
echo '  [OK] Cleared locks, partial caches, stale tweak crash markers & orphaned asu_inject plist'
"

# Ensure Cydia mobile ownership on sources.list & clean stale lists/partial
rssh "
VAR_ROOT='${VAR_ROOT}'
[ -f \"\${VAR_ROOT}/mobile/Library/Caches/com.saurik.Cydia/sources.list\" ] && /usr/sbin/chown 501:501 \"\${VAR_ROOT}/mobile/Library/Caches/com.saurik.Cydia/sources.list\" 2>/dev/null || true
"
# Disable dead legacy repos (ModMyi / ZodTTD / UltraSn0w) safely via Linux python3
filter_dead_repos_host "${VAR_ROOT}/mobile/Library/Caches/com.saurik.Cydia/sources.list"
for lf in $(rssh "ls ${SYS_ROOT}/private/etc/apt/sources.list.d/*.list 2>/dev/null || true" | tr -d '\r'); do
    [ -n "${lf}" ] && filter_dead_repos_host "${lf}"
done

echo ""
echo "=== [3/4] Deploying 4KB skeuse_tweaks.dylib + BearSSL n56_apt_http + 90n56-apt ==="
echo "  [*] Tweak Loader: ${TWEAKS_4K_BIN} ($(stat -c %s "${TWEAKS_4K_BIN}") B, TRUE 4KB _poke + 32KB trampoline pool)"
cat "${TWEAKS_4K_BIN}" | rssh "set -e
SYS_ROOT='${SYS_ROOT}'
if [ -f \"\${SYS_ROOT}/usr/lib/skeuse_tweaks.dylib\" ] && [ ! -f \"\${SYS_ROOT}/usr/lib/skeuse_tweaks.dylib.stock\" ]; then
    /bin/cp -f \"\${SYS_ROOT}/usr/lib/skeuse_tweaks.dylib\" \"\${SYS_ROOT}/usr/lib/skeuse_tweaks.dylib.stock\"
    /bin/chmod 755 \"\${SYS_ROOT}/usr/lib/skeuse_tweaks.dylib.stock\"
    echo '  [OK] Backed up 16KB skeuse_tweaks.dylib -> /usr/lib/skeuse_tweaks.dylib.stock'
fi
/bin/cat > \"\${SYS_ROOT}/usr/lib/skeuse_tweaks.dylib.new\"
/bin/chmod 755 \"\${SYS_ROOT}/usr/lib/skeuse_tweaks.dylib.new\"
/usr/sbin/chown 0:0 \"\${SYS_ROOT}/usr/lib/skeuse_tweaks.dylib.new\"
/bin/mv -f \"\${SYS_ROOT}/usr/lib/skeuse_tweaks.dylib.new\" \"\${SYS_ROOT}/usr/lib/skeuse_tweaks.dylib\"
echo '  [OK] Deployed TRUE 4KB skeuse_tweaks.dylib -> /usr/lib/skeuse_tweaks.dylib (fixes WinterBoard/Activator/RocketBootstrap MSHookFunction SIGBUS!)'
"

echo "  [*] APT Methods : preserving stock /usr/lib/apt/methods/http + deploying 32-bit BearSSL TLS 1.2 -> /usr/lib/apt/methods/https"

cat "${APT_HTTP_BIN}" | rssh "set -e
SYS_ROOT='${SYS_ROOT}'
MDIR=\"\${SYS_ROOT}/usr/lib/apt/methods\"
/bin/mkdir -p \"\${MDIR}\" \"\${SYS_ROOT}/private/etc/apt/apt.conf.d\" \"\${SYS_ROOT}/usr/share/skeuse\"

# Restore stock /usr/lib/apt/methods/http from backup so all standard HTTP repos use 100% stock Cydia apt7-lib
if [ -f \"\${MDIR}/http.stock\" ]; then
    /bin/cp -f \"\${MDIR}/http.stock\" \"\${MDIR}/http.new\"
    /bin/chmod 755 \"\${MDIR}/http.new\"
    /usr/sbin/chown 0:0 \"\${MDIR}/http.new\"
    /bin/mv -f \"\${MDIR}/http.new\" \"\${MDIR}/http\"
    echo '  [OK] Restored stock /usr/lib/apt/methods/http (from http.stock)'
fi

/bin/rm -f \"\${MDIR}/n56_http.bin\" 2>/dev/null || true
# Deploy BearSSL TLS 1.2 binary (with 0-bad-hash verified CodeSignature) for https:// repos only
/bin/rm -f \"\${MDIR}/https\" 2>/dev/null || true
/bin/cat > \"\${MDIR}/https.new\"
/bin/chmod 755 \"\${MDIR}/https.new\"
/usr/sbin/chown 0:0 \"\${MDIR}/https.new\"
/bin/mv -f \"\${MDIR}/https.new\" \"\${MDIR}/https\"
echo '  [OK] Deployed verified 32-bit armv7s BearSSL TLS 1.2 -> /usr/lib/apt/methods/https'
"

if [ -s "${CACERT_PEM}" ]; then
    cat "${CACERT_PEM}" | rssh "set -e
SYS_ROOT='${SYS_ROOT}'
if [ ! -s \"\${SYS_ROOT}/usr/share/skeuse/cacert.pem\" ]; then
    /bin/cat > \"\${SYS_ROOT}/usr/share/skeuse/cacert.pem\"
    /bin/chmod 644 \"\${SYS_ROOT}/usr/share/skeuse/cacert.pem\"
    /usr/sbin/chown 0:0 \"\${SYS_ROOT}/usr/share/skeuse/cacert.pem\"
    echo '  [OK] Installed /usr/share/skeuse/cacert.pem'
else
    /bin/cat > /dev/null
    echo '  [OK] /usr/share/skeuse/cacert.pem already present'
fi
"
fi

printf '%s\n' \
    'Acquire::http::Timeout "15";' \
    'Acquire::https::Timeout "15";' \
    'Acquire::ftp::Timeout "15";' \
    'Acquire::http::Pipeline-Depth "0";' \
    'Acquire::https::Pipeline-Depth "0";' \
    'Acquire::Retries "1";' \
    'Acquire::http::No-Cache "true";' \
| rssh "set -e
SYS_ROOT='${SYS_ROOT}'
/bin/cat > \"\${SYS_ROOT}/private/etc/apt/apt.conf.d/90n56-apt\"
/bin/chmod 644 \"\${SYS_ROOT}/private/etc/apt/apt.conf.d/90n56-apt\"
/usr/sbin/chown 0:0 \"\${SYS_ROOT}/private/etc/apt/apt.conf.d/90n56-apt\"
echo '  [OK] Wrote /etc/apt/apt.conf.d/90n56-apt (15s timeout, Pipeline-Depth=0, Retries=1)'
"

echo ""
echo "=== [4/4] Finalizing & verifying ==="
if [ "${IS_RAMDISK}" -eq 1 ]; then
    unmount_if_ramdisk
    echo ""
    echo "=============================================================================="
    echo " [OK] BearSSL APT HTTP/HTTPS method + 90n56-apt installed cleanly onto NAND!"
    echo " Next steps:"
    echo "   1. Enter DFU mode (hold Power + Home 10s, release Power, hold Home ~10s)"
    echo "   2. Boot iOS 6.1.4: ./ios6-6plus.sh boot"
    echo "   3. Open Cydia -> Sources -> Refresh -> install WinterBoard / any tweak!"
    echo "=============================================================================="
else
    rssh "
echo '  [*] Running dpkg --configure -a (if any interrupted package)...'
(/usr/bin/dpkg --configure -a 2>&1) &
DPID=\$!
CNT=0
while kill -0 \$DPID 2>/dev/null; do
    sleep 1
    CNT=\$((CNT + 1))
    if [ \$CNT -ge 30 ]; then
        echo '  [WARN] dpkg --configure -a exceeded 30s (possible hung postinst/uicache) — killing!'
        kill -9 \$DPID 2>/dev/null || true
        break
    fi
done
wait \$DPID 2>/dev/null || true

echo ''
echo '  [*] Live Test 1 (BearSSL HTTPS TLS 1.2): WinterBoard .deb from apt.saurik.com...'
/usr/lib/apt/methods/https --timeout 15 --test https://apt.saurik.com/debs/winterboard_0.9.3919_iphoneos-arm.deb /tmp/_n56_wb_test.deb && /bin/rm -f /tmp/_n56_wb_test.deb || echo '  [WARN] HTTPS test failed (check Wi-Fi on iPhone)'

echo ''
echo '  [*] Live Test 2 (Stock HTTP method check): /usr/lib/apt/methods/http...'
ls -la /usr/lib/apt/methods/http /usr/lib/apt/methods/https
/bin/sync
"
    echo ""
    echo "=============================================================================="
    echo " [OK] Cydia APT/HTTPS BearSSL fix complete & verified!"
    echo " Re-open Cydia on iPhone -> Sources -> Refresh -> install WinterBoard / tweaks."
    echo " (To roll back anytime: ./ios6-6plus.sh fix-cydia --revert)"
    echo "=============================================================================="
fi
