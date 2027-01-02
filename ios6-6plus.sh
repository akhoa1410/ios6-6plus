#!/usr/bin/env bash
# ==============================================================================
# ios6-6plus.sh — Unified Build / Flash / Boot Toolkit for iOS 6.1.4
# on iPhone 6 Plus (iPhone7,1 / N56AP, Apple A8 T7000, 4 KB Page Size, no-SEP)
# Native Linux x86_64.
#
# Usage:
#   ./ios6-6plus.sh                    # Interactive CLI menu
#   ./ios6-6plus.sh gui                # Launch native GTK3 + VTE Desktop GUI (ios6-6plus-gui.sh)
#   ./ios6-6plus.sh status             # Check IPSWs, keys, IM4M, repos, tools, outputs
#   ./ios6-6plus.sh setup              # Create .venv, clone 4 pinned repos & link Linux tools
#   ./ios6-6plus.sh download-ipsw      # Download all 4 official Apple IPSWs into ipsw/ & verify SHA256
#   ./ios6-6plus.sh fetch-im4m [file]  # Fetch N56AP SHSH2 via tsschecker (or import .shsh2) -> boot/IM4M.n56
#   ./ios6-6plus.sh build-boot         # Extract IPSWs + Bootchain + Ramdisk + Kernels (0-err) + N56 bins
#   ./ios6-6plus.sh build-rootfs       # Build out/rootfs_n56.dmg (requires sudo; pass --offline if no net)
#   ./ios6-6plus.sh ramdisk            # Boot SSH Ramdisk in RAM (DFU)
#   ./ios6-6plus.sh flash              # Flash out/rootfs_n56.dmg to NAND via SSH Ramdisk
#   ./ios6-6plus.sh boot               # Tethered boot iOS 6.1.4 FULL profile (default)
#   ./ios6-6plus.sh boot-minimal       # Tethered boot iOS 6.1.4 MINIMAL profile (rescue/bring-up)
#   ./ios6-6plus.sh ui-fix             # Deploy 5.5" UI v3.7 + N56AP Display + OpenSSH PEM (--ramdisk/--host)
#   ./ios6-6plus.sh install-appsync    # Deploy Native AppSync v2 + Cydia shim for Veteris (Ramdisk/Live)
#   ./ios6-6plus.sh fix-video          # Patch N56 AVCaptureSession.plist (disable H4ISP EIS/HDR) for video recording
#   ./ios6-6plus.sh fix-cydia          # Deploy 4KB skeuse_tweaks + BearSSL TLS 1.2 HTTPS + APT tuning (--dfu/--inspect/--revert)
#   ./ios6-6plus.sh fix-ssh            # Repair OpenSSH 6.7p1 (UsePrivilegeSeparation no + PEM/Ed25519 keys, --dfu/--inspect)
#   ./ios6-6plus.sh fix-certs          # Install 122+ modern Root CAs (TrustStore) & fix Keychains 64:64 / profiled (--dfu/--inspect)
#   ./ios6-6plus.sh ssh [host] [port]  # Open interactive SSH shell (default localhost:2222, or <wifi_ip> 22)
#   ./ios6-6plus.sh rescue             # Diagnose/rescue Cydia black screen via SSH Ramdisk (--inspect/--fix)
#   ./ios6-6plus.sh logs               # Collect dmesg, syslog, processes, IOReg & 10 latest crash logs
#   ./ios6-6plus.sh usb-help           # Show Tab 2 (usbmuxd) & Tab 3 (iproxy) helper commands
# ==============================================================================
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="$ROOT/.venv/bin/python3"

