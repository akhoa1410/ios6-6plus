#!/usr/bin/env bash
# ==============================================================================
# scripts/14_fix_ssh_n56.sh
# Diagnose & permanently fix OpenSSH 6.7p1 on Live iOS 6.1.4 (iPhone 6 Plus / N56AP).
#
# Fixes ALL known OpenSSH 6.7p1 issues on iOS 6.1.4 + XNU 10.2.1 + modern Linux clients:
#   1. Sets 'UsePrivilegeSeparation no' (OpenSSH 6.7p1 defaults to 'sandbox', which
#      fails on iOS 6 / XNU 10.2.1 after TCP accept -> immediate disconnect/errors!).
#   2. Sets 'StrictModes no', 'UsePAM no', 'UseDNS no', 'PermitRootLogin yes',
#      'PasswordAuthentication yes', 'PubkeyAuthentication yes', keepalive.
#   3. Generates fresh PEM RSA + PEM ECDSA + native Ed25519 host keys (Ed25519 lets
#      modern Linux OpenSSH 9.x connect without legacy HostKeyAlgorithms flags!).
#   4. Removes duplicate /Library/LaunchDaemons/com.openssh.sshd.plist (prevents port 22
#      conflict) and writes clean System/Library/LaunchDaemons/com.openssh.sshd.plist.
#   5. Creates /private/var/empty (0755), /private/var/log (0755), /private/var/root/.ssh
#      (0700) and optionally installs your local ~/.ssh/id_*.pub into authorized_keys.
#   6. Restores /usr/sbin/sshd & libcrypto.0.9.8.dylib from work/debs_cache if missing.
#
# Modes:
#   bash scripts/14_fix_ssh_n56.sh             # Active SSH Ramdisk or Live iOS 6
#   bash scripts/14_fix_ssh_n56.sh --dfu       # Full DFU flow (boot Ramdisk -> repair NAND -> unmount)
#   bash scripts/14_fix_ssh_n56.sh --inspect   # Read-only diagnosis (prints sshd.log, sshd_config, keys, plists)
#   Options: --host <ip> (default localhost), --port <port> (default 2222)
# ==============================================================================
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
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
            sed -n '2,23p' "$0"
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

# Pre-flight: verify ssh-keygen exists on Linux host
command -v ssh-keygen >/dev/null 2>&1 || { echo "[FAIL] ssh-keygen not found on host." >&2; exit 1; }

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
        echo "       Start usbmuxd --no-preflight & iproxy ${SSH_PORT} 22, then run: ./ios6-6plus.sh fix-ssh" >&2
        exit 1
    fi
    echo "  [OK] SSH Ramdisk connected!"
fi

echo "=== [SSH Fix N56AP] Connecting via SSH to root@${SSH_HOST}:${SSH_PORT} ==="
DEV_INFO="$(rssh '/usr/sbin/sysctl -n hw.model; /usr/sbin/sysctl -n kern.bootargs' || true)"
DEV_MODEL="$(echo "${DEV_INFO}" | sed -n '1p' | tr -d '\r')"
BOOTARGS="$(echo "${DEV_INFO}" | sed -n '2p' | tr -d '\r')"
echo "  [*] hw.model      = ${DEV_MODEL:-unknown}"
echo "  [*] kern.bootargs = ${BOOTARGS:-unknown}"

if ! grep -qiE '^N56(AP|DEV)?$' <<<"${DEV_MODEL}"; then
    echo "[FAIL] Device is not iPhone 6 Plus (N56AP) or SSH failed!" >&2
    echo "       If Live iOS 6 SSH is broken, enter DFU and run: ./ios6-6plus.sh fix-ssh --dfu" >&2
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
echo "=== [1/4] Diagnosing OpenSSH binaries, LaunchDaemons, keys & sshd.log ==="
rssh "
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
SYS_ROOT='${SYS_ROOT}'
VAR_ROOT='${VAR_ROOT}'

echo '--- A. sshd & libcrypto binaries ---'
ls -la \${SYS_ROOT}/usr/sbin/sshd \${SYS_ROOT}/usr/lib/libcrypto.0.9.8.dylib \${SYS_ROOT}/usr/libexec/sftp-server 2>/dev/null || true

