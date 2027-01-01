#!/usr/bin/env bash
# ==============================================================================
# scripts/09_boot_ios6_n56.sh
# Pha 4.2 — Boot tethered iOS 6.1.4 len iPhone 6 Plus (iPhone7,1 / N56AP)
# Ho tro 2 cau hinh kernel:
#   - minimal : out/boot/kernelcache.n56.minimal.img4 (38 patches, boot dau an toan)
#   - full    : out/boot/kernelcache.n56.full.img4    (46 patches, du GPU/Wi-Fi/Touch/Camera)
#
# Cach dung:
#   bash scripts/09_boot_ios6_n56.sh [minimal|full] [--lwvm|--gpt]
# ==============================================================================
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TOOLS_BIN="${ROOT_DIR}/work/tools_bin"
BOOT_DIR="${ROOT_DIR}/out/boot"
LAYOUT_FILE="${ROOT_DIR}/work/flash_n56/active_layout"

PROFILE="minimal"
LAYOUT_OVERRIDE=""

for arg in "$@"; do
    case "$arg" in
        minimal|full) PROFILE="$arg" ;;
        --lwvm)       LAYOUT_OVERRIDE="lwvm" ;;
        --gpt)        LAYOUT_OVERRIDE="gpt" ;;
        -h|--help)
            echo "Cach dung: bash $0 [minimal|full] [--lwvm|--gpt]"
            echo "  minimal : nap kernelcache.n56.minimal.img4 (khuyen dung cho lan boot dau)"
            echo "  full    : nap kernelcache.n56.full.img4 (du 6 nhom + Camera ISP/Touch/Wi-Fi)"
            exit 0
            ;;
        *)
            echo "[FAIL] Tham so khong hop le: $arg (chi nhan minimal|full va --lwvm|--gpt)" >&2
            exit 2
            ;;
    esac
done

LAYOUT="${LAYOUT_OVERRIDE:-$(cat "${LAYOUT_FILE}" 2>/dev/null || echo lwvm)}"
if [ "${LAYOUT}" = "gpt" ]; then
    IBEC_IMG4="${BOOT_DIR}/iBEC.n56.ios6_gpt.img4"
else
    IBEC_IMG4="${BOOT_DIR}/iBEC.n56.ios6.img4"
fi

IBSS_IMG4="${BOOT_DIR}/iBSS.n56.img4"
DTRE_IMG4="${BOOT_DIR}/DeviceTree.n56ap.img4"
KERNEL_IMG4="${BOOT_DIR}/kernelcache.n56.${PROFILE}.img4"

cleanup() {
    local rc=$?
    if [ "$rc" -ne 0 ]; then
        echo "" >&2
        echo "[!] 09_boot_ios6_n56.sh dung voi ma loi $rc." >&2
        echo "    Neu iBEC khong len Recovery hoac gaster loi USB, hay rut cap, dua may ve DFU va thu lai." >&2
    fi
}
trap cleanup EXIT

echo "=============================================================================="
echo " [Pha 4.2] TETHERED BOOT iOS 6.1.4 — iPHONE 6 PLUS (N56AP)"
echo "   - Profile Kernel : ${PROFILE^^} ($(basename "${KERNEL_IMG4}"))"
echo "   - Layout Boot    : ${LAYOUT^^} ($(basename "${IBEC_IMG4}"))"
echo "=============================================================================="

# 1. Kiem tra cong cu & file IMG4
for tool in gaster irecovery iproxy; do
    [ -x "${TOOLS_BIN}/${tool}" ] || { echo "[FAIL] Thieu ${TOOLS_BIN}/${tool}" >&2; exit 1; }
done
for f in "${IBSS_IMG4}" "${IBEC_IMG4}" "${DTRE_IMG4}" "${KERNEL_IMG4}"; do
    [ -s "${f}" ] || { echo "[FAIL] Thieu file boot: ${f}" >&2; exit 1; }
done

# 2. Kiem tra xung dot apple_mfi_fastcharge va usbmuxd tren Linux Mint
if lsmod | grep -q '^apple_mfi_fastcharge'; then
    echo "[FAIL] Module kernel 'apple_mfi_fastcharge' dang chiem cong USB iPhone." >&2
    echo "       Hay chay: sudo modprobe -r apple_mfi_fastcharge" >&2
    exit 1
