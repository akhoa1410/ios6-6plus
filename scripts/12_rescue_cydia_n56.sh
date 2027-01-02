#!/usr/bin/env bash
# ==============================================================================
# scripts/12_rescue_cydia_n56.sh
# Diagnose & rescue black screen / bootloop after installing Cydia tweaks
# (e.g., AppSync Unified / Substrate updates) on iPhone 6 Plus (N56AP) WITHOUT reflashing!
#
# Modes:
#   bash scripts/12_rescue_cydia_n56.sh --inspect       # SSH Ramdisk: read-only diagnosis + fsck_hfs -fy
#   bash scripts/12_rescue_cydia_n56.sh --fix           # SSH Ramdisk: quarantine AppSync, clean dpkg/status safely
#   bash scripts/12_rescue_cydia_n56.sh --fix-all       # SSH Ramdisk: --fix + quarantine ALL non-stock dylibs
#   bash scripts/12_rescue_cydia_n56.sh --restore-dpkg  # Live iOS 6 / Ramdisk: restore dpkg/status from backup
#   bash scripts/12_rescue_cydia_n56.sh --install-appsync
#                                                       # Ramdisk / Live: deploy Native AppSync v2 (libA5sInstall.dylib)
#                                                       #   + register virtual net.angelxwind.appsyncunified 116.0 for Veteris
# ==============================================================================
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LAYOUT_FILE="${ROOT_DIR}/work/flash_n56/active_layout"
SUBSTRATE_DEB="${ROOT_DIR}/work/debs_cache/mobilesubstrate_0.9.6301_iphoneos-arm.deb"
A5S_INSTALL_DYLIB="${ROOT_DIR}/work/n56_bins/libA5sInstall.dylib"
STOCK_INSTALLD="$(find "${ROOT_DIR}/work/rootfs_n56/ext_ios6" -maxdepth 4 -path '*/usr/libexec/installd' 2>/dev/null | head -n 1 || true)"

SSH_HOST="localhost"
SSH_PORT=2222
MODE="inspect"
RESTORE_SUBSTRATE=0

while [ $# -gt 0 ]; do
    case "$1" in
        --inspect)           MODE="inspect"; shift ;;
        --fix)               MODE="fix"; shift ;;
        --fix-all)           MODE="fix-all"; shift ;;
        --restore-dpkg)      MODE="restore-dpkg"; shift ;;
        --install-appsync)   MODE="install-appsync"; shift ;;
        --check-video)       MODE="check-video"; shift ;;
        --fix-video)         MODE="fix-video"; shift ;;
        --restore-substrate) RESTORE_SUBSTRATE=1; shift ;;
        --host)              SSH_HOST="$2"; shift 2 ;;
        --port)              SSH_PORT="$2"; shift 2 ;;
        -h|--help)
            sed -n '2,16p' "$0"
            exit 0
            ;;
        *) echo "Invalid option: $1" >&2; exit 2 ;;
    esac
done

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
        sshpass -p "${SSHPW:-alpine}" ssh "${SSH_OPTS[@]}" "root@${SSH_HOST}" "$@"
    else
        ssh "${SSH_OPTS[@]}" "root@${SSH_HOST}" "$@"
    fi
}

filter_dpkg_status_host() {
    # Pull remote status file, strip appsync stanzas safely on Linux host via python3,
    # and write back ONLY if output is non-empty and valid.
    local remote_src="$1"
    local remote_dst="$2"
    local tmp_dir
    tmp_dir="$(mktemp -d)"
    trap 'rm -rf "${tmp_dir:-}"' RETURN

    rssh "/bin/cat '${remote_src}'" > "${tmp_dir}/status.in"
    if [ ! -s "${tmp_dir}/status.in" ]; then
        echo "  [WARN] ${remote_src} is empty or missing; skipping dpkg/status update."
        return 1
    fi

    python3 - "${tmp_dir}/status.in" "${tmp_dir}/status.out" <<'PY'
import pathlib, re, sys

src = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8", errors="replace")
stanzas = [s.strip() for s in re.split(r"\n{2,}", src.strip()) if s.strip()]
kept = []
removed = []
for st in stanzas:
    m = re.search(r"^Package:\s*(.+)$", st, re.M)
    pkg = m.group(1).strip() if m else ""
    if "appsync" in pkg.lower():
        removed.append(pkg)
    else:
        kept.append(st)

if not kept:
    raise SystemExit("ERROR: Refusing to write empty dpkg/status!")

pathlib.Path(sys.argv[2]).write_text("\n\n".join(kept) + "\n\n", encoding="utf-8")
print(f"  [OK] dpkg/status filtered cleanly: kept={len(kept)} packages, removed={removed or ['none']}")
PY

    cat "${tmp_dir}/status.out" | rssh "/bin/cat > '${remote_dst}.new' && /bin/mv -f '${remote_dst}.new' '${remote_dst}' && /bin/chmod 644 '${remote_dst}'"
}

