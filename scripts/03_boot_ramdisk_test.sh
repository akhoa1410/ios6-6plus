#!/usr/bin/env bash
# scripts/03_boot_ramdisk_n56_test.sh -> scripts/03_boot_ramdisk_test.sh
# Pha 1.2.3 — Boot thu SSH Ramdisk tren RAM cho iPhone 6 Plus (iPhone7,1 / N56AP).
# TUYET DOI KHONG ghi bat ky byte nao xuong NAND (ramdisk khong mount disk0).
# Chuoi nap: gaster pwn -> iBSS.n56 -> iBEC.n56.ramdisk -> DeviceTree.n56ap -> ramdisk.n56 -> Kernel 10.2.1 -> bootx.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TOOLS_BIN="${ROOT_DIR}/work/tools_bin"
BOOT_DIR="${ROOT_DIR}/out/boot"

KERNEL_IMG4="${BOOT_DIR}/kernelcache.n56.ramdisk.img4"
if [ "${1:-}" = "--pure-stock-kernel" ]; then
    KERNEL_IMG4="${BOOT_DIR}/kernelcache.n56.stock.img4"
elif [ -n "${1:-}" ]; then
    echo "Cach dung: $0 [--pure-stock-kernel]" >&2
    echo "  Mac dinh: nap kernelcache.n56.ramdisk.img4 (Kernel 10.2.1 goc + 2-word AMFI ramdisk bpatch de dropbear SSH chay duoc)." >&2
    echo "  --pure-stock-kernel: nap kernelcache.n56.stock.img4 (100% chua va AMFI; dropbear khong ky se bi AMFI chan)." >&2
    exit 2
fi

cleanup() {
    local rc=$?
    if [ $rc -ne 0 ]; then
        echo "" >&2
        echo "[!] 03_boot_ramdisk_test.sh dung voi ma loi $rc." >&2
        echo "    Neu iBEC khong len Recovery hoac gaster bao loi USB, hay rut cap, dua may ve DFU va thu lai." >&2
    fi
}
trap cleanup EXIT

echo "=== [Pha 1.2.3] Pre-flight Check — SSH Ramdisk Boot Test (iPhone 6 Plus / N56AP) ==="

# 1. Kiem tra du cong cu & file IMG4
for tool in gaster irecovery iproxy; do
    [ -x "${TOOLS_BIN}/${tool}" ] || { echo "[FAIL] Thieu cong cu ${TOOLS_BIN}/${tool}. Chay ./scripts/00_setup_missing_tools.sh" >&2; exit 1; }
done

IBSS_IMG4="${BOOT_DIR}/iBSS.n56.img4"
IBEC_IMG4="${BOOT_DIR}/iBEC.n56.ramdisk.img4"
DTRE_IMG4="${BOOT_DIR}/DeviceTree.n56ap.img4"
RDSK_IMG4="${BOOT_DIR}/ramdisk.n56.img4"

for f in "${IBSS_IMG4}" "${IBEC_IMG4}" "${DTRE_IMG4}" "${RDSK_IMG4}" "${KERNEL_IMG4}"; do
    if [ ! -s "${f}" ]; then
        echo "[FAIL] Thieu file boot: ${f}" >&2
        echo "       Hay chay ./scripts/03_build_ramdisk_n56.sh truoc!" >&2
        exit 1
    fi
done

# 2. Kiem tra xung dot kernel module apple_mfi_fastcharge va daemon usbmuxd tren Linux Mint
if lsmod | grep -q '^apple_mfi_fastcharge'; then
    echo "[FAIL] Phat hien module kernel 'apple_mfi_fastcharge' dang chiem USB iPhone." >&2
    echo "       Hay chay: sudo modprobe -r apple_mfi_fastcharge" >&2
    exit 1
fi

if pgrep -x usbmuxd >/dev/null 2>&1; then
    if ! pgrep -af 'usbmuxd.*--no-preflight' >/dev/null 2>&1; then
        echo "[WARN] Daemon 'usbmuxd' mac dinh cua he thong dang chay MA KHONG CO '--no-preflight'!"
        echo "       Luu y: SSH Ramdisk khong co lockdownd, nen sau khi boot xong usbmuxd mac dinh se AN thiet bi."
        echo "       Truoc hoac ngay sau khi boot xong, mo Terminal thu 2 chay:"
        echo "         sudo systemctl stop usbmuxd 2>/dev/null || true; sudo pkill -x usbmuxd || true"
        echo "         sudo /usr/sbin/usbmuxd -f -v --no-preflight"
        echo ""
    else
        echo "  [OK] usbmuxd dang chay voi --no-preflight"
    fi
fi

