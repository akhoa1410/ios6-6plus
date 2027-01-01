#!/usr/bin/env bash
# scripts/00_setup_missing_tools.sh
# Discover and symlink all native Linux x86_64 tools required for the
# iOS 6.1.4 -> iPhone 6 Plus (iPhone7,1 / N56AP) build/flash/boot pipeline.
# Never invokes sudo automatically; zero macOS-exclusive tools.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TOOLS_BIN="${ROOT_DIR}/work/tools_bin"
VENV_PY="${ROOT_DIR}/.venv/bin/python3"

# Candidate directories for prebuilt Linux x86_64 DFU / IMG4 / iBoot tools
LIK_LOCAL="${ROOT_DIR}/work/Legacy-iOS-Kit/bin/linux/x86_64"
LIK_HOME="${HOME}/Legacy-iOS-Kit/bin/linux/x86_64"
SURREAL_BIN="${HOME}/Desktop/surrealra1n/bin"

cleanup() {
    local rc=$?
    if [ $rc -ne 0 ]; then
        echo "[!] 00_setup_missing_tools.sh exited with error code $rc" >&2
    fi
}
trap cleanup EXIT

mkdir -p "${TOOLS_BIN}"

echo "=== [1/4] Checking Python .venv (${VENV_PY}) ==="
if [ ! -x "${VENV_PY}" ]; then
    echo "[FAIL] Missing Python virtual environment at ${VENV_PY}" >&2
    echo "Run: ./ios6-6plus.sh setup" >&2
    exit 1
fi
"${VENV_PY}" - <<'PY'
import pyimg4, capstone, lief, keystone, Crypto, lzss
print("  [OK] Core Python modules: pyimg4, capstone, lief, keystone, pycryptodome, pylzss")
for opt in ("PIL", "zstandard"):
    try:
        __import__(opt)
        print(f"  [OK] Optional/UI Python module: {opt}")
    except ImportError:
        print(f"  [WARN] Missing Python module '{opt}' (install via: ./.venv/bin/pip install -r requirements.txt)")
PY

echo "=== [2/4] Checking and linking system & cross-compilation tools ==="
MISSING=0

find_or_note() {
    local required="$1"
    local name="$2"
    local hint="$3"
    shift 3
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
    elif [ "$required" = "opt" ]; then
        printf "  [OPT] %-17s (optional; %s)\n" "$name" "$hint"
    else
        printf "  [MISSING] %-13s (Install: %s)\n" "$name" "$hint"
        MISSING=$((MISSING + 1))
    fi
}

find_or_note req "mkfs.hfsplus"   "sudo apt install hfsprogs" "/usr/sbin/mkfs.hfsplus" "/sbin/mkfs.hfsplus"
find_or_note req "fsck.hfsplus"   "sudo apt install hfsprogs" "/usr/sbin/fsck.hfsplus" "/sbin/fsck.hfsplus"
find_or_note req "dmg2img"        "sudo apt install dmg2img"
find_or_note req "plistutil"      "sudo apt install libplist-utils"
find_or_note req "7z"             "sudo apt install p7zip-full"
find_or_note req "clang"          "sudo apt install clang"
find_or_note req "ld64.lld"       "sudo apt install lld" "/usr/lib/llvm-18/bin/ld64.lld" "/usr/lib/llvm-17/bin/ld64.lld" "/usr/lib/llvm-16/bin/ld64.lld"
find_or_note req "usbmuxd"        "sudo apt install usbmuxd" "/usr/sbin/usbmuxd"
find_or_note req "iproxy"         "sudo apt install libusbmuxd-tools" "/usr/bin/iproxy" "${LIK_LOCAL}/iproxy" "${LIK_HOME}/iproxy" "${SURREAL_BIN}/iproxy"