register_native_appsync_dpkg() {
    # Pull remote status file, strip any conflicting appsync stanzas, append virtual
    # net.angelxwind.appsyncunified (116.0) stanza, and push back safely.
    local remote_status="$1"
    local remote_info_dir="$2"
    local tmp_dir
    tmp_dir="$(mktemp -d)"
    trap 'rm -rf "${tmp_dir:-}"' RETURN

    rssh "/bin/cat '${remote_status}'" > "${tmp_dir}/status.in"
    if [ ! -s "${tmp_dir}/status.in" ]; then
        echo "[FAIL] ${remote_status} is empty or missing! Run --restore-dpkg first." >&2
        return 1
    fi

    python3 - "${tmp_dir}/status.in" "${tmp_dir}/status.out" <<'PY'
import pathlib, re, sys

src = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8", errors="replace")
stanzas = [s.strip() for s in re.split(r"\n{2,}", src.strip()) if s.strip()]
kept = []
for st in stanzas:
    m = re.search(r"^Package:\s*(.+)$", st, re.M)
    pkg = m.group(1).strip().lower() if m else ""
    if "appsync" in pkg:
        continue
    kept.append(st)

shim = (
    "Package: net.angelxwind.appsyncunified\n"
    "Status: install ok installed\n"
    "Priority: optional\n"
    "Section: Tweaks\n"
    "Installed-Size: 16\n"
    "Maintainer: N56AP Native AppSync <local@localhost>\n"
    "Architecture: iphoneos-arm\n"
    "Version: 116.0\n"
    "Provides: appsync, net.angelxwind.appsyncunified\n"
    "Replaces: appsync\n"
    "Description: Native installd AppSync (libA5sInstall.dylib) built into N56AP iOS 6.1.4.\n"
    " Satisfies Cydia dependencies (such as Veteris) without conflicting SpringBoard dylibs.\n"
    "Name: AppSync Unified (N56AP Native)"
)
kept.append(shim)
pathlib.Path(sys.argv[2]).write_text("\n\n".join(kept) + "\n\n", encoding="utf-8")
print(f"  [OK] Registered net.angelxwind.appsyncunified 116.0 (total packages: {len(kept)})")
PY

    cat "${tmp_dir}/status.out" | rssh "/bin/cat > '${remote_status}.new' && /bin/mv -f '${remote_status}.new' '${remote_status}' && /bin/chmod 644 '${remote_status}'"
    printf '/.\n/usr/lib/libA5sInstall.dylib\n' | rssh "/bin/cat > '${remote_info_dir}/net.angelxwind.appsyncunified.list' && /bin/chmod 644 '${remote_info_dir}/net.angelxwind.appsyncunified.list'"
}

echo "=== [Rescue N56AP] Connecting via SSH to root@${SSH_HOST}:${SSH_PORT} ==="
DEV_INFO="$(rssh '/usr/sbin/sysctl -n hw.model; /usr/sbin/sysctl -n kern.bootargs' || true)"
DEV_MODEL="$(echo "${DEV_INFO}" | sed -n '1p' | tr -d '\r')"
BOOTARGS="$(echo "${DEV_INFO}" | sed -n '2p' | tr -d '\r')"
echo "  [*] hw.model      = ${DEV_MODEL:-unknown}"
echo "  [*] kern.bootargs = ${BOOTARGS:-unknown}"

if ! grep -qiE '^N56(AP|DEV)?$' <<<"${DEV_MODEL}"; then
    echo "[FAIL] Device is not iPhone 6 Plus (N56AP) or SSH failed!" >&2
    exit 1
fi