# 3. Kiem tra thiet bi DFU & KHOA CUNG N56AP (CPID 0x7000, BDID 0x04 / n56ap)
echo "  [*] Dang truy van thiet bi qua irecovery -q..."
DEV_INFO="$("${TOOLS_BIN}/irecovery" -q 2>&1 || true)"
echo "${DEV_INFO}" | grep -E '^(MODE|PRODUCT|MODEL|CPID|BDID|PWND):' || true

if ! grep -q '^MODE: DFU' <<<"${DEV_INFO}"; then
    echo "[FAIL] Thiet bi KHONG o che do DFU (man hinh phai den hoan toan: giu Nguon+Home 10s, tha Nguon giu Home ~10s)." >&2
    exit 1
fi

if ! grep -qi '^CPID: 0x7000' <<<"${DEV_INFO}"; then
    echo "[FAIL] Sai SoC! Yeu cau CPID: 0x7000 (Apple A8), huy ngay lap tuc!" >&2
    exit 1
fi

if ! grep -qiE '^(MODEL: n56ap|BDID: 0x04)' <<<"${DEV_INFO}"; then
    echo "[FAIL] Sai Board! Khong phai iPhone 6 Plus (n56ap / BDID 0x04), huy ngay lap tuc!" >&2
    exit 1
fi
echo "  [OK] Xac nhan dung iPhone 6 Plus (N56AP / CPID 0x7000) dang o DFU."

# 4. Pwn DFU bang gaster (neu chua PWND)
if grep -qi '^PWND:' <<<"${DEV_INFO}"; then
    echo "  [OK] Thiet bi da o trang thai PWNED DFU."
else
    echo "=== [0/5] Chay gaster pwn & gaster reset ==="
    "${TOOLS_BIN}/gaster" pwn
    "${TOOLS_BIN}/gaster" reset
    sleep 1
fi

# 5. Nap chuoi boot tren RAM (KHONG ghi bat ky gi xuong NAND)
echo "=== [1/5] Gui iBSS.n56.img4 ==="
"${TOOLS_BIN}/irecovery" -f "${IBSS_IMG4}"
sleep 2

echo "=== [2/5] Gui iBEC.n56.ramdisk.img4 (-v rd=md0 nand-enable-reformat=1) ==="
"${TOOLS_BIN}/irecovery" -f "${IBEC_IMG4}"

echo "  [*] Cho iBEC khoi dong lai USB sang MODE: Recovery..."
REC_OK=0
for _ in $(seq 1 40); do
    if "${TOOLS_BIN}/irecovery" -q 2>/dev/null | grep -q '^MODE: Recovery'; then
        REC_OK=1
        break
    fi
    sleep 1
done
if [ "${REC_OK}" -ne 1 ]; then
    echo "[FAIL] iBEC khong enumerate sang Recovery sau 40 giay!" >&2
    exit 1
fi
sleep 1
echo "  [OK] iBEC Recovery da len!"

echo "=== [3/5] Gui DeviceTree.n56ap.img4 ==="
"${TOOLS_BIN}/irecovery" -f "${DTRE_IMG4}"
"${TOOLS_BIN}/irecovery" -c "devicetree"

echo "=== [4/5] Gui ramdisk.n56.img4 (~96 MB) ==="
"${TOOLS_BIN}/irecovery" -f "${RDSK_IMG4}"
"${TOOLS_BIN}/irecovery" -c "ramdisk"

echo "=== [5/5] Gui $(basename "${KERNEL_IMG4}") & goi bootx ==="
"${TOOLS_BIN}/irecovery" -f "${KERNEL_IMG4}"
"${TOOLS_BIN}/irecovery" -c "bootx" || true

cat <<'EOF'

===========================================================================
 [DONE] Da gui lenh bootx! Quan sat log verbose tren man hinh iPhone 6 Plus.
 Khi thay dong "[SSHRD] Listening on TCP port 22" (hoac sau ~15-25 giay):

 1. Mo Terminal thu 2 (khoi dong lai sach usbmuxd voi --no-preflight SAU khi Ramdisk da len):
      sudo systemctl stop usbmuxd 2>/dev/null || true
      sudo pkill -9 -x usbmuxd 2>/dev/null || true
      sudo rm -f /var/run/usbmuxd /var/run/usbmuxd.pid
      sudo /usr/sbin/usbmuxd -f -v --no-preflight

 2. Mo Terminal thu 3 (anh xa cong USB 22 -> localhost:2222):
      iproxy 2222 22

 3. Ket noi SSH vao Ramdisk (password: alpine):
      ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
          -o HostKeyAlgorithms=+ssh-rsa -p 2222 root@localhost

 4. Lenh kiem tra tren Ramdisk (chi doc, KHONG ghi NAND):
      uname -a
      sysctl hw.machine hw.model hw.pagesize hw.memsize
      ls -la /dev/disk0*
===========================================================================
EOF
