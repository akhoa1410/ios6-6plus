#!/usr/bin/env bash
# ==============================================================================
# ios6-6plus.sh — Unified Build / Flash / Boot Toolkit for iOS 6.1.4
# on iPhone 6 Plus (iPhone7,1 / N56AP, Apple A8 T7000, 4 KB Page Size, no-SEP)
# Native Linux x86_64.
#
# Usage:
#   ./ios6-6plus.sh                   # Interactive menu
#   ./ios6-6plus.sh status            # Check IPSWs, keys, repos, bootchain, RootFS
#   ./ios6-6plus.sh setup             # Create .venv, clone 4 pinned repos & link tools
#   ./ios6-6plus.sh build-boot        # Extract IPSWs + Bootchain + Ramdisk + Kernels (0-err audit) + N56 binaries
#   ./ios6-6plus.sh build-rootfs      # Build out/rootfs_n56.dmg (requires sudo; pass --offline if no internet)
#   ./ios6-6plus.sh ramdisk           # Boot SSH Ramdisk in RAM (DFU)
#   ./ios6-6plus.sh flash             # Flash out/rootfs_n56.dmg to NAND via SSH Ramdisk
#   ./ios6-6plus.sh boot              # Tethered boot iOS 6.1.4 FULL profile (default)
#   ./ios6-6plus.sh boot-minimal      # Tethered boot iOS 6.1.4 MINIMAL profile (rescue/bring-up)
#   ./ios6-6plus.sh ui-fix            # Deploy 5.5" UI v2 + OpenSSH PEM keys (pass --ramdisk or --host IP)
#   ./ios6-6plus.sh logs              # Collect dmesg, syslog, processes, IOReg & 10 latest crash logs
#   ./ios6-6plus.sh usb-help          # Show Tab 2 (usbmuxd) & Tab 3 (iproxy) helper commands
# ==============================================================================
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="$ROOT/.venv/bin/python3"