say()  { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
ok()   { printf '  \033[1;32m[OK]\033[0m %s\n' "$*"; }
warn() { printf '  \033[1;33m[!!]\033[0m %s\n' "$*"; }
die()  { printf '\033[1;31m[ERROR] %s\033[0m\n' "$*" >&2; exit 1; }

# Official Apple CDN IPSWs (filename | bytes | sha256 | official Apple URL)
IPSW_SPECS=(
    "iPhone5,1_6.1.4_10B350_Restore.ipsw|1037550400|02f6073dbef688185f721455b795efd9501babd2976c8d2def70fdd9abadf20e|https://secure-appldnld.apple.com/iOS6.1/091-3403.20130502.Xerz1/iPhone5,1_6.1.4_10B350_Restore.ipsw"
    "iPhone_5.5_10.2.1_14D27_Restore.ipsw|2683716466|060cdb4aa7d3d7ade0c9da2edec695b339b9ec903a9815d6356556bf948bf208|http://appldnld.apple.com/ios10.2.1/031-96800-20170112-6151CD56-D81D-11E6-A447-F501D55B5B9D/iPhone_5.5_10.2.1_14D27_Restore.ipsw"
    "iPodtouch_10.2.1_14D27_Restore.ipsw|2206939384|dd72f555d6524d2b7aad04b47834e4d6027fb27100830baa1cf13241e5da4324|http://appldnld.apple.com/ios10.2.1/031-96702-20170112-61539B5E-D81D-11E6-A2F4-EA01D55B5B9D/iPodtouch_10.2.1_14D27_Restore.ipsw"
    "iPhoneSE_10.2.1_14D27_Restore.ipsw|2355627938|59903e0e126d05b695fbe730a7c61a17dac9d9cf0139817d943a32f6bd9f9a0e|http://appldnld.apple.com/ios10.2.1/031-96769-20170112-61558B4E-D81D-11E6-9610-F301D55B5B9D/iPhoneSE_10.2.1_14D27_Restore.ipsw"
)

cmd_status() {
    say "Project Status — iOS 6.1.4 -> iPhone 6 Plus (iPhone7,1 / N56AP)"
    [ -x "$PY" ] && ok "Python venv: $PY" || warn "Missing .venv (run: ./ios6-6plus.sh setup)"
    [ -f "$ROOT/boot/keys.env" ] && ok "boot/keys.env present" || warn "Missing boot/keys.env (copy boot/keys.env.example -> boot/keys.env)"
    [ -f "$ROOT/boot/IM4M.n56" ] && ok "boot/IM4M.n56 present" || warn "Missing boot/IM4M.n56 (run: ./ios6-6plus.sh fetch-im4m)"

    echo ""
    echo "--- Reference Repositories (repos/) ---"
    for r in DoubleSix ios6-iphone5s n0ir Skeuse; do
        [ -d "$ROOT/repos/$r" ] && ok "repos/$r" || warn "Missing repos/$r (run: ./ios6-6plus.sh setup)"
    done

    echo ""
    echo "--- Official Apple IPSWs (ipsw/) ---"
    for spec in "${IPSW_SPECS[@]}"; do
        IFS='|' read -r fname fsize fsha furl <<< "$spec"
        if [ -f "$ROOT/ipsw/$fname" ]; then
            local actual_size
            actual_size="$(stat -c %s "$ROOT/ipsw/$fname")"
            if [ "$actual_size" = "$fsize" ]; then
                ok "ipsw/$fname ($(du -h "$ROOT/ipsw/$fname" | cut -f1))"
            else
                warn "Incomplete ipsw/$fname ($actual_size / $fsize bytes — run: ./ios6-6plus.sh download-ipsw)"
            fi
        else
            warn "Missing ipsw/$fname (run: ./ios6-6plus.sh download-ipsw)"
        fi
    done

    echo ""
    echo "--- Linked Linux Tools (work/tools_bin/) ---"
    local missing_tools=0
    for t in gaster irecovery img4 img4tool iBoot64Patcher hfsplus ldid KPlooshFinder kerneldiff vfdecrypt; do
        if [ ! -x "$ROOT/work/tools_bin/$t" ]; then
            warn "Missing tool link: work/tools_bin/$t"
            missing_tools=$((missing_tools + 1))
        fi
    done
    [ "$missing_tools" -eq 0 ] && ok "All 10 DFU / IMG4 / iBoot / Mach-O tools linked in work/tools_bin/"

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
    if ! bash "$ROOT/scripts/00_setup_missing_tools.sh"; then
        if [ ! -d "$ROOT/work/Legacy-iOS-Kit/bin/linux/x86_64" ]; then
            say "Cloning Legacy-iOS-Kit (--depth 1) for prebuilt Linux x86_64 DFU/IMG4 binaries"
            mkdir -p "$ROOT/work"
            git clone --depth 1 https://github.com/LukeZGD/Legacy-iOS-Kit.git "$ROOT/work/Legacy-iOS-Kit"
            bash "$ROOT/scripts/00_setup_missing_tools.sh"
        else
            die "Some required system tools are still missing. Install the apt packages listed above and re-run ./ios6-6plus.sh setup."
        fi
    fi

    if [ -f "$ROOT/iOS6-6Plus-Toolkit.desktop" ]; then
        chmod +x "$ROOT/ios6-6plus-gui.sh" "$ROOT/iOS6-6Plus-Toolkit.desktop" 2>/dev/null || true
        if [ -f "$ROOT/gui/icon.png" ]; then
            mkdir -p "$HOME/.local/share/icons/hicolor/256x256/apps" "$HOME/.local/share/pixmaps"
            cp -f "$ROOT/gui/icon.png" "$HOME/.local/share/icons/hicolor/256x256/apps/ios6-6plus-toolkit.png"
            cp -f "$ROOT/gui/icon.png" "$HOME/.local/share/pixmaps/ios6-6plus-toolkit.png"
            command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -f -t "$HOME/.local/share/icons/hicolor" >/dev/null 2>&1 || true
        fi
        if command -v gio >/dev/null 2>&1; then
            local dsha
            dsha="$(sha256sum "$ROOT/iOS6-6Plus-Toolkit.desktop" | awk '{print $1}')"
            gio set -t string "$ROOT/iOS6-6Plus-Toolkit.desktop" metadata::xfce-exe-checksum "$dsha" 2>/dev/null || true
            gio set "$ROOT/iOS6-6Plus-Toolkit.desktop" metadata::trusted true 2>/dev/null || true
        fi
        ok "Double-click launcher ready: $ROOT/iOS6-6Plus-Toolkit.desktop"
    fi

    if [ ! -f "$ROOT/boot/keys.env" ]; then
        warn "Next: cp boot/keys.env.example boot/keys.env  (and fill in all 5 hex keys)"
    fi
    if [ ! -f "$ROOT/boot/IM4M.n56" ]; then
        warn "Next: ./ios6-6plus.sh fetch-im4m  (generates boot/IM4M.n56 for N56AP)"
    fi
    warn "Next: ./ios6-6plus.sh download-ipsw  (downloads & verifies all 4 official Apple IPSWs into ipsw/)"
}

cmd_download_ipsw() {
    command -v curl >/dev/null 2>&1 || die "curl is required. Install: sudo apt install curl"
    mkdir -p "$ROOT/ipsw"
    say "Downloading & verifying the 4 official Apple IPSWs into $ROOT/ipsw/ (~7.7 GB total)"
    echo "    (Resumable downloads via curl -C -; already-verified files are skipped automatically.)"

    local idx=0
    local total="${#IPSW_SPECS[@]}"
    for spec in "${IPSW_SPECS[@]}"; do
        idx=$((idx + 1))
        IFS='|' read -r fname fsize fsha furl <<< "$spec"
        local dst="$ROOT/ipsw/$fname"
        echo ""
        echo "[$idx/$total] $fname ($((fsize / 1048576)) MiB)"

        if [ -f "$dst" ]; then
            local cur_size
            cur_size="$(stat -c %s "$dst")"
            if [ "$cur_size" = "$fsize" ]; then
                echo "  [*] File exists with expected size ($fsize B) — verifying SHA256..."
                if echo "${fsha}  ${dst}" | sha256sum -c --status; then
                    ok "Verified existing ipsw/$fname (SHA256 OK)"
                    continue
                else
                    warn "Checksum mismatch on existing $fname — re-downloading..."
                    rm -f "$dst"
                fi
            else
                echo "  [*] Resuming partial download ($cur_size / $fsize bytes)..."
            fi
        fi

        curl -fL -C - --retry 3 --retry-delay 5 --progress-bar -o "$dst" "$furl"

        local got_size
        got_size="$(stat -c %s "$dst")"
        [ "$got_size" = "$fsize" ] || die "$fname size mismatch: got $got_size, expected $fsize bytes."

        echo "  [*] Verifying SHA256..."
        if echo "${fsha}  ${dst}" | sha256sum -c --status; then
            ok "Verified ipsw/$fname (SHA256: ${fsha:0:16}...)"
        else
            die "SHA256 mismatch on $fname! Delete $dst and re-run ./ios6-6plus.sh download-ipsw."
        fi
    done

    say "All 4 official Apple IPSWs are verified in $ROOT/ipsw/"
}

cmd_fetch_im4m() {
    [ -x "$PY" ] || die "Missing .venv. Run ./ios6-6plus.sh setup first."
    mkdir -p "$ROOT/boot"
    local dst="$ROOT/boot/IM4M.n56"
    local src_shsh="${1:-}"
    local tmp_dir=""

    if [ -n "$src_shsh" ]; then
        [ -f "$src_shsh" ] || die "SHSH/IM4M file not found: $src_shsh"
        say "Importing N56AP IM4M ticket from $src_shsh -> boot/IM4M.n56"
    else
        local tsschecker_bin=""
        for cand in \
            "$ROOT/work/tools_bin/tsschecker" \
            "$ROOT/work/Legacy-iOS-Kit/bin/linux/x86_64/tsschecker" \
            "$HOME/Legacy-iOS-Kit/bin/linux/x86_64/tsschecker"; do
            if [ -x "$cand" ]; then
                tsschecker_bin="$cand"
                break
            fi
        done
        if [ -z "$tsschecker_bin" ] && command -v tsschecker >/dev/null 2>&1; then
            tsschecker_bin="$(command -v tsschecker)"
        fi
        if [ -z "$tsschecker_bin" ]; then
            die "tsschecker not found. Run ./ios6-6plus.sh setup (clones Legacy-iOS-Kit) or pass an existing iPhone7,1 .shsh2: ./ios6-6plus.sh fetch-im4m /path/to/blob.shsh2"
        fi

        say "Fetching signed iOS 12.5.x SHSH2 blob for iPhone 6 Plus (iPhone7,1 / n56ap) via tsschecker"
        tmp_dir="$(mktemp -d "${ROOT}/work/im4m_fetch.XXXXXX")"
        trap 'rm -rf "${tmp_dir:-}"' RETURN
        "$tsschecker_bin" -d iPhone7,1 -B n56ap -l -s --save-path "$tmp_dir"
        src_shsh="$(find "$tmp_dir" -maxdepth 1 -type f -name '*.shsh*' | head -n 1)"
        [ -n "$src_shsh" ] || die "tsschecker did not save an .shsh2 file."
    fi

    "$PY" - "$src_shsh" "$dst" <<'PY'
import pathlib, plistlib, sys, pyimg4

src = pathlib.Path(sys.argv[1])
dst = pathlib.Path(sys.argv[2])
raw = src.read_bytes()
if raw.lstrip()[:1] in (b"<", b"b"):
    pl = plistlib.loads(raw)
    if "ApImg4Ticket" not in pl:
        raise SystemExit("ERROR: SHSH plist does not contain ApImg4Ticket.")
    raw = bytes(pl["ApImg4Ticket"])

im4m = pyimg4.IM4M(raw)
if im4m.chip_id != 0x7000 or im4m.board_id != 0x04:
    raise SystemExit(
        f"ERROR: IM4M is NOT for iPhone 6 Plus (N56AP)! "
        f"Got chip_id={im4m.chip_id:#06x} board_id={im4m.board_id:#04x} (expected 0x7000 / 0x04)."
    )
dst.write_bytes(raw)
print(
    f"  [OK] Saved verified N56AP IM4M -> {dst} "
    f"({len(raw)} B, chip_id={im4m.chip_id:#06x}, board_id={im4m.board_id:#04x}, ecid={im4m.ecid:#x})"
)
PY
}

cmd_build_boot() {
    [ -x "$PY" ] || die "Missing .venv. Run ./ios6-6plus.sh setup first."
    [ -f "$ROOT/boot/keys.env" ] || die "Missing boot/keys.env. Copy boot/keys.env.example -> boot/keys.env and fill in all 5 hex keys."
    [ -f "$ROOT/boot/IM4M.n56" ] || die "Missing boot/IM4M.n56. Run ./ios6-6plus.sh fetch-im4m first."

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

    say "[5/5] Cross-compiling & verifying 10 N56AP Mach-O binaries (UI v3.7, N56Display, 4KB tweaks, BearSSL HTTPS)"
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

cmd_ssh() {
    local host="${1:-localhost}"
    local port="${2:-}"
    if [ -z "$port" ]; then
        if [ "$host" = "localhost" ] || [ "$host" = "127.0.0.1" ]; then
            port=2222
        else
            port=22
        fi
    fi
    say "Connecting SSH -> root@${host}:${port} (default password: alpine)"
    exec ssh \
        -o StrictHostKeyChecking=no \
        -o UserKnownHostsFile=/dev/null \
        -o HostKeyAlgorithms=+ssh-rsa \
        -o PubkeyAcceptedKeyTypes=+ssh-rsa \
        -p "${port}" "root@${host}"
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

  (Only needed during Flash, live USB SSH, ui-fix, or logs — NOT needed for daily boot!)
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
  2) Setup .venv, clone 4 pinned repos & link Linux tools (setup)
  3) Download & verify all 4 official Apple IPSWs -> ipsw/ (download-ipsw)
  4) Fetch/generate N56AP IM4M ticket -> boot/IM4M.n56 (fetch-im4m)
  5) Build Bootchain + SSH Ramdisk + minimal/full Kernels (build-boot)
  6) Build RootFS out/rootfs_n56.dmg (sudo, with Cydia + OpenSSH)
  7) Boot SSH Ramdisk in RAM (DFU)
  8) Flash iOS 6.1.4 to NAND via SSH Ramdisk (ERASES DEVICE!)
  9) Tethered Boot iOS 6.1.4 — FULL profile (default)
 10) Tethered Boot iOS 6.1.4 — MINIMAL profile (rescue / debug)
 11) Deploy 5.5" UI v3.7 + N56AP Display + OpenSSH PEM (ui-fix)
 12) Install Native AppSync v2 + Veteris Cydia shim (install-appsync)
 13) Fix video recording (strip H4ISP EIS/HDR in AVCaptureSession.plist)
 14) Fix Cydia tweaks (4KB) + BearSSL HTTPS + APT timeouts (fix-cydia)
 15) Fix OpenSSH 6.7p1 on Live iOS 6 (UsePrivilegeSeparation no + keys, fix-ssh)
 16) Fix Root CA Certs & Profiles (122+ CAs + Keychains 64:64, fix-certs)
 17) Open interactive SSH shell into iPhone (ssh)
 18) Rescue Cydia black screen / AppSync conflict via Ramdisk (rescue)
 19) Collect debug logs & 10 latest crash logs (logs)
 20) Show Tab 2 (usbmuxd) & Tab 3 (iproxy) commands
  0) Exit