LAYOUT="$(cat "${LAYOUT_FILE}" 2>/dev/null || echo gpt)"
if [ "${LAYOUT}" = "gpt" ]; then
    SYS_B="/dev/disk0s2"; SYS_R="/dev/rdisk0s2"
    DATA_B="/dev/disk0s1"; DATA_R="/dev/rdisk0s1"
else
    SYS_B="/dev/disk0s1s1"; SYS_R="/dev/rdisk0s1s1"
    DATA_B="/dev/disk0s1s2"; DATA_R="/dev/rdisk0s1s2"
fi

if [ "${MODE}" = "restore-dpkg" ]; then
    if grep -q 'rd=md0' <<<"${BOOTARGS}"; then
        echo "=== [RAMDISK MODE] Mounting ${DATA_B} (/mnt2) & restoring /mnt2/lib/dpkg/status ==="
        rssh "set -e; /sbin/umount /mnt2 2>/dev/null || true; /bin/mkdir -p /mnt2; /sbin/fsck_hfs -fy ${DATA_R} || true; /sbin/mount_hfs ${DATA_B} /mnt2"
        filter_dpkg_status_host "/mnt2/lib/dpkg/status.bak_rescue" "/mnt2/lib/dpkg/status"
        rssh "/bin/rm -f /mnt2/lib/dpkg/info/*appsync* /mnt2/tmp/skeuse_tweaks_loading.installd 2>/dev/null || true; /bin/sync; /sbin/umount /mnt2; /bin/sync"
        echo "[OK] Cydia dpkg database restored cleanly on NAND! Enter DFU and run: ./ios6-6plus.sh boot"
    else
        echo "=== [LIVE MODE] Restoring /var/lib/dpkg/status from status.bak_rescue (minus AppSync) ==="
        filter_dpkg_status_host "/var/lib/dpkg/status.bak_rescue" "/var/lib/dpkg/status"
        rssh "rm -f /var/lib/dpkg/info/*appsync* /var/tmp/skeuse_tweaks_loading.installd 2>/dev/null || true; sync"
        echo "[OK] Cydia dpkg database restored! Re-open Cydia to verify Installed packages."
    fi
    exit 0
fi

if [ "${MODE}" = "install-appsync" ]; then
    [ -s "${A5S_INSTALL_DYLIB}" ] || { echo "[FAIL] Missing ${A5S_INSTALL_DYLIB}. Run: ./.venv/bin/python3 scripts/_build_n56_bins.py" >&2; exit 1; }
    if grep -q 'rd=md0' <<<"${BOOTARGS}"; then
        echo "=== [RAMDISK MODE] Installing Native AppSync v2 (libA5sInstall.dylib) + Veteris Cydia shim ==="
        rssh "set -e; /sbin/umount /mnt2 2>/dev/null || true; /sbin/umount /mnt1 2>/dev/null || true; /bin/mkdir -p /mnt1 /mnt2; /sbin/fsck_hfs -fy ${SYS_R}; /sbin/fsck_hfs -fy ${DATA_R} || true; /sbin/mount_hfs ${SYS_B} /mnt1; /sbin/mount_hfs ${DATA_B} /mnt2"
        echo "  [*] Deploying Native AppSync v2 -> /mnt1/usr/lib/libA5sInstall.dylib ($(stat -c %s "${A5S_INSTALL_DYLIB}") B)"
        cat "${A5S_INSTALL_DYLIB}" | rssh "/bin/cat > /mnt1/usr/lib/libA5sInstall.dylib && /bin/chmod 755 /mnt1/usr/lib/libA5sInstall.dylib && /usr/sbin/chown 0:0 /mnt1/usr/lib/libA5sInstall.dylib"
        rssh "/bin/rm -f /mnt1/Library/MobileSubstrate/DynamicLibraries/*[Aa][Pp][Pp][Ss][Yy][Nn][Cc]* /mnt2/tmp/skeuse_tweaks_loading.installd 2>/dev/null || true"
        rssh "/bin/cp -f /mnt2/lib/dpkg/status /mnt2/lib/dpkg/status.bak_appsync 2>/dev/null || true"
        register_native_appsync_dpkg "/mnt2/lib/dpkg/status" "/mnt2/lib/dpkg/info"
        rssh "/bin/sync; /sbin/umount /mnt2; /sbin/umount /mnt1; /bin/sync"
        echo ""
        echo "=============================================================================="
        echo " [OK] Native AppSync v2 installed + net.angelxwind.appsyncunified 116.0 registered!"
        echo " Enter DFU and boot: ./ios6-6plus.sh boot"
        echo " Then open Cydia -> install Veteris / Veteris Helper directly (no AppSync conflict!)."
        echo "=============================================================================="
    else
        echo "=== [LIVE MODE] Installing Native AppSync v2 (libA5sInstall.dylib) + Veteris Cydia shim ==="
        cat "${A5S_INSTALL_DYLIB}" | rssh "/bin/cat > /usr/lib/libA5sInstall.dylib.new && /bin/chmod 755 /usr/lib/libA5sInstall.dylib.new && /usr/sbin/chown 0:0 /usr/lib/libA5sInstall.dylib.new && /bin/mv -f /usr/lib/libA5sInstall.dylib.new /usr/lib/libA5sInstall.dylib"
        rssh "/bin/rm -f /Library/MobileSubstrate/DynamicLibraries/*[Aa][Pp][Pp][Ss][Yy][Nn][Cc]* /var/tmp/skeuse_tweaks_loading.installd 2>/dev/null || true"
        rssh "/bin/cp -f /var/lib/dpkg/status /var/lib/dpkg/status.bak_appsync 2>/dev/null || true"
        register_native_appsync_dpkg "/var/lib/dpkg/status" "/var/lib/dpkg/info"
        rssh "killall -9 installd 2>/dev/null || true; sync"
        echo "[OK] Native AppSync v2 active! Re-open Cydia and install Veteris directly."
    fi
    exit 0