say()  { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
ok()   { printf '  \033[1;32m[OK]\033[0m %s\n' "$*"; }
warn() { printf '  \033[1;33m[!!]\033[0m %s\n' "$*"; }
die()  { printf '\033[1;31m[ERROR] %s\033[0m\n' "$*" >&2; exit 1; }

cmd_status() {
    say "Project Status — iOS 6.1.4 -> iPhone 6 Plus (iPhone7,1 / N56AP)"
    [ -x "$PY" ] && ok "Python venv: $PY" || warn "Missing .venv (run ./ios6-6plus.sh setup)"
    [ -f "$ROOT/boot/keys.env" ] && ok "boot/keys.env present" || warn "Missing boot/keys.env (copy from boot/keys.env.example)"
    [ -f "$ROOT/boot/IM4M.n56" ] && ok "boot/IM4M.n56 present" || warn "Missing boot/IM4M.n56"

    echo ""
    echo "--- Reference Repositories (repos/) ---"
    for r in DoubleSix ios6-iphone5s n0ir Skeuse; do
        [ -d "$ROOT/repos/$r" ] && ok "repos/$r" || warn "Missing repos/$r (run ./ios6-6plus.sh setup)"
    done

    echo ""
    echo "--- Official IPSWs (ipsw/) ---"
    for p in iPhone5,1_6.1.4_10B350_Restore.ipsw iPhone_5.5_10.2.1_14D27_Restore.ipsw iPodtouch_10.2.1_14D27_Restore.ipsw iPhoneSE_10.2.1_14D27_Restore.ipsw; do
        [ -f "$ROOT/ipsw/$p" ] && ok "ipsw/$p" || warn "Missing ipsw/$p"
    done

    echo ""
    echo "--- Built Artifacts (out/) ---"
    for f in \
        out/boot/iBSS.n56.img4 \
        out/boot/iBEC.n56.ramdisk.img4 \
        out/boot/iBEC.n56.ios6.img4 \
        out/boot/iBEC.n56.ios6_gpt.img4 \
        out/boot/DeviceTree.n56ap.img4 \
        out/boot/ramdisk.n56.img4 \
        out/boot/kernelcache.n56.minimal.img4 \
        out/boot/kernelcache.n56.full.img4 \
        out/rootfs_n56.dmg; do
        if [ -s "$ROOT/$f" ]; then
            ok "$f ($(du -h "$ROOT/$f" | cut -f1))"
        else
            warn "Not built yet: $f"
        fi
    done

    if [ -f "$ROOT/work/flash_n56/active_layout" ]; then
        ok "Active NAND layout: $(cat "$ROOT/work/flash_n56/active_layout")"
    fi
}

cmd_setup() {
    say "1. Setting up Python virtual environment (.venv)"
    if [ ! -x "$PY" ]; then
        python3 -m venv "$ROOT/.venv"
    fi
    "$PY" -m pip install --upgrade pip
    "$PY" -m pip install -r "$ROOT/requirements.txt"

    say "2. Cloning the 4 upstream reference repositories at verified commits"
    mkdir -p "$ROOT/repos"
    clone_pin() {
        local name="$1" url="$2" rev="$3"
        if [ ! -d "$ROOT/repos/$name/.git" ]; then
            git clone "$url" "$ROOT/repos/$name"
        fi
        git -C "$ROOT/repos/$name" checkout "$rev" || true
        ok "repos/$name @ ${rev:0:10}"
    }
    clone_pin DoubleSix     https://github.com/Edqsws/DoubleSix.git          3b74265e5825ed1ea1561587c52473a26060c1a1
    clone_pin ios6-iphone5s https://github.com/RosemGuy/ios6-iphone5s.git    9533b63a71cd1422fb62c6c9c90ddc9c1153d5ce
    clone_pin n0ir          https://github.com/Dani-error/n0ir.git           e4dc7877da321284514df86595035366c2e85cde
    clone_pin Skeuse        https://github.com/KiwiOnGit/Skeuse.git          fbdb7b05c14fc7733c6c135f9e9e2b95611178b2

    say "3. Checking and linking Linux native tools (work/tools_bin/)"
    bash "$ROOT/scripts/00_setup_missing_tools.sh"

    if [ ! -f "$ROOT/boot/keys.env" ]; then
        warn "Copy boot/keys.env.example -> boot/keys.env and fill in all 5 hex keys before building."
    fi
}

cmd_build_boot() {
    [ -x "$PY" ] || die "Missing .venv. Run ./ios6-6plus.sh setup first."
    [ -f "$ROOT/boot/keys.env" ] || die "Missing boot/keys.env."

    say "[1/5] Extracting N56AP components & reference kernels from IPSWs"
    "$PY" "$ROOT/scripts/01_extract_n56.py"

    say "[2/5] Decrypting, patching & packing Bootchain IMG4s (iBSS/iBEC/DeviceTree)"
    "$PY" "$ROOT/scripts/02_build_bootchain_n56.py"

    say "[3/5] Building N56AP SSH Ramdisk (out/boot/ramdisk.n56.img4)"
    bash "$ROOT/scripts/03_build_ramdisk_n56.sh"

    say "[4/5] Patching & auditing minimal and full XNU 10.2.1 kernels (0-error gate)"
    "$PY" "$ROOT/scripts/04a_diff_a8_kernels.py"
    "$PY" "$ROOT/scripts/04_patch_kernel_n56.py" --profile minimal
    "$PY" "$ROOT/scripts/04_patch_kernel_n56.py" --profile full --with-camera
    "$PY" "$ROOT/scripts/05_audit_kernel_n56.py" \
        --stock-raw "$ROOT/work/orig_n56/kernelcache.release.n56.raw" \
        --patched-raw "$ROOT/work/kernel_n56/kernelcache.n56.minimal.patched.raw" \
        --img4 "$ROOT/out/boot/kernelcache.n56.minimal.img4" \
        --meta-json "$ROOT/work/kernel_n56/patch_log_minimal.json"
    "$PY" "$ROOT/scripts/05_audit_kernel_n56.py" \
        --stock-raw "$ROOT/work/orig_n56/kernelcache.release.n56.raw" \
        --patched-raw "$ROOT/work/kernel_n56/kernelcache.n56.full.patched.raw" \
        --img4 "$ROOT/out/boot/kernelcache.n56.full.img4" \
        --meta-json "$ROOT/work/kernel_n56/patch_log_full.json"

    say "[5/5] Cross-compiling 7 N56AP-specific Mach-O binaries (including SkeuseFullScreen.dylib v2)"
    "$PY" "$ROOT/scripts/_build_n56_bins.py"

    ok "Bootchain + SSH Ramdisk + minimal/full Kernels (0 errors) are ready!"
    echo "Next step: ./ios6-6plus.sh build-rootfs"
}

cmd_build_rootfs() {
    local flag="--download-cydia"
    if [ "${1:-}" = "--offline" ]; then
        flag=""
    fi
    say "Building hybrid iOS 6.1.4 + N56AP RootFS (requires sudo)"
    if [ -n "$flag" ]; then
        sudo bash "$ROOT/scripts/06_build_rootfs_n56.sh" "$flag"
    else
        sudo bash "$ROOT/scripts/06_build_rootfs_n56.sh"
    fi
}

cmd_usbmux_help() {
    cat <<'EOF'
--- Open 2 extra Terminal tabs for USB SSH (keep both running) ---
  Tab 2 (usbmuxd):
    sudo systemctl stop usbmuxd 2>/dev/null || true
    sudo pkill -9 -x usbmuxd 2>/dev/null || true
    sudo rm -f /var/run/usbmuxd /var/run/usbmuxd.pid
    sudo /usr/sbin/usbmuxd -f -v --no-preflight

  Tab 3 (iproxy):
    iproxy 2222 22
------------------------------------------------------------------
EOF
}

menu() {
    while true; do
        cat <<'EOF'

======================================================================
  iOS 6.1.4 -> iPhone 6 Plus (iPhone7,1 / N56AP — A8 4KB no-SEP)
======================================================================
  1) Check project status (status)
  2) Setup .venv, clone reference repos & link tools (setup)
  3) Build Bootchain + SSH Ramdisk + minimal/full Kernels (build-boot)
  4) Build RootFS out/rootfs_n56.dmg (sudo, with Cydia + OpenSSH)
  5) Boot SSH Ramdisk (DFU)
  6) Flash iOS 6.1.4 to NAND via SSH Ramdisk (ERASES DEVICE!)
  7) Tethered Boot iOS 6.1.4 — FULL profile (default)
  8) Tethered Boot iOS 6.1.4 — MINIMAL profile (rescue / debug)
  9) Deploy 5.5" UI v2 + OpenSSH PEM keys (ui-fix)
 10) Collect debug logs & 10 latest crash logs (logs)
 11) Show Tab 2 (usbmuxd) & Tab 3 (iproxy) commands
  0) Exit