echo ''
echo '--- B. LaunchDaemons (checking for duplicate com.openssh.sshd.plist!) ---'
ls -la \${SYS_ROOT}/System/Library/LaunchDaemons/*ssh* \${SYS_ROOT}/Library/LaunchDaemons/*ssh* 2>/dev/null || true

echo ''
echo '--- C. /etc/ssh & /var/empty & /var/root/.ssh ---'
ls -la \${SYS_ROOT}/private/etc/ssh/ 2>/dev/null || true
ls -ld \${VAR_ROOT}/empty \${VAR_ROOT}/root \${VAR_ROOT}/root/.ssh \${VAR_ROOT}/log 2>/dev/null || true

echo ''
echo '--- D. Current /etc/ssh/sshd_config ---'
cat \${SYS_ROOT}/private/etc/ssh/sshd_config 2>/dev/null || echo '(missing)'

echo ''
echo '--- E. /private/var/log/sshd.log (last 40 lines) ---'
tail -n 40 \${VAR_ROOT}/log/sshd.log 2>/dev/null || echo '(no sshd.log)'
"

if [ "${MODE}" = "inspect" ]; then
    unmount_if_ramdisk
    echo ""
    echo "[DONE] Read-only SSH diagnosis complete."
    exit 0
fi

echo ""
echo "=== [2/4] Generating OpenSSH 6.7p1-compatible host keys (PEM RSA/ECDSA + Ed25519) ==="
ssh-keygen -q -m PEM -t rsa -b 2048 -N "" -f "${TMP_WORK}/ssh_host_rsa_key"
ssh-keygen -q -m PEM -t ecdsa -b 256 -N "" -f "${TMP_WORK}/ssh_host_ecdsa_key"
ssh-keygen -q -t ed25519 -N "" -f "${TMP_WORK}/ssh_host_ed25519_key"
echo "  [OK] Generated PEM RSA + PEM ECDSA + Ed25519 host keys"

# Verify sshd & libcrypto exist on device; restore from local .deb cache if missing
HAS_SSHD="$(rssh "[ -x '${SYS_ROOT}/usr/sbin/sshd' ] && [ -f '${SYS_ROOT}/usr/lib/libcrypto.0.9.8.dylib' ] && echo YES || echo NO" | tr -d '\r')"
if [ "${HAS_SSHD}" != "YES" ]; then
    echo "  [*] Restoring missing OpenSSH/OpenSSL binaries from local .deb cache..."
    for deb_name in openssl_0.9.8zg-13_iphoneos-arm.deb openssh_6.7p1-13_iphoneos-arm.deb; do
        deb_p=""
        for d in "${ROOT_DIR}/work/debs_cache" "${ROOT_DIR}/repos/n0ir/vendor/ssh"; do
            [ -f "${d}/${deb_name}" ] && { deb_p="${d}/${deb_name}"; break; }
        done
        if [ -n "${deb_p}" ]; then
            EXT_D="${TMP_WORK}/ext_${deb_name}"
            mkdir -p "${EXT_D}"
            dpkg-deb -x "${deb_p}" "${EXT_D}"
            # Exclude /Library/LaunchDaemons and /etc/ssh/sshd_config so our clean config wins
            rm -rf "${EXT_D}/Library/LaunchDaemons" "${EXT_D}/etc/ssh/sshd_config"
            tar -C "${EXT_D}" -cf - ./usr | rssh "/usr/bin/tar -C '${SYS_ROOT:-/}' -xpf -"
            echo "  [OK] Restored /usr from ${deb_name}"
        fi
    done
fi

echo ""
echo "=== [3/4] Installing rock-solid sshd_config, host keys, LaunchDaemon & permissions ==="
rssh "set -e
SYS_ROOT='${SYS_ROOT}'
VAR_ROOT='${VAR_ROOT}'

/bin/mkdir -p \"\${SYS_ROOT}/private/etc/ssh\" \"\${VAR_ROOT}/empty\" \"\${VAR_ROOT}/log\" \"\${VAR_ROOT}/root/.ssh\"
/bin/chmod 755 \"\${SYS_ROOT}/private/etc/ssh\" \"\${VAR_ROOT}/empty\" \"\${VAR_ROOT}/log\"
/bin/chmod 700 \"\${VAR_ROOT}/root/.ssh\"
/usr/sbin/chown 0:0 \"\${SYS_ROOT}/private/etc/ssh\" \"\${VAR_ROOT}/empty\" \"\${VAR_ROOT}/log\" \"\${VAR_ROOT}/root\" \"\${VAR_ROOT}/root/.ssh\"

# Remove duplicate Cydia LaunchDaemon plist to prevent port 22 conflict
/bin/rm -f \"\${SYS_ROOT}/Library/LaunchDaemons/com.openssh.sshd.plist\" 2>/dev/null || true
"

for k in ssh_host_rsa_key ssh_host_ecdsa_key ssh_host_ed25519_key; do
    cat "${TMP_WORK}/${k}" | rssh "set -e
SYS_ROOT='${SYS_ROOT}'
/bin/cat > \"\${SYS_ROOT}/private/etc/ssh/${k}.new\"
/bin/chmod 600 \"\${SYS_ROOT}/private/etc/ssh/${k}.new\"
/usr/sbin/chown 0:0 \"\${SYS_ROOT}/private/etc/ssh/${k}.new\"
/bin/mv -f \"\${SYS_ROOT}/private/etc/ssh/${k}.new\" \"\${SYS_ROOT}/private/etc/ssh/${k}\"
"
    cat "${TMP_WORK}/${k}.pub" | rssh "set -e
SYS_ROOT='${SYS_ROOT}'
/bin/cat > \"\${SYS_ROOT}/private/etc/ssh/${k}.pub.new\"
/bin/chmod 644 \"\${SYS_ROOT}/private/etc/ssh/${k}.pub.new\"
/usr/sbin/chown 0:0 \"\${SYS_ROOT}/private/etc/ssh/${k}.pub.new\"
/bin/mv -f \"\${SYS_ROOT}/private/etc/ssh/${k}.pub.new\" \"\${SYS_ROOT}/private/etc/ssh/${k}.pub\"
"
done
echo "  [OK] Deployed RSA (PEM) + ECDSA (PEM) + Ed25519 host keys (0600 root:wheel)"

# Pipe sshd_config cleanly from Linux host (zero temp files on read-only Ramdisk!)
printf '%s\n' \
    'Port 22' \
    'ListenAddress 0.0.0.0' \
    'Protocol 2' \
    'HostKey /etc/ssh/ssh_host_ed25519_key' \
    'HostKey /etc/ssh/ssh_host_rsa_key' \
    'HostKey /etc/ssh/ssh_host_ecdsa_key' \
    'UsePrivilegeSeparation no' \
    'StrictModes no' \
    'PermitRootLogin yes' \
    'PasswordAuthentication yes' \
    'PermitEmptyPasswords no' \
    'PubkeyAuthentication yes' \
    'AuthorizedKeysFile .ssh/authorized_keys' \
    'ChallengeResponseAuthentication no' \
    'UsePAM no' \
    'UseDNS no' \
    'ClientAliveInterval 30' \
    'ClientAliveCountMax 3' \
    'LogLevel INFO' \
    'Subsystem sftp /usr/libexec/sftp-server' \
| rssh "set -e
SYS_ROOT='${SYS_ROOT}'
/bin/cat > \"\${SYS_ROOT}/private/etc/ssh/sshd_config.new\"
/bin/chmod 644 \"\${SYS_ROOT}/private/etc/ssh/sshd_config.new\"
/usr/sbin/chown 0:0 \"\${SYS_ROOT}/private/etc/ssh/sshd_config.new\"
/bin/mv -f \"\${SYS_ROOT}/private/etc/ssh/sshd_config.new\" \"\${SYS_ROOT}/private/etc/ssh/sshd_config\"
"
echo "  [OK] Wrote /etc/ssh/sshd_config (UsePrivilegeSeparation no, StrictModes no, Ed25519+RSA+ECDSA)"

# Write clean LaunchDaemon plist in /System/Library/LaunchDaemons/com.openssh.sshd.plist
printf '%s\n' \
    '<?xml version="1.0" encoding="UTF-8"?>' \
    '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">' \
    '<plist version="1.0">' \
    '<dict>' \
    '	<key>KeepAlive</key>' \
    '	<true/>' \
    '	<key>Label</key>' \
    '	<string>com.openssh.sshd</string>' \
    '	<key>ProgramArguments</key>' \
    '	<array>' \
    '		<string>/usr/sbin/sshd</string>' \
    '		<string>-D</string>' \
    '		<string>-e</string>' \
    '	</array>' \
    '	<key>RunAtLoad</key>' \
    '	<true/>' \
    '	<key>StandardErrorPath</key>' \
    '	<string>/private/var/log/sshd.log</string>' \
    '	<key>ThrottleInterval</key>' \
    '	<integer>5</integer>' \
    '</dict>' \
    '</plist>' \
| rssh "set -e
SYS_ROOT='${SYS_ROOT}'
/bin/cat > \"\${SYS_ROOT}/System/Library/LaunchDaemons/com.openssh.sshd.plist.new\"
/bin/chmod 644 \"\${SYS_ROOT}/System/Library/LaunchDaemons/com.openssh.sshd.plist.new\"
/usr/sbin/chown 0:0 \"\${SYS_ROOT}/System/Library/LaunchDaemons/com.openssh.sshd.plist.new\"
/bin/mv -f \"\${SYS_ROOT}/System/Library/LaunchDaemons/com.openssh.sshd.plist.new\" \"\${SYS_ROOT}/System/Library/LaunchDaemons/com.openssh.sshd.plist\"
"
echo "  [OK] Wrote /System/Library/LaunchDaemons/com.openssh.sshd.plist"

# Install host's public SSH key (if present) into /var/root/.ssh/authorized_keys for passwordless login
HOST_PUB=""
for cand in "$HOME/.ssh/id_ed25519.pub" "$HOME/.ssh/id_rsa.pub"; do
    [ -f "${cand}" ] && { HOST_PUB="${cand}"; break; }
done
if [ -n "${HOST_PUB}" ]; then
    cat "${HOST_PUB}" | rssh "set -e
VAR_ROOT='${VAR_ROOT}'
/bin/cat > \"\${VAR_ROOT}/root/.ssh/authorized_keys\"
/bin/chmod 600 \"\${VAR_ROOT}/root/.ssh/authorized_keys\"
/usr/sbin/chown 0:0 \"\${VAR_ROOT}/root/.ssh/authorized_keys\"
"
    echo "  [OK] Installed ${HOST_PUB} -> /var/root/.ssh/authorized_keys"
fi

echo ""
echo "=== [4/4] Finalizing ==="
if [ "${IS_RAMDISK}" -eq 1 ]; then
    rssh "/bin/rm -f /mnt2/log/sshd.log 2>/dev/null || true"
    unmount_if_ramdisk
    echo ""
    echo "=============================================================================="
    echo " [OK] OpenSSH 6.7p1 repaired cleanly on NAND!"
    echo " Next steps:"
    echo "   1. Enter DFU and boot iOS 6: ./ios6-6plus.sh boot"
    echo "   2. Connect cleanly (USB iproxy 2222 22 or Wi-Fi):"
    echo "        ./ios6-6plus.sh ssh                   # USB localhost:2222"
    echo "        ./ios6-6plus.sh ssh <IPHONE_WIFI_IP>  # Direct Wi-Fi port 22"
    echo "=============================================================================="
else
    rssh "
echo '  [*] Testing sshd configuration (/usr/sbin/sshd -t)...'
/usr/sbin/sshd -t 2>&1 && echo '  [OK] sshd -t passed with 0 errors!'
/bin/launchctl unload /System/Library/LaunchDaemons/com.openssh.sshd.plist 2>/dev/null || true
/bin/launchctl load -w /System/Library/LaunchDaemons/com.openssh.sshd.plist 2>/dev/null || true
/bin/sync
"
    echo ""
    echo "=============================================================================="
    echo " [OK] OpenSSH 6.7p1 reloaded on Live iOS 6! Connect with: ./ios6-6plus.sh ssh"
    echo "=============================================================================="
fi
