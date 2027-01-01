#!/usr/bin/env bash
# scripts/00_setup_missing_tools.sh
# Kiem ke va gom symlink/wrapper toan bo bo cong cu Linux native cho du an iOS 6.1.4 -> iPhone 6 Plus (iPhone7,1 / N56AP).
# Tuan thu AGENTS.md: KHONG chay sudo tu dong, KHONG dung cong cu doc quyen macOS.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TOOLS_BIN="${ROOT_DIR}/work/tools_bin"
VENV_PY="${ROOT_DIR}/.venv/bin/python3"
SURREAL_BIN="${HOME}/Desktop/surrealra1n/bin"

cleanup() {
    local rc=$?
    if [ $rc -ne 0 ]; then
        echo "[!] 00_setup_missing_tools.sh ket thuc voi ma loi $rc" >&2
    fi
}
trap cleanup EXIT

mkdir -p "${TOOLS_BIN}"

echo "=== [1/4] Kiem tra Python .venv (${VENV_PY}) ==="
if [ ! -x "${VENV_PY}" ]; then
    echo "[FAIL] Thieu Python venv tai ${VENV_PY}" >&2
    echo "Huong dan tao: python3 -m venv ${ROOT_DIR}/.venv && ${ROOT_DIR}/.venv/bin/pip install pyimg4 capstone lief keystone-engine pycryptodome pylzss" >&2
    exit 1
fi
"${VENV_PY}" - <<'PY'
import pyimg4, capstone, lief, keystone, Crypto, lzss
print("  [OK] Python modules: pyimg4, capstone, lief, keystone, pycryptodome, pylzss")
PY

echo "=== [2/4] Kiem tra va lien ket cong cu he thong & cross-toolchain ==="
MISSING=0

find_or_note() {
    local name="$1"
    local hint="$2"
    shift 2
    local cand=""
    for p in "$@"; do
        if [ -n "$p" ] && [ -x "$p" ]; then
            cand="$p"
            break
        fi
    done
    if [ -z "$cand" ] && command -v "$name" >/dev/null 2>&1; then
        cand="$(command -v "$name")"
    fi
    if [ -n "$cand" ]; then
        ln -sf "$cand" "${TOOLS_BIN}/${name}"
        printf "  [OK] %-18s -> %s\n" "$name" "$cand"
    else
        printf "  [MISSING] %-13s (Cach cai/build: %s)\n" "$name" "$hint"
        MISSING=$((MISSING + 1))
    fi
}

find_or_note "mkfs.hfsplus"   "sudo apt install hfsprogs" "/usr/sbin/mkfs.hfsplus" "/sbin/mkfs.hfsplus"
find_or_note "fsck.hfsplus"   "sudo apt install hfsprogs" "/usr/sbin/fsck.hfsplus" "/sbin/fsck.hfsplus"
find_or_note "dmg2img"        "sudo apt install dmg2img"
find_or_note "plistutil"      "sudo apt install libplist-utils"
find_or_note "7z"             "sudo apt install p7zip-full"
find_or_note "clang"          "sudo apt install clang"
find_or_note "ld64.lld"       "sudo apt install lld-18 (hoac lld)" "/usr/lib/llvm-18/bin/ld64.lld" "/usr/lib/llvm-17/bin/ld64.lld" "/usr/lib/llvm-16/bin/ld64.lld"
find_or_note "usbmuxd"        "sudo apt install usbmuxd" "/usr/sbin/usbmuxd"
find_or_note "iproxy"         "sudo apt install libusbmuxd-tools" "/usr/bin/iproxy" "${SURREAL_BIN}/iproxy"

echo "=== [3/4] Kiem tra cong cu DFU / IMG4 / iBoot / Mach-O (uu tien surrealra1n & PATH) ==="
find_or_note "gaster"          "git clone https://github.com/0x7ff/gaster && make" "${SURREAL_BIN}/gaster"
find_or_note "irecovery"       "sudo apt install libirecovery-1.0-dev irecovery" "${SURREAL_BIN}/irecovery"
find_or_note "img4"            "git clone https://github.com/xerub/img4lib && make -C lzfse && make" "${SURREAL_BIN}/img4"
find_or_note "img4tool"        "lay tu surrealra1n/bin hoac tihmstar/img4tool" "${SURREAL_BIN}/img4tool"
# Luu y: surrealra1n/bin/iBoot64Patcher la ban cu (loi patch_rsa_check tren iOS 10 iBoot-3406),
# trong khi surrealra1n/bin/iBoot64Patcher2 la ban Cryptiiiic/LukeZGD ho tro day du iOS 10 iBoot-3406!
find_or_note "iBoot64Patcher"  "git clone https://github.com/LukeZGD/iBoot64Patcher && make" "${SURREAL_BIN}/iBoot64Patcher2" "${SURREAL_BIN}/iBoot64Patcher"
find_or_note "kairos"          "lay tu surrealra1n/bin/kairos" "${SURREAL_BIN}/kairos"
find_or_note "ldid"            "git clone https://github.com/ProcursusTeam/ldid && make" "${SURREAL_BIN}/ldid"
find_or_note "hfsplus"         "lay tu surrealra1n/bin/hfsplus (libxpwn)" "${SURREAL_BIN}/hfsplus"
find_or_note "KPlooshFinder"   "git clone https://github.com/plooshi/KPlooshFinder && make" "${SURREAL_BIN}/KPlooshFinder"
find_or_note "kerneldiff"      "lay tu surrealra1n/bin/kerneldiff" "${SURREAL_BIN}/kerneldiff"

echo "=== [4/4] Tao CLI wrapper vfdecrypt (Python native tu repos/Skeuse/tools/vfdecrypt.py) ==="
cat > "${TOOLS_BIN}/vfdecrypt" <<EOF
#!/usr/bin/env bash
set -euo pipefail
exec "${VENV_PY}" "${ROOT_DIR}/repos/Skeuse/tools/vfdecrypt.py" "\$@"
EOF
chmod +x "${TOOLS_BIN}/vfdecrypt"
printf "  [OK] %-18s -> %s (wrapper)\n" "vfdecrypt" "${TOOLS_BIN}/vfdecrypt"

echo ""
echo "Ghi chu theo AGENTS.md §1 & §2:"
echo "  - radare2: KHONG bat buoc (dung capstone + lief trong .venv)."
echo "  - seprmvr64: KHONG bat buoc (luong no-SEP AppleKeyStore stub xu ly 100% bang Python theo ios6-iphone5s/make_nosep.py & n0ir)."

if [ "${MISSING}" -gt 0 ]; then
    echo "[FAIL] Thieu ${MISSING} cong cu bat buoc. Vui long cai dat theo huong dan tren." >&2
    exit 1
fi

echo "[PASS] Toan bo cong cu bat buoc da san sang va duoc anh xa tai ${TOOLS_BIN}"