======================================================================
EOF
        read -r -p "Select [0-11]: " choice
        case "$choice" in
            1)  cmd_status ;;
            2)  cmd_setup ;;
            3)  cmd_build_boot ;;
            4)  cmd_build_rootfs ;;
            5)  bash "$ROOT/scripts/03_boot_ramdisk_test.sh" ;;
            6)  bash "$ROOT/scripts/08_flash_n56.sh" ;;
            7)  bash "$ROOT/scripts/09_boot_ios6_n56.sh" full ;;
            8)  bash "$ROOT/scripts/09_boot_ios6_n56.sh" minimal ;;
            9)  read -r -p "Live iOS 6 (Enter) or SSH Ramdisk (type r)? " m
                if [ "$m" = "r" ]; then
                    bash "$ROOT/scripts/11_deploy_ui_fix_n56.sh" --ramdisk
                else
                    bash "$ROOT/scripts/11_deploy_ui_fix_n56.sh"
                fi ;;
            10) bash "$ROOT/scripts/10_collect_debug_logs.sh" ;;
            11) cmd_usbmux_help ;;
            0)  exit 0 ;;
            *)  echo "Invalid selection." ;;
        esac
    done
}

case "${1:-}" in
    "")            menu ;;
    status)        cmd_status ;;
    setup)         cmd_setup ;;
    build-boot)    cmd_build_boot ;;
    build-rootfs)  shift; cmd_build_rootfs "$@" ;;
    ramdisk)       shift; bash "$ROOT/scripts/03_boot_ramdisk_test.sh" "$@" ;;
    flash)         shift; bash "$ROOT/scripts/08_flash_n56.sh" "$@" ;;
    boot)          shift; bash "$ROOT/scripts/09_boot_ios6_n56.sh" full "$@" ;;
    boot-minimal)  shift; bash "$ROOT/scripts/09_boot_ios6_n56.sh" minimal "$@" ;;
    ui-fix)        shift; bash "$ROOT/scripts/11_deploy_ui_fix_n56.sh" "$@" ;;
    logs)          shift; bash "$ROOT/scripts/10_collect_debug_logs.sh" "$@" ;;
    usb-help)      cmd_usbmux_help ;;
    -h|--help)     sed -n '2,20p' "$0" ;;
    *)             die "Unknown command: $1 (see ./ios6-6plus.sh --help)" ;;
esac