fi

if [ "${MODE}" = "check-video" ]; then
    if ! grep -q 'rd=md0' <<<"${BOOTARGS}"; then
        echo "[FAIL] Boot SSH Ramdisk first (./ios6-6plus.sh ramdisk)." >&2
        exit 1
    fi
    echo "=== [VIDEO DIAG] Mounting ${DATA_B} (/mnt2) & reading H.264 / VTD / DCIM logs ==="
    rssh "
/sbin/umount /mnt2 2>/dev/null || true
/bin/mkdir -p /mnt2
/sbin/fsck_hfs -fy ${DATA_R} >/dev/null 2>&1 || true
/sbin/mount_hfs ${DATA_B} /mnt2
echo '=== 1. skeuse_vtd.trying ==='
/bin/ls -la /mnt2/mobile/Library/Caches/skeuse_vtd.trying 2>/dev/null || echo '(none)'
echo '=== 2. skeuse_vtd.log ==='
/usr/bin/tail -n 40 /mnt2/mobile/Library/Logs/skeuse_vtd.log 2>/dev/null || echo '(no vtd log)'
echo '=== 3. skeuse_h264enc.log ==='
/usr/bin/tail -n 40 /mnt2/tmp/skeuse_h264enc.log 2>/dev/null || echo '(no enc log)'
echo '=== 4. skeuse_h264dec.log ==='
/usr/bin/tail -n 40 /mnt2/tmp/skeuse_h264dec.log 2>/dev/null || echo '(no dec log)'
echo '=== 5. Latest DCIM files ==='
/bin/ls -lht /mnt2/mobile/Media/DCIM/100APPLE/ 2>/dev/null | /usr/bin/head -n 10 || true
echo '=== 6. skeuse_msd.log ([h6isp] camera events) ==='
/usr/bin/grep -E '\[h6isp\]|h264|video|err=|FAIL' /mnt2/mobile/Library/Logs/skeuse_msd.log 2>/dev/null | /usr/bin/tail -n 50 || echo '(no h6isp log)'
echo '=== 7. Latest mediaserverd/vtd/Camera crash logs ==='
/bin/ls -lt /mnt2/logs/CrashReporter/ /mnt2/mobile/Library/Logs/CrashReporter/ 2>/dev/null | /usr/bin/grep -iE 'media|vtd|cam|photo|video' | /usr/bin/head -n 10 || echo '(none)'
/sbin/umount /mnt2
"
    exit 0
fi