======================================================================
EOF
        read -r -p "Select [0-20]: " choice
        case "$choice" in
            1)  cmd_status ;;
            2)  cmd_setup ;;
            3)  cmd_download_ipsw ;;
            4)  read -r -p "Path to existing iPhone7,1 .shsh2 (or Enter to fetch automatically): " sp
                cmd_fetch_im4m "$sp" ;;
            5)  cmd_build_boot ;;
            6)  cmd_build_rootfs ;;
            7)  bash "$ROOT/scripts/03_boot_ramdisk_test.sh" ;;
            8)  bash "$ROOT/scripts/08_flash_n56.sh" ;;
            9)  bash "$ROOT/scripts/09_boot_ios6_n56.sh" full ;;
            10) bash "$ROOT/scripts/09_boot_ios6_n56.sh" minimal ;;
            11) read -r -p "Live iOS 6 (Enter) or SSH Ramdisk (type r)? " m
                if [ "$m" = "r" ]; then
                    bash "$ROOT/scripts/11_deploy_ui_fix_n56.sh" --ramdisk
                else
                    bash "$ROOT/scripts/11_deploy_ui_fix_n56.sh"
                fi ;;
            12) bash "$ROOT/scripts/12_rescue_cydia_n56.sh" --install-appsync ;;
            13) bash "$ROOT/scripts/12_rescue_cydia_n56.sh" --fix-video ;;
            14) read -r -p "Run via Live iOS 6 / active Ramdisk (Enter) or full DFU boot (type d)? " cm
                if [ "$cm" = "d" ] || [ "$cm" = "D" ]; then
                    bash "$ROOT/scripts/13_fix_cydia_n56.sh" --dfu
                else
                    bash "$ROOT/scripts/13_fix_cydia_n56.sh"
                fi ;;
            15) read -r -p "Run via active Ramdisk/Live (Enter) or full DFU boot (type d)? " sm
                if [ "$sm" = "d" ] || [ "$sm" = "D" ]; then
                    bash "$ROOT/scripts/14_fix_ssh_n56.sh" --dfu
                else
                    bash "$ROOT/scripts/14_fix_ssh_n56.sh"
                fi ;;
            16) read -r -p "Run via Live iOS 6 / active Ramdisk (Enter) or full DFU boot (type d)? " tm
                if [ "$tm" = "d" ] || [ "$tm" = "D" ]; then
                    bash "$ROOT/scripts/15_fix_certs_n56.sh" --dfu
                else
                    bash "$ROOT/scripts/15_fix_certs_n56.sh"
                fi ;;
            17) read -r -p "Host [Enter = localhost:2222, or type Wi-Fi IP]: " shost
                cmd_ssh "${shost:-localhost}" ;;
            18) read -r -p "Mode: [i]nspect, [f]ix AppSync (default), or [a]ll non-stock tweaks? " rm
                case "$rm" in
                    i|I) bash "$ROOT/scripts/12_rescue_cydia_n56.sh" --inspect ;;
                    a|A) bash "$ROOT/scripts/12_rescue_cydia_n56.sh" --fix-all ;;
                    *)   bash "$ROOT/scripts/12_rescue_cydia_n56.sh" --fix ;;
                esac ;;
            19) bash "$ROOT/scripts/10_collect_debug_logs.sh" ;;
            20) cmd_usbmux_help ;;
            0)  exit 0 ;;
            *)  echo "Invalid selection." ;;
        esac
    done
}