echo "=== [3/4] Checking DFU / IMG4 / iBoot / Mach-O binaries ==="
find_or_note req "gaster"          "clone Legacy-iOS-Kit or build https://github.com/0x7ff/gaster"          "${LIK_LOCAL}/gaster"          "${LIK_HOME}/gaster"          "${SURREAL_BIN}/gaster"
find_or_note req "irecovery"       "clone Legacy-iOS-Kit or sudo apt install irecovery"                     "${LIK_LOCAL}/irecovery"       "${LIK_HOME}/irecovery"       "${SURREAL_BIN}/irecovery"
find_or_note req "img4"            "clone Legacy-iOS-Kit or build https://github.com/xerub/img4lib"         "${LIK_LOCAL}/img4"            "${LIK_HOME}/img4"            "${SURREAL_BIN}/img4"
find_or_note req "img4tool"        "clone Legacy-iOS-Kit or build https://github.com/tihmstar/img4tool"     "${LIK_LOCAL}/img4tool"        "${LIK_HOME}/img4tool"        "${SURREAL_BIN}/img4tool"
# NOTE: Must be Cryptiiiic/LukeZGD iBoot64Patcher v2 (supports iOS 10 iBoot-3406 RSA/boot-args patching).
find_or_note req "iBoot64Patcher"  "clone Legacy-iOS-Kit or build https://github.com/LukeZGD/iBoot64Patcher" "${LIK_LOCAL}/iBoot64Patcher"  "${LIK_HOME}/iBoot64Patcher"  "${SURREAL_BIN}/iBoot64Patcher2" "${SURREAL_BIN}/iBoot64Patcher"
find_or_note req "ldid"            "clone Legacy-iOS-Kit or build https://github.com/ProcursusTeam/ldid"    "${LIK_LOCAL}/ldid"            "${LIK_HOME}/ldid"            "${SURREAL_BIN}/ldid"
find_or_note req "hfsplus"         "clone Legacy-iOS-Kit (libxpwn hfsplus)"                                 "${LIK_LOCAL}/hfsplus"         "${LIK_HOME}/hfsplus"         "${SURREAL_BIN}/hfsplus"
find_or_note req "KPlooshFinder"   "clone Legacy-iOS-Kit or build https://github.com/plooshi/KPlooshFinder" "${LIK_LOCAL}/KPlooshFinder"   "${LIK_HOME}/KPlooshFinder"   "${SURREAL_BIN}/KPlooshFinder"
find_or_note req "kerneldiff"      "clone Legacy-iOS-Kit (kerneldiff)"                                      "${LIK_LOCAL}/kerneldiff"      "${LIK_HOME}/kerneldiff"      "${SURREAL_BIN}/kerneldiff"
find_or_note opt "tsschecker"      "clone Legacy-iOS-Kit (used by ./ios6-6plus.sh fetch-im4m)"              "${LIK_LOCAL}/tsschecker"      "${LIK_HOME}/tsschecker"      "${SURREAL_BIN}/tsschecker"
find_or_note opt "kairos"          "unused by N56AP pipeline"                                               "${SURREAL_BIN}/kairos"

echo "=== [4/4] Creating native Python vfdecrypt wrapper ==="
cat > "${TOOLS_BIN}/vfdecrypt" <<EOF
#!/usr/bin/env bash
set -euo pipefail
exec "${VENV_PY}" "${ROOT_DIR}/repos/Skeuse/tools/vfdecrypt.py" "\$@"
EOF
chmod +x "${TOOLS_BIN}/vfdecrypt"
printf "  [OK] %-18s -> %s (wrapper)\n" "vfdecrypt" "${TOOLS_BIN}/vfdecrypt"

echo ""
echo "Notes:"
echo "  - radare2 is NOT required (disassembly/auditing uses capstone + lief in .venv)."
echo "  - seprmvr64 is NOT required (no-SEP AppleKeyStore stub is handled purely in Python)."

if [ "${MISSING}" -gt 0 ]; then
    echo "" >&2
    echo "[FAIL] Missing ${MISSING} required tool(s)." >&2
    echo "Quickest fix on Linux x86_64 — fetch prebuilt binaries via Legacy-iOS-Kit:" >&2
    echo "  git clone --depth 1 https://github.com/LukeZGD/Legacy-iOS-Kit.git ${ROOT_DIR}/work/Legacy-iOS-Kit" >&2
    echo "  ./ios6-6plus.sh setup" >&2
    exit 1
fi

echo "[PASS] All required tools are ready and linked in ${TOOLS_BIN}"
