#!/usr/bin/env bash
# ==============================================================================
# scripts/10_collect_debug_logs.sh
# Pha 4.3 — Thu thap toan bo log debug tu iPhone 6 Plus (iOS 6.1.4) qua SSH
# localhost:2222 vao logs/boot_<YYYYMMDD_HHMMSS>/.
#
# Keo:
#   - 01_system_info.txt    : uname, sysctl (hw.model/pagesize/bootargs), df, mount, ifconfig
#   - 02_dmesg.txt          : kernel dmesg
#   - 03_syslog_daemons.txt : /var/log/syslog, sshd.log, skeuse_*.log, doublesix_oscar.log
#   - 04_processes.txt      : ps aux & launchctl list
#   - 05_hw_subsystems.txt  : IOMobileFramebuffer, Multitouch, Wi-Fi/AppleBCMWLAN, Oscar, AGX, ISP
#   - crash_logs/           : 10 crash log moi nhat trong /private/var/mobile/Library/Logs/CrashReporter/
#
# Cach dung:
#   bash scripts/10_collect_debug_logs.sh [--port 2222]
# ==============================================================================
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SSH_PORT=2222

while [ $# -gt 0 ]; do
    case "$1" in
        --port) SSH_PORT="$2"; shift 2 ;;
        -h|--help)
            echo "Cach dung: bash $0 [--port 2222]"
            exit 0
            ;;
        *)
            echo "[FAIL] Tham so khong hop le: $1" >&2
            exit 2
            ;;
    esac
done

TS="$(date +%Y%m%d_%H%M%S)"
OUT_DIR="${ROOT_DIR}/logs/boot_${TS}"
mkdir -p "${OUT_DIR}/crash_logs"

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

echo "=== [Pha 4.3] Dang thu thap log debug tu root@localhost:${SSH_PORT} -> ${OUT_DIR} ==="

# 1. Kiem tra ket noi SSH
if ! rssh 'echo SSH_OK' >/dev/null 2>&1; then
    echo "[FAIL] Khong the ket noi SSH toi root@localhost:${SSH_PORT}." >&2
    echo "       Hay dam bao usbmuxd --no-preflight va 'iproxy ${SSH_PORT} 22' dang chay!" >&2
    exit 1
fi

echo "  [1/6] Thong tin he thong (uname, sysctl, mount, df, ifconfig)..."
rssh '/bin/sh -c "
echo === UNAME ===; uname -a 2>&1 || true
echo === SYSCTL ===; /usr/sbin/sysctl hw.machine hw.model hw.pagesize hw.memsize kern.bootargs 2>&1 || true
echo === UPTIME ===; uptime 2>&1 || true
echo === MOUNT ===; /sbin/mount 2>&1 || true
echo === DF ===; df -h 2>&1 || true
echo === IFCONFIG ===; /sbin/ifconfig -a 2>&1 || true
"' > "${OUT_DIR}/01_system_info.txt" 2>&1 || true

echo "  [2/6] Kernel dmesg..."
rssh '/sbin/dmesg 2>&1 || dmesg 2>&1 || true' > "${OUT_DIR}/02_dmesg.txt" 2>&1 || true

echo "  [3/6] Syslog & daemon logs (sshd, wifiloader, mtlcd, vtd, tlsd, oscar, fullscreen)..."
rssh '/bin/sh -c "
for f in \
    /var/log/syslog \
    /private/var/log/syslog \
    /private/var/log/sshd.log \
    /var/log/skeuse_wifiloader.log \
    /private/var/mobile/Library/Logs/skeuse_mtlcd.log \
    /private/var/mobile/Library/Logs/skeuse_vtd.log \
    /private/var/mobile/Library/Logs/skeuse_tlsd.log \
    /private/var/mobile/Library/Logs/doublesix_oscar.log \
    /private/var/mobile/Library/Logs/skeuse_sbstack.log \
    /private/var/mobile/Library/Logs/skeuse_bbstack.log \
    /private/var/mobile/Library/Logs/a5s_install.log \
    /private/var/tmp/skeuse_fullscreen.log
do
    if [ -f \"\$f\" ]; then
        echo \"========== \$f ==========\"
        tail -n 300 \"\$f\" 2>&1 || true
    fi
done
"' > "${OUT_DIR}/03_syslog_daemons.txt" 2>&1 || true

echo "  [4/6] Danh sach tien trinh (ps aux & launchctl list)..."
rssh '/bin/sh -c "
echo === PS AUX ===; ps aux 2>&1 || ps -ef 2>&1 || true
echo === LAUNCHCTL LIST ===; /bin/launchctl list 2>&1 || true
"' > "${OUT_DIR}/04_processes.txt" 2>&1 || true

echo "  [5/6] Trang thai IOMobileFramebuffer / Multitouch / Wi-Fi / AGX / Oscar / ISP..."
rssh '/bin/sh -c "
if command -v ioreg >/dev/null 2>&1; then
    for cls in IOMobileFramebuffer AppleMultitouchSPI AppleBCMWLANCore AGXAccelerator AppleOscarFirmware AppleH6CamIn; do
        echo \"========== ioreg -r -c \$cls ==========\"
        ioreg -r -c \"\$cls\" 2>&1 | head -n 120 || true
    done
else
    echo \"(ioreg khong co tren iOS 6; loc tu dmesg)\"
    ( /sbin/dmesg 2>/dev/null || dmesg 2>/dev/null || true ) | grep -iE \"IOMobileFramebuffer|Multitouch|BCMWLAN|wifid|AGX|Oscar|H6Cam|ISP|AppleKeyStore|AMFI|panic\" || true
fi
"' > "${OUT_DIR}/05_hw_subsystems.txt" 2>&1 || true

echo "  [6/6] Keo 10 crash log moi nhat tu CrashReporter..."
rssh '/bin/sh -c "
FILES=\$(ls -1t \
    /private/var/mobile/Library/Logs/CrashReporter/*.ips \
    /private/var/mobile/Library/Logs/CrashReporter/*.plist \
    /private/var/mobile/Library/Logs/CrashReporter/*.crash \
    /private/var/mobile/Library/Logs/CrashReporter/*.log \
    /Library/Logs/CrashReporter/*.ips \
    /Library/Logs/CrashReporter/*.plist \
    /Library/Logs/CrashReporter/*.crash \
    2>/dev/null | head -n 10)
if [ -n \"\$FILES\" ]; then
    tar -cf - \$FILES 2>/dev/null
fi
"' | ( cd "${OUT_DIR}/crash_logs" && tar -xf - 2>/dev/null || true )

echo ""
echo "=============================================================================="
echo " [TOM TAT NHANH TRANG THAI TIEN TRINH SONG CON]"
for proc in launchd backboardd SpringBoard mediaserverd wifid skeuse_mtlcd skeuse_vtd skeuse_tlsd doublesix_oscar sshd; do
    if grep -q "[[:space:]].*${proc}" "${OUT_DIR}/04_processes.txt" 2>/dev/null; then
        printf "  [UP  ] %s\n" "${proc}"
    else
        printf "  [DOWN] %s\n" "${proc}"
    fi
done
echo ""
echo " Crash logs da keo: $(find "${OUT_DIR}/crash_logs" -type f | wc -l) file"
echo " Thu muc log day du: ${OUT_DIR}"
echo "=============================================================================="