case "${1:-}" in
    "")               menu ;;
    status)           cmd_status ;;
    gui)              shift; exec bash "$ROOT/ios6-6plus-gui.sh" "$@" ;;
    setup)            cmd_setup ;;
    download-ipsw)    cmd_download_ipsw ;;
    fetch-im4m)       shift; cmd_fetch_im4m "${1:-}" ;;
    build-boot)       cmd_build_boot ;;
    build-rootfs)     shift; cmd_build_rootfs "$@" ;;
    ramdisk)          shift; bash "$ROOT/scripts/03_boot_ramdisk_test.sh" "$@" ;;
    flash)            shift; bash "$ROOT/scripts/08_flash_n56.sh" "$@" ;;
    boot)             shift; bash "$ROOT/scripts/09_boot_ios6_n56.sh" full "$@" ;;
    boot-minimal)     shift; bash "$ROOT/scripts/09_boot_ios6_n56.sh" minimal "$@" ;;
    ui-fix)           shift; bash "$ROOT/scripts/11_deploy_ui_fix_n56.sh" "$@" ;;
    install-appsync)  shift; bash "$ROOT/scripts/12_rescue_cydia_n56.sh" --install-appsync "$@" ;;
    fix-video)        shift; bash "$ROOT/scripts/12_rescue_cydia_n56.sh" --fix-video "$@" ;;
    fix-cydia)        shift; bash "$ROOT/scripts/13_fix_cydia_n56.sh" "$@" ;;
    fix-ssh)          shift; bash "$ROOT/scripts/14_fix_ssh_n56.sh" "$@" ;;
    fix-certs)        shift; bash "$ROOT/scripts/15_fix_certs_n56.sh" "$@" ;;
    ssh)              shift; cmd_ssh "$@" ;;
    rescue)           shift; bash "$ROOT/scripts/12_rescue_cydia_n56.sh" "$@" ;;
    logs)             shift; bash "$ROOT/scripts/10_collect_debug_logs.sh" "$@" ;;
    usb-help)         cmd_usbmux_help ;;
    -h|--help)        sed -n '2,25p' "$0" ;;
    *)             die "Unknown command: $1 (see ./ios6-6plus.sh --help)" ;;
esac