if [ "${MODE}" = "fix-video" ]; then
    AVCAP_PATH="/System/Library/Frameworks/MediaToolbox.framework/N56/AVCaptureSession.plist"
    TMP_VID="$(mktemp -d)"
    trap 'rm -rf "${TMP_VID:-}"' EXIT

    if grep -q 'rd=md0' <<<"${BOOTARGS}"; then
        echo "=== [RAMDISK MODE] Patching N56 AVCaptureSession.plist (strip H4ISP EIS & HDR) ==="
        rssh "set -e; /sbin/umount /mnt2 2>/dev/null || true; /sbin/umount /mnt1 2>/dev/null || true; /bin/mkdir -p /mnt1 /mnt2; /sbin/fsck_hfs -fy ${SYS_R}; /sbin/fsck_hfs -fy ${DATA_R} || true; /sbin/mount_hfs ${SYS_B} /mnt1; /sbin/mount_hfs ${DATA_B} /mnt2"
        rssh "/bin/cat /mnt1${AVCAP_PATH}" > "${TMP_VID}/in.plist"
        REMOTE_DST="/mnt1${AVCAP_PATH}"
    else
        echo "=== [LIVE MODE] Patching N56 AVCaptureSession.plist (strip H4ISP EIS & HDR) ==="
        rssh "/bin/cat ${AVCAP_PATH}" > "${TMP_VID}/in.plist"
        REMOTE_DST="${AVCAP_PATH}"
    fi

    python3 - "${TMP_VID}/in.plist" "${TMP_VID}/out.plist" <<'PY'
import pathlib, plistlib, sys

d = plistlib.loads(pathlib.Path(sys.argv[1]).read_bytes())
changed = []

def strip_hdr_and_eis(obj, path=""):
    if isinstance(obj, dict):
        for k in list(obj.keys()):
            if k in ("HDR", "hdrSupported", "stabilizationSupported"):
                if obj[k] is not False:
                    changed.append(f"{path}.{k}: {obj[k]} -> False")
                obj[k] = False
            elif k == "SupportedStabilizationMethod":
                changed.append(f"del {path}.{k} (was {obj[k]})")
                del obj[k]
            else:
                strip_hdr_and_eis(obj[k], f"{path}.{k}")
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            strip_hdr_and_eis(item, f"{path}[{i}]")

strip_hdr_and_eis(d)
pathlib.Path(sys.argv[2]).write_bytes(plistlib.dumps(d, fmt=plistlib.FMT_BINARY))
print(f"  [OK] Patched AVCaptureSession.plist ({len(changed)} changes):")
for c in changed:
    print(f"    - {c}")
PY

    cat "${TMP_VID}/out.plist" | rssh "/bin/cat > '${REMOTE_DST}.new' && /bin/chmod 644 '${REMOTE_DST}.new' && /usr/sbin/chown 0:0 '${REMOTE_DST}.new' && /bin/mv -f '${REMOTE_DST}.new' '${REMOTE_DST}'"
    if grep -q 'rd=md0' <<<"${BOOTARGS}"; then
        rssh "/bin/rm -f /mnt2/mobile/Library/Caches/skeuse_vtd.trying 2>/dev/null || true; /bin/sync; /sbin/umount /mnt2; /sbin/umount /mnt1; /bin/sync"
        echo ""
        echo "=============================================================================="
        echo " [OK] Video recording EIS/HDR fix applied cleanly!"
        echo " Enter DFU and boot: ./ios6-6plus.sh boot"
        echo "=============================================================================="
    else
        rssh "/bin/rm -f /private/var/mobile/Library/Caches/skeuse_vtd.trying 2>/dev/null || true; killall -9 mediaserverd 2>/dev/null || true; sync"
        echo "[OK] Video recording fix applied & mediaserverd restarted!"
    fi
    exit 0
fi

if ! grep -q 'rd=md0' <<<"${BOOTARGS}"; then
    echo "[FAIL] Device is NOT booted into SSH Ramdisk (rd=md0 missing). Boot SSH Ramdisk first: ./ios6-6plus.sh ramdisk" >&2
    exit 1
fi

echo ""
echo "=== [1/3] Running fsck_hfs -fy & mounting ${SYS_B} (/mnt1) and ${DATA_B} (/mnt2) ==="
rssh "set -e
/sbin/umount /mnt2 2>/dev/null || true
/sbin/umount /mnt1 2>/dev/null || true
/bin/mkdir -p /mnt1 /mnt2
/sbin/fsck_hfs -fy ${SYS_R}
/sbin/fsck_hfs -fy ${DATA_R} || true
/sbin/mount_hfs ${SYS_B} /mnt1
/sbin/mount_hfs ${DATA_B} /mnt2"