fi
if pgrep -x usbmuxd >/dev/null 2>&1; then
    if ! pgrep -af 'usbmuxd.*(--no-preflight| -p)' >/dev/null 2>&1; then
        echo "[WARN] usbmuxd dang chay KHONG CO --no-preflight (nen khoi dong lai o Terminal 2 sau khi bootx)."
    else
        echo "  [OK] usbmuxd dang chay voi --no-preflight."
    fi
fi

# 3. Nhac dua may ve DFU & khoa cung N56AP (CPID 0x7000, BDID 0x04 / n56ap)
echo "  [*] Dang kiem tra iPhone 6 Plus o che do DFU (neu chua, giu Nguon+Home 10s -> tha Nguon giu Home ~10s)..."
DEV_INFO="$("${TOOLS_BIN}/irecovery" -q 2>&1 || true)"
echo "${DEV_INFO}" | grep -E '^(MODE|PRODUCT|MODEL|CPID|BDID|PWND):' || true

if ! grep -q '^MODE: DFU' <<<"${DEV_INFO}"; then
    echo "[FAIL] Khong thay thiet bi o MODE: DFU!" >&2
    exit 1
fi
if ! grep -qi '^CPID: 0x7000' <<<"${DEV_INFO}"; then
    echo "[FAIL] Sai SoC! Yeu cau CPID: 0x7000 (Apple A8), huy ngay!" >&2
    exit 1
fi
if ! grep -qiE '^(MODEL: n56ap|BDID: 0x04)' <<<"${DEV_INFO}"; then
    echo "[FAIL] Sai Board! Khong phai iPhone 6 Plus (n56ap / BDID 0x04), huy ngay!" >&2
    exit 1
fi
echo "  [OK] Xac nhan dung iPhone 6 Plus (N56AP / CPID 0x7000) dang o DFU."

# 4. Pwn DFU bang gaster (bo qua neu da PWND)
if grep -qi '^PWND:' <<<"${DEV_INFO}"; then
    echo "  [OK] Thiet bi da o trang thai PWNED DFU."
else
    echo "=== [0/4] Chay gaster pwn & gaster reset ==="
    "${TOOLS_BIN}/gaster" pwn
    "${TOOLS_BIN}/gaster" reset
    sleep 1
fi

# 5. Nap chuoi boot iOS 6.1.4 (4K hardware page size)
echo "=== [1/4] Gui iBSS.n56.img4 ==="
"${TOOLS_BIN}/irecovery" -f "${IBSS_IMG4}"
sleep 2

echo "=== [2/4] Gui $(basename "${IBEC_IMG4}") ==="
"${TOOLS_BIN}/irecovery" -f "${IBEC_IMG4}"

echo "  [*] Cho iBEC chuyen sang MODE: Recovery..."
REC_OK=0
for _ in $(seq 1 45); do
    if "${TOOLS_BIN}/irecovery" -q 2>/dev/null | grep -q '^MODE: Recovery'; then
        REC_OK=1
        break
    fi
    sleep 1
done
if [ "${REC_OK}" -ne 1 ]; then
    echo "[FAIL] iBEC khong len Recovery sau 45 giay!" >&2
    exit 1
fi
sleep 1
echo "  [OK] iBEC Recovery san sang."

echo "=== [3/4] Gui DeviceTree.n56ap.img4 ==="
"${TOOLS_BIN}/irecovery" -f "${DTRE_IMG4}"
"${TOOLS_BIN}/irecovery" -c "devicetree"

echo "=== [4/4] Gui $(basename "${KERNEL_IMG4}") & goi bootx ==="
"${TOOLS_BIN}/irecovery" -f "${KERNEL_IMG4}"
"${TOOLS_BIN}/irecovery" -c "bootx" || true

cat <<'EOF'

==============================================================================
 [DONE] Da gui bootx! Quan sat verbose boot tren man hinh iPhone 6 Plus.

 Mo Terminal thu 2 de anh xa SSH Debug (hoat dong ngay ca khi man hinh den):
   sudo systemctl stop usbmuxd 2>/dev/null || true
   sudo pkill -9 -x usbmuxd 2>/dev/null || true
   sudo rm -f /var/run/usbmuxd /var/run/usbmuxd.pid
   sudo /usr/sbin/usbmuxd -f -v --no-preflight

 Mo Terminal thu 3 de chuyen cong SSH & thu log:
   iproxy 2222 22
   # Sau khi iproxy bao "waiting for connection", chay o tab khac:
   bash scripts/10_collect_debug_logs.sh
==============================================================================
EOF
