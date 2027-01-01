#!/usr/bin/env bash
# scripts/03_build_ramdisk_n56.sh
# Pha 1.2.3 — Dung SSH Ramdisk tuong thich Apple A8 (iPhone 6 Plus / n56ap, iOS 10.2.1 14D27)
# Co san SSH (dropbear tren cong 22 qua AppleUSBDeviceMux), bash/sh, dd, asr, newfs_hfs, mount_hfs, fsck_hfs, tar, gzip, xxd, disk0 tools.
# Khong can sudo, khong mount loop device (dung hfsplus + pyimg4 + LIEF audit).
# Xuat ra: out/boot/ramdisk.n56.img4
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_PY="${ROOT_DIR}/.venv/bin/python3"
TOOLS_BIN="${ROOT_DIR}/work/tools_bin"
MANIFEST_JSON="${ROOT_DIR}/work/orig_n56/extract_manifest.json"
IM4M_PATH="${ROOT_DIR}/boot/IM4M.n56"
SSHTAR_CACHE="${ROOT_DIR}/work/sshrd_cache/ssh.tar.gz"
SSHTAR_URL="https://raw.githubusercontent.com/LukeZGD/sshtars/eed9dcb6aa7562c185eb8b3b66c6035c0b026d47/ssh.tar.gz"
SSHTAR_SHA1="61975423c096d5f21fd9f8a48042fffd3828708b"
WORK_RD="${ROOT_DIR}/work/ramdisk_n56"
OUT_IMG4="${ROOT_DIR}/out/boot/ramdisk.n56.img4"

TMP_STAGE=""
cleanup() {
    local rc=$?
    if [ -n "${TMP_STAGE}" ] && [ -d "${TMP_STAGE}" ]; then
        rm -rf "${TMP_STAGE}"
    fi
    if [ $rc -ne 0 ]; then
        echo "[!] 03_build_ramdisk_n56.sh dung voi ma loi $rc" >&2
    fi
}
trap cleanup EXIT

echo "=== [Pha 1.2.3] Dung SSH Ramdisk N56AP (iOS 10.2.1 / 14D27) ==="

# Pre-flight checks
[ -x "${VENV_PY}" ] || { echo "[FAIL] Thieu ${VENV_PY}" >&2; exit 1; }
[ -x "${TOOLS_BIN}/img4" ] || "${ROOT_DIR}/scripts/00_setup_missing_tools.sh"
for tool in img4 hfsplus ldid clang ld64.lld fsck.hfsplus; do
    [ -x "${TOOLS_BIN}/${tool}" ] || { echo "[FAIL] Thieu cong cu ${TOOLS_BIN}/${tool}" >&2; exit 1; }
done
[ -f "${MANIFEST_JSON}" ] || { echo "[FAIL] Thieu ${MANIFEST_JSON}. Hay chay scripts/01_extract_n56.py truoc!" >&2; exit 1; }
[ -f "${IM4M_PATH}" ] || { echo "[FAIL] Thieu ${IM4M_PATH}. Hay chay scripts/02_build_bootchain_n56.py truoc!" >&2; exit 1; }

mkdir -p "${ROOT_DIR}/work/sshrd_cache" "${WORK_RD}" "${ROOT_DIR}/out/boot"

# Kiem tra hoac tai ssh.tar.gz (xac minh SHA1 chinh xac theo ios6-iphone5s/tools/sshrd.sh)
check_sshtar() {
    echo "${SSHTAR_SHA1}  ${SSHTAR_CACHE}" | sha1sum -c --status 2>/dev/null
}
if ! check_sshtar; then
    echo "  [*] Dang tai ssh.tar.gz tu LukeZGD/sshtars..."
    curl -fL --retry 3 -o "${SSHTAR_CACHE}.part" "${SSHTAR_URL}"
    mv "${SSHTAR_CACHE}.part" "${SSHTAR_CACHE}"
    check_sshtar || { echo "[FAIL] SHA1 cua ssh.tar.gz khong khop!" >&2; exit 1; }
fi
echo "  [OK] ssh.tar.gz SHA1 verified (${SSHTAR_SHA1})"

# Doc duong dan IPSW 10.2.1 va RestoreRamDisk cua n56ap tu extract_manifest.json
read -r IPSW_1021 RD_MEMBER < <("${VENV_PY}" - "${MANIFEST_JSON}" <<'PY'
import json, sys
m = json.load(open(sys.argv[1]))
print(m["ipsws"]["n56_1021"]["path"], m["n56_manifest_paths"]["RestoreRamDisk"])
PY
)
[ -f "${IPSW_1021}" ] || { echo "[FAIL] Khong tim thay IPSW: ${IPSW_1021}" >&2; exit 1; }

TMP_STAGE="$(mktemp -d "${WORK_RD}/build.XXXXXX")"
RD_DMG="${WORK_RD}/ramdisk.n56.dmg"

"${VENV_PY}" "${ROOT_DIR}/scripts/_ramdisk_helper_n56.py" \
    --ipsw "${IPSW_1021}" \
    --member "${RD_MEMBER}" \
    --sshtar "${SSHTAR_CACHE}" \
    --work-dir "${TMP_STAGE}" \
    --out-dmg "${RD_DMG}" \
    --hfsplus-bin "${TOOLS_BIN}/hfsplus" \
    --clang-bin "${TOOLS_BIN}/clang" \
    --ld64-bin "${TOOLS_BIN}/ld64.lld" \
    --ldid-bin "${TOOLS_BIN}/ldid"

echo "  [*] Kiem tra fsck.hfsplus -n -f tren ${RD_DMG}..."
"${TOOLS_BIN}/fsck.hfsplus" -n -f "${RD_DMG}" | tail -n 3

echo "  [*] Dong goi IMG4 -> ${OUT_IMG4} (fourcc=rdsk, IM4M=N56AP)..."
"${TOOLS_BIN}/img4" -i "${RD_DMG}" -o "${OUT_IMG4}" -M "${IM4M_PATH}" -A -T rdsk

"${VENV_PY}" - "${OUT_IMG4}" <<'PY'
import hashlib, sys, pyimg4
p = sys.argv[1]
raw = open(p, "rb").read()
img4 = pyimg4.IMG4(raw)
assert img4.im4p.fourcc == "rdsk", f"Sai fourcc: {img4.im4p.fourcc}"
assert img4.im4m.chip_id == 0x7000 and img4.im4m.board_id == 0x04
print(f"  [OK] Verified IMG4: {p} ({len(raw)} B, sha256={hashlib.sha256(raw).hexdigest()})")
PY

echo "[PASS] SSH Ramdisk N56AP da san sang tai: ${OUT_IMG4}"