echo ""
echo "=== [2/3] Inspecting Cydia changes, MobileSubstrate, installd & latest Crash Logs ==="
rssh '
echo "--- A. MobileSubstrate DynamicLibraries ---"
/bin/ls -la /mnt1/Library/MobileSubstrate/DynamicLibraries/ 2>/dev/null || true

echo ""
echo "--- B. CydiaSubstrate / MobileSubstrate binaries ---"
/bin/ls -la /mnt1/Library/Frameworks/CydiaSubstrate.framework/ /mnt1/Library/Frameworks/CydiaSubstrate.framework/Libraries/ /mnt1/Library/MobileSubstrate/ 2>/dev/null || true

echo ""
echo "--- C. installd & stashing check ---"
/bin/ls -la /mnt1/usr/libexec/installd /mnt1/usr/lib/libA5sInstall.dylib 2>/dev/null || true
/bin/ls -la /mnt2/stash 2>/dev/null || echo "(no /var/stash)"

echo ""
echo "--- D. 15 most recently modified Cydia package lists ---"
/bin/ls -lt /mnt2/lib/dpkg/info/*.list 2>/dev/null | head -n 15 || true

echo ""
echo "--- E. Latest Crash Logs (/var/mobile & /var/logs) ---"
/bin/ls -lt /mnt2/mobile/Library/Logs/CrashReporter/ /mnt2/logs/CrashReporter/ 2>/dev/null | head -n 15 || true

echo ""
echo "--- F. Stash & /Applications & /Library/Themes ---"
/bin/ls -la /mnt2/db/stash /mnt1/Library/Themes 2>/dev/null || true
/bin/ls -ld /mnt1/Applications /mnt1/Library/Wallpaper /mnt1/Library/Ringtones 2>/dev/null || true

echo ""
echo "--- G. /Library/LaunchDaemons ---"
/bin/ls -la /mnt1/Library/LaunchDaemons/ 2>/dev/null || true

echo ""
echo "--- H. skeuse_tweaks.log (last 60 lines) ---"
/usr/bin/tail -n 60 /mnt2/mobile/Library/Logs/skeuse_tweaks.log 2>/dev/null || echo "(no skeuse_tweaks.log)"

echo ""
echo "--- I. skeuse_sbstack.log & skeuse_bbstack.log (last 30 lines) ---"
/usr/bin/tail -n 30 /mnt2/mobile/Library/Logs/skeuse_sbstack.log 2>/dev/null || true
/usr/bin/tail -n 30 /mnt2/mobile/Library/Logs/skeuse_bbstack.log 2>/dev/null || true
'

if [ "${MODE}" = "inspect" ]; then
    echo ""
    echo "=== [3/3] Unmounting cleanly (inspect-only mode) ==="
    rssh "/bin/sync; /sbin/umount /mnt2; /sbin/umount /mnt1; /bin/sync"
    echo "[DONE] Inspection finished."
    exit 0
fi

echo ""
echo "=== [3/3] Rescuing system (${MODE}) ==="
QDIR="/mnt2/tmp/quarantine_cydia_$(date +%Y%m%d_%H%M%S)"

if [ "${MODE}" = "fix-all" ]; then
    echo "  [*] Quarantining ALL non-stock dylibs in DynamicLibraries -> ${QDIR}"
    rssh "
/bin/mkdir -p ${QDIR}
for f in /mnt1/Library/MobileSubstrate/DynamicLibraries/*; do
    [ -e \"\$f\" ] || continue
    bn=\"\${f##*/}\"
    case \"\$bn\" in
        SkeuseFullScreen.*|SkeuseN56Enhancements.*|SkeuseTorchFix.*|skeuse_tweaks.*|MobileSafety.*|PreferenceLoader.*|libSkeuSE*|doublesix_*)
            echo \"  [KEEP] \$bn\"
            ;;
        *)
            echo \"  [QUARANTINE] \$bn\"
            /bin/mv -f \"\$f\" \"${QDIR}/\"
            ;;
    esac
done"
else
    echo "  [*] Quarantining AppSync dylibs/files -> ${QDIR}"
    rssh "
/bin/mkdir -p ${QDIR}
for f in /mnt1/Library/MobileSubstrate/DynamicLibraries/*[Aa][Pp][Pp][Ss][Yy][Nn][Cc]* /mnt1/Library/MobileSubstrate/DynamicLibraries/*[Ss][Yy][Nn][Cc]*; do
    [ -e \"\$f\" ] || continue
    echo \"  [QUARANTINE] \${f##*/}\"
    /bin/mv -f \"\$f\" \"${QDIR}/\"
done"
fi

# Only overwrite CydiaSubstrate if --restore-substrate was requested (preserves thin armv7s stock Substrate)
if [ "${RESTORE_SUBSTRATE}" -eq 1 ] && [ -f "${SUBSTRATE_DEB}" ]; then
    echo "  [*] Restoring Cydia Substrate 0.9.6301 binaries onto /mnt1..."
    TMP_SUB="$(mktemp -d)"
    trap 'rm -rf "${TMP_SUB}"' EXIT
    dpkg-deb -x "${SUBSTRATE_DEB}" "${TMP_SUB}"
    tar -C "${TMP_SUB}" -cf - \
        ./Library/Frameworks/CydiaSubstrate.framework \
        ./Library/MobileSubstrate/MobileSubstrate.dylib \
        ./usr/lib/libsubstrate.0.dylib \
        ./usr/lib/libsubstrate.dylib \
        ./usr/libexec/MSUnrestrictProcess \
        ./usr/libexec/substrate \
        | rssh "/usr/bin/tar -C /mnt1 -xpf -"
    echo "  [OK] Cydia Substrate 0.9.6301 restored."
fi

# Restore stock iOS 6.1.4 installd if overwritten (size != stock)
if [ -n "${STOCK_INSTALLD}" ] && [ -f "${STOCK_INSTALLD}" ]; then
    STOCK_SZ="$(stat -c %s "${STOCK_INSTALLD}")"
    CUR_SZ="$(rssh 'ls -l /mnt1/usr/libexec/installd | sed -E "s/[[:space:]]+/ /g" | cut -d" " -f5' | tr -d '\r')"
    if [ "${CUR_SZ}" != "${STOCK_SZ}" ]; then
        echo "  [*] /usr/libexec/installd modified (${CUR_SZ} B vs stock ${STOCK_SZ} B) -> restoring stock iOS 6.1.4 installd..."
        cat "${STOCK_INSTALLD}" | rssh "/bin/cat > /mnt1/usr/libexec/installd && /bin/chmod 755 /mnt1/usr/libexec/installd && /usr/sbin/chown 0:0 /mnt1/usr/libexec/installd"
        echo "  [OK] Stock installd restored (libA5sInstall.dylib already provides native AppSync)."
    else
        echo "  [OK] /usr/libexec/installd matches stock iOS 6.1.4 (${STOCK_SZ} B)."
    fi
fi

# Safely clean AppSync entry from dpkg/status on Linux host (never runs awk on ramdisk!)
rssh "/bin/cp -f /mnt2/lib/dpkg/status /mnt2/lib/dpkg/status.bak_rescue 2>/dev/null || true"
if rssh "[ -s /mnt2/lib/dpkg/status ] && /usr/bin/grep -qi 'appsync' /mnt2/lib/dpkg/status" 2>/dev/null; then
    filter_dpkg_status_host "/mnt2/lib/dpkg/status.bak_rescue" "/mnt2/lib/dpkg/status"
fi

rssh "
/bin/rm -f /mnt2/lib/dpkg/info/*appsync* /mnt2/tmp/skeuse_tweaks_loading.installd /mnt2/mobile/Library/Caches/com.apple.mobile.installation.plist /mnt2/mobile/Library/Caches/com.apple.LaunchServices-*.csstore 2>/dev/null || true
/bin/sync
/sbin/umount /mnt2
/sbin/umount /mnt1
/bin/sync
/sbin/fsck_hfs -n ${SYS_R} | /usr/bin/tail -n 3 || true
"

echo ""
echo "=============================================================================="
echo " [RESCUE COMPLETE] System repaired & unmounted cleanly!"
echo " Put iPhone 6 Plus into DFU mode and boot again:"
echo "   ./ios6-6plus.sh boot"
echo "=============================================================================="
