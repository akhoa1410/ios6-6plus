"""gui/guide_content.py — Comprehensive bilingual (EN default / VI) 9-stage Beginner Guide
with verified one-click 'Run For Me' step actions."""
from __future__ import annotations

APT_INSTALL_CMD = (
    "sudo apt update && sudo apt install -y git python3 python3-venv python3-pil python3-numpy "
    "clang lld p7zip-full dmg2img hfsprogs libplist-utils zstd curl sshpass libimobiledevice-utils usbmuxd pv openssl"
)
UNLOAD_FASTCHARGE_CMD = "sudo modprobe -r apple_mfi_fastcharge && echo '[OK] apple_mfi_fastcharge unloaded'"

GUIDE_UI: dict[str, dict[str, str]] = {
    "en": {
        "win_title": "Beginner's Step-by-Step Guide — iOS 6.1.4 on iPhone 6 Plus",
        "win_subtitle": "Zero-to-SpringBoard walkthrough — read every detail and click any step to run it automatically in the Console",
        "step_counter": "Stage {cur} of {total}",
        "sec_summary": "Goal & Requirements",
        "sec_actions": "Run These Steps Automatically (Optional)",
        "sec_actions_desc": "Click any button in order to run the exact command in the main Console (or Tab 2/3) while keeping full sudo & safety prompts.",
        "sec_steps": "Exact Steps to Follow",
        "sec_expected": "Expected Result / Console Output",
        "sec_tips": "Common Mistakes & Safety Tips",
        "btn_prev": "Previous",
        "btn_next": "Next Stage",
        "btn_goto_tab": "Open '{tab}' Tab",
        "status_sent": "Running in main window: {label}",
        "status_dfu": "Started 20-second DFU countdown in 'Boot & SSH' — follow the bar now!",
        "status_opened": "Opened: {path}",
    },
    "vi": {
        "win_title": "Hướng dẫn từng bước cho Người mới — iOS 6.1.4 trên iPhone 6 Plus",
        "win_subtitle": "Hướng dẫn cực chi tiết từ đầu đến cuối — đọc kỹ và bấm chạy hộ trực tiếp từng bước ngay trong Console",
        "step_counter": "Giai đoạn {cur} / {total}",
        "sec_summary": "Mục tiêu & Yêu cầu",
        "sec_actions": "Chạy hộ từng bước ngay tại đây (Tùy chọn)",
        "sec_actions_desc": "Bấm lần lượt từng nút để tự chạy đúng lệnh trong Console chính (hoặc Tab 2/3), vẫn giữ nguyên hỏi mật khẩu sudo & xác nhận an toàn.",
        "sec_steps": "Các bước thao tác chi tiết",
        "sec_expected": "Kết quả mong đợi trong Console",
        "sec_tips": "Lưu ý quan trọng & Lỗi người mới hay gặp",
        "btn_prev": "Bước trước",
        "btn_next": "Bước tiếp theo",
        "btn_goto_tab": "Mở mục '{tab}'",
        "status_sent": "Đang chạy ở cửa sổ chính: {label}",
        "status_dfu": "Đã bật bộ đếm DFU 20 giây ở mục 'Boot & SSH' — giữ nút theo thanh đếm ngay!",
        "status_opened": "Đã mở: {path}",
    },
}


# Each stage has:
#   id, nav, title, badge, badge_kind (ok|info|warn|err),
#   summary, actions (list[dict]), steps (list[str]), expected (str), tips (list[str]),
#   target_tab, target_tab_key
GUIDE_STEPS: dict[str, list[dict]] = {
    "en": [
        {
            "id": "prep",
            "nav": "0. Before You Start",
            "title": "Stage 0 — Hardware Checklist & What to Know First",
            "badge": "Read First • 2 min",
            "badge_kind": "info",
            "summary": (
                "Verify your hardware, cable, and backup before touching the phone. "
                "This toolkit is strictly locked to iPhone 6 Plus (iPhone7,1 / N56AP) on Linux x86_64."
            ),
            "actions": [
                {
                    "label": "Check Workspace Status",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh status",
                    "style": "btn-primary",
                    "note": "Read-only check of IPSWs, keys, tools, and built files in Console.",
                },
                {
                    "label": "Unload apple_mfi_fastcharge",
                    "kind": "cmd",
                    "value": UNLOAD_FASTCHARGE_CMD,
                    "style": "action-btn",
                    "note": "Removes Linux fastcharge driver that can block checkm8 DFU (asks for sudo).",
                },
            ],
            "steps": [
                "1. Confirm your phone is an iPhone 6 Plus (Model A1522 / A1524 / A1593 — internal board N56AP, Apple A8). Do NOT use this toolkit on iPhone 6s Plus (N66AP) or iPhone 6 (N61AP).",
                "2. Check free Linux disk space: you need at least 25 GB free on an ext4 partition (4 IPSWs ~8.3 GB + build workspace ~10 GB + 3 GB RootFS).",
                "3. Use a standard USB-A to Lightning cable plugged directly into a PC motherboard USB port (avoid USB-C to Lightning cables and unpowered hubs — they break checkm8 DFU timing).",
                "4. On the iPhone (while still on iOS 12 / iOS 10): back up all photos/data, then go to Settings → Apple ID → Find My → turn OFF Find My iPhone.",
                "5. Understand the 2 architectural trade-offs of A8 no-SEP: (a) Tethered boot — if the phone powers off or battery hits 0%, plug into Linux and click Boot (~20 seconds, zero data loss). (b) Cellular/SIM, Touch ID & Passcode are disabled (Wi-Fi, Bluetooth, Cameras, Video, GPU, Cydia, Games & OpenSSH all work).",
            ],
            "expected": (
                "Already built out/ on this PC?\n"
                "Check the 'Overview' tab (or click 'Check Workspace Status' above):\n"
                "  • Bootchain: 8/8 IMG4    • RootFS: Ready (~3072 MiB)\n"
                "  • 10 N56AP Bins: 10/10   • Keys: 5/5 & IM4M OK\n"
                "If all are green, you can skip Stages 1–4 and jump straight to Stage 5 (DFU) or Stage 6 (Flash)!"
            ),
            "tips": [
                "On Linux Mint/Ubuntu, if the kernel module 'apple_mfi_fastcharge' is loaded, the Overview USB badge turns red. Click 'Unload apple_mfi_fastcharge' before entering DFU.",
                "Every command runs inside the bottom 'Console' tab. Whenever a command asks '[sudo] password for ...', click inside the Console, type your Linux password (characters stay invisible), and press Enter.",
            ],
            "target_tab": "dashboard",
            "target_tab_key": "nav_dashboard",
        },
        {
            "id": "env",
            "nav": "1. Linux Setup",
            "title": "Stage 1 — Install Linux Packages, .venv & Tools",
            "badge": "One-Time • 3–5 min",
            "badge_kind": "info",
            "summary": (
                "Prepare the Linux x86_64 host with all required compilers, HFS+ utilities, "
                "Python .venv, 4 pinned reference repositories, and DFU/IMG4 binaries."
            ),
            "actions": [
                {
                    "label": "1. Install Linux Packages (apt)",
                    "kind": "cmd",
                    "value": APT_INSTALL_CMD,
                    "style": "btn-primary",
                    "note": "Installs clang, lld, hfsprogs, dmg2img, usbmuxd, etc. (asks for sudo).",
                },
                {
                    "label": "2. Run Setup (.venv + Repos + Tools)",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh setup",
                    "style": "btn-success",
                    "note": "Creates .venv, clones 4 pinned reference repos, and links Linux tools.",
                },
                {
                    "label": "3. Re-link Tools (if needed)",
                    "kind": "cmd",
                    "value": "bash scripts/00_setup_missing_tools.sh",
                    "style": "action-btn",
                    "note": "Re-scans and symlinks gaster/irecovery/img4/ldid into work/tools_bin/.",
                },
            ],
            "steps": [
                "1. Click '1. Install Linux Packages (apt)' above. Enter your Linux sudo password in the bottom Console and wait until apt finishes.",
                "2. Click '2. Run Setup (.venv + Repos + Tools)'. This automatically creates .venv (pyimg4, capstone, lief, keystone), clones DoubleSix / ios6-iphone5s / n0ir / Skeuse at verified commits, and links gaster, irecovery, img4, iBoot64Patcher, ldid, hfsplus, and vfdecrypt into work/tools_bin/.",
                "3. Click 'Refresh' in the top bar and confirm the Overview tab shows 'venv OK • Repos 4/4 • Tools 10/10'.",
            ],
            "expected": (
                "[OK] .venv ready (pyimg4, capstone, lief, keystone)\n"
                "[OK] 4/4 reference repositories pinned\n"
                "[OK] 10/10 tools linked in work/tools_bin/"
            ),
            "tips": [
                "Wait for Step 1 (apt) to finish completely before clicking Step 2 (setup).",
                "If a single tool wasn't found during setup, click '3. Re-link Tools' after checking your internet connection.",
            ],
            "target_tab": "setup",
            "target_tab_key": "nav_setup",
        },
        {
            "id": "ipsw",
            "nav": "2. Download IPSWs",
            "title": "Stage 2 — Download & Verify All 4 Official Apple IPSWs",
            "badge": "One-Time • ~8.3 GB",
            "badge_kind": "info",
            "summary": (
                "Download the 4 unmodified official IPSW firmware packages directly from Apple's servers "
                "with automatic SHA256 integrity verification."
            ),
            "actions": [
                {
                    "label": "1. Download & Verify All 4 IPSWs",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh download-ipsw",
                    "style": "btn-primary",
                    "note": "Downloads ~8.3 GB from official Apple CDN with auto-resume & SHA256 check.",
                },
                {
                    "label": "Open ipsw/ Folder",
                    "kind": "open_path",
                    "value": "ipsw",
                    "style": "action-btn",
                    "note": "Opens ipsw/ directory in your file manager.",
                },
            ],
            "steps": [
                "1. Click '1. Download & Verify All 4 IPSWs' above (or in Setup → Card 2).",
                "2. Wait for all 4 files to finish downloading into ipsw/:\n"
                "   • iPhone5,1_6.1.4_10B350_Restore.ipsw (~0.97 GB) — iOS 6.1.4 system & apps.\n"
                "   • iPhone_5.5_10.2.1_14D27_Restore.ipsw (~2.50 GB) — iPhone 6 Plus N56AP kernel, bootchain & firmware.\n"
                "   • iPodtouch_10.2.1_14D27_Restore.ipsw (~2.06 GB) — Apple A8 reference firmware.\n"
                "   • iPhoneSE_10.2.1_14D27_Restore.ipsw (~2.19 GB) — iOS 10.2.1 shared graphics/library reference.",
                "3. When done, all 4 badges in Setup → Card 2 will turn green with their exact GB sizes.",
            ],
            "expected": (
                "[OK] iPhone5,1_6.1.4_10B350_Restore.ipsw — SHA256 OK\n"
                "[OK] iPhone_5.5_10.2.1_14D27_Restore.ipsw — SHA256 OK\n"
                "[OK] iPodtouch_10.2.1_14D27_Restore.ipsw — SHA256 OK\n"
                "[OK] iPhoneSE_10.2.1_14D27_Restore.ipsw — SHA256 OK"
            ),
            "tips": [
                "Downloads support automatic resume: if your Wi-Fi drops, simply click '1. Download & Verify All 4 IPSWs' again.",
                "iPhone_5.5_10.2.1 IPSW contains both N56 (6 Plus) and N66/N66m (6s Plus). The extractor automatically rejects any N66/N66m file.",
            ],
            "target_tab": "setup",
            "target_tab_key": "nav_setup",
        },
        {
            "id": "keys",
            "nav": "3. Keys & IM4M",
            "title": "Stage 3 — Configure 5 Decryption Keys & IM4M Ticket",
            "badge": "One-Time • 2 min",
            "badge_kind": "warn",
            "summary": (
                "Provide the 5 public firmware decryption keys for iOS 6.1.4 & 10.2.1 (N56AP) "
                "and generate the IMG4 manifest ticket boot/IM4M.n56."
            ),
            "actions": [
                {
                    "label": "1. Create boot/keys.env",
                    "kind": "create_keys",
                    "value": "",
                    "style": "action-btn",
                    "note": "Copies boot/keys.env.example to boot/keys.env if not already present.",
                },
                {
                    "label": "2. Edit boot/keys.env",
                    "kind": "open_path",
                    "value": "boot/keys.env",
                    "style": "btn-primary",
                    "note": "Opens boot/keys.env in your text editor so you can paste the 5 hex values.",
                },
                {
                    "label": "3. Fetch boot/IM4M.n56",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh fetch-im4m",
                    "style": "btn-success",
                    "note": "Automatically fetches a valid N56AP ticket and writes boot/IM4M.n56.",
                },
            ],
            "steps": [
                "1. Click '1. Create boot/keys.env' above.",
                "2. Click '2. Edit boot/keys.env' and paste the 5 hex values (no spaces, no quotes):\n"
                "   • IOS6_ROOTFS_KEY (72 hex chars — iPhone5,1 6.1.4 RootFS key)\n"
                "   • N56_IBSS_IV (32 hex) & N56_IBSS_KEY (64 hex — iPhone7,1 10.2.1 iBSS)\n"
                "   • N56_IBEC_IV (32 hex) & N56_IBEC_KEY (64 hex — iPhone7,1 10.2.1 iBEC)\n"
                "   Save and close the editor.",
                "3. Click '3. Fetch boot/IM4M.n56' to fetch a ticket automatically (or use the .shsh2 file chooser in the 'Setup' tab if you have your own iPhone7,1 .shsh2 file).",
                "4. Click 'Refresh' and verify the Overview badge says 'Keys 5/5 • IM4M OK'.",
            ],
            "expected": (
                "Overview status:\n"
                "  Decryption Keys & Ticket: Keys 5/5 • IM4M OK (Green)"
            ),
            "tips": [
                "boot/keys.env and boot/IM4M.n56 are listed in .gitignore so they stay strictly local on your machine.",
                "If Keys shows less than 5/5, re-check that there are no extra spaces or placeholder text left in boot/keys.env.",
            ],
            "target_tab": "setup",
            "target_tab_key": "nav_setup",
        },
        {
            "id": "build",
            "nav": "4. Build System",
            "title": "Stage 4 — Build Bootchain, 4 KB Kernels & 3 GB RootFS",
            "badge": "One-Time • 8–12 min",
            "badge_kind": "info",
            "summary": (
                "Compile and assemble all 8 IMG4 boot files, 10 native N56AP Mach-O binaries, "
                "and the complete 3 GB hybrid iOS 6.1.4 + N56AP RootFS image with 0 audit errors."
            ),
            "actions": [
                {
                    "label": "1. Build Boot + Kernels + 10 Bins",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh build-boot",
                    "style": "btn-primary",
                    "note": "Runs phases 01–05 & compiles 10 N56AP Mach-O binaries (~3–5 min, 0 errors).",
                },
                {
                    "label": "2. Build 3 GB RootFS (sudo)",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh build-rootfs",
                    "style": "btn-success",
                    "note": "Builds out/rootfs_n56.dmg with Cydia, OpenSSH & 5.5\" UI (~5–8 min, asks sudo).",
                },
                {
                    "label": "3. Audit RootFS (8 checks, sudo)",
                    "kind": "cmd",
                    "value": "sudo ./.venv/bin/python3 scripts/07_verify_rootfs.py",
                    "style": "action-btn",
                    "note": "Optional independent 8-point verification of out/rootfs_n56.dmg.",
                },
            ],
            "steps": [
                "1. Click '1. Build Boot + Kernels + 10 Bins' above and wait ~3–5 minutes until it finishes with:\n"
                "   • 8/8 IMG4 files in out/boot/\n"
                "   • Kernel audit (minimal & full): 0 errors\n"
                "   • 10/10 N56AP binaries compiled & CodeDirectory verified (0 bad hashes).",
                "2. Once Step 1 finishes cleanly, click '2. Build 3 GB RootFS (sudo)' and enter your sudo password in the Console. Wait ~5–8 minutes.",
                "3. The build ends with an automatic 8-point audit (0 N66/N61/A9 files, 11/11 4 KB DSC sites, board ID N56, 100% dylibs, 208 plists) — it must report '0 errors'.",
                "4. Verify on the Overview tab: Bootchain = 8/8, RootFS = Ready (3072 MiB), Bins = 10/10.",
            ],
            "expected": (
                "=== Kernel Audit: minimal 0 errors, full 0 errors ===\n"
                "=== 10/10 N56AP binaries verified (0 bad CS hashes) ===\n"
                "=== RootFS Verification (8/8 checks): 0 errors ===\n"
                "Output: out/rootfs_n56.dmg (3072 MiB)"
            ),
            "tips": [
                "Wait for Step 1 to completely finish before starting Step 2.",
                "Need an offline RootFS rebuild later? Use 'Build RootFS Offline (--offline, sudo)' in the 'Build' tab.",
            ],
            "target_tab": "build",
            "target_tab_key": "nav_build",
        },
        {
            "id": "dfu",
            "nav": "5. Enter DFU Mode",
            "title": "Stage 5 — How to Enter DFU Mode on iPhone 6 Plus (10s + 10s)",
            "badge": "Core Skill • 20 sec",
            "badge_kind": "ok",
            "summary": (
                "DFU (Device Firmware Upgrade) mode is required before every Ramdisk boot, Flash, and Tethered Boot. "
                "Master this 20-second button sequence once — you will use it every time the phone restarts."
            ),
            "actions": [
                {
                    "label": "1. Start 20s DFU Timer",
                    "kind": "dfu_timer",
                    "value": "",
                    "style": "btn-primary",
                    "note": "Jumps to 'Boot & SSH' and starts the live 10s + 10s DFU countdown immediately.",
                },
                {
                    "label": "2. Check DFU (irecovery -q)",
                    "kind": "cmd",
                    "value": "./work/tools_bin/irecovery -q",
                    "style": "btn-success",
                    "note": "Verifies Linux sees CPID: 0x7000 and MODE: DFU.",
                },
                {
                    "label": "Unload fastcharge",
                    "kind": "cmd",
                    "value": UNLOAD_FASTCHARGE_CMD,
                    "style": "action-btn",
                    "note": "Run if irecovery -q prints nothing due to Linux fastcharge conflict.",
                },
            ],
            "steps": [
                "1. Plug the iPhone 6 Plus directly into your Linux PC using a USB-A to Lightning cable.",
                "2. Place your fingers on the Power (side) and Home buttons, then click '1. Start 20s DFU Timer' above and follow the blue countdown bar:\n"
                "   • Seconds 10 → 0 (STEP 1): Press and HOLD BOTH Power + Home together. Even if the screen goes black around second 7–8, DO NOT release yet!",
                "   • Seconds 10 → 0 (STEP 2): Immediately RELEASE Power, while KEEPING Home held continuously until the timer reaches 0.",
                "3. Look at the iPhone screen: it MUST stay completely BLACK (no Apple logo, no 'Connect to iTunes' cable icon).",
                "4. Click '2. Check DFU (irecovery -q)' above to confirm Linux detects 'MODE: DFU' and 'CPID: 0x7000'.",
            ],
            "expected": (
                "CPID: 0x7000\n"
                "BDID: 0x04\n"
                "PRODUCT: iPhone7,1\n"
                "MODE: DFU"
            ),
            "tips": [
                "Saw the Apple logo? You held Power slightly too long — start the 10s+10s sequence again.",
                "Saw the 'Connect to iTunes' icon? That is Recovery Mode, not DFU — start the 10s+10s sequence again.",
                "If 'irecovery -q' prints nothing: unplug & replug the USB cable and click 'Unload fastcharge'.",
            ],
            "target_tab": "boot",
            "target_tab_key": "nav_boot",
        },
        {
            "id": "flash",
            "nav": "6. Flash to NAND",
            "title": "Stage 6 — Flash iOS 6.1.4 to Internal NAND (Guided 4 Steps)",
            "badge": "Erases Device • 6–8 min",
            "badge_kind": "err",
            "summary": (
                "Write the 3 GB iOS 6.1.4 RootFS to internal NAND using the built-in 3-tab Console. "
                "If your iPhone is currently on iOS 12 (APFS), flashing safely runs in 2 automatic passes."
            ),
            "actions": [
                {
                    "label": "1. Boot SSH Ramdisk (DFU)",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh ramdisk",
                    "style": "btn-primary",
                    "note": "Pwns DFU and boots the N56AP SSH Ramdisk into RAM (~20s).",
                },
                {
                    "label": "2. Start usbmuxd (Tab 2)",
                    "kind": "usbmuxd",
                    "value": "",
                    "style": "action-btn",
                    "note": "Starts 'usbmuxd -f -v --no-preflight' inside Tab 2 (asks sudo in Tab 2).",
                },
                {
                    "label": "3. Start iproxy (Tab 3)",
                    "kind": "iproxy",
                    "value": "",
                    "style": "action-btn",
                    "note": "Starts 'iproxy 2222 22' inside Tab 3 to bridge USB SSH.",
                },
                {
                    "label": "4. Flash to NAND (Erases Device)",
                    "kind": "flash_confirm",
                    "value": "",
                    "style": "btn-danger",
                    "note": "Asks YES/NO confirmation first, then runs ./ios6-6plus.sh flash (requires typing FLASH-N56AP).",
                },
            ],
            "steps": [
                "1. Put the iPhone 6 Plus into DFU Mode first (Stage 5), then click '1. Boot SSH Ramdisk (DFU)' above. Wait ~20s until verbose white text stops scrolling on the iPhone screen.",
                "2. Click '2. Start usbmuxd (Tab 2)'. Enter your sudo password inside the 'usbmuxd' tab if prompted, and leave it running.",
                "3. Click '3. Start iproxy (Tab 3)'. The 'iproxy' tab opens port 2222 → 22 to the iPhone. Leave it running.",
                "4. Click '4. Flash to NAND (Erases Device)', confirm the dialog, then inside the 'Console' tab type the exact word:  FLASH-N56AP  and press Enter.",
                "5. IMPORTANT — If coming from iOS 12 (APFS) — 2-Pass Process:\n"
                "   • Pass 1 (~5 sec): Creates a clean GPT partition table (disk0s2 System + disk0s1 Data) and automatically REBOOTS the phone. This is normal!\n"
                "   • Re-enter DFU Mode (Stage 5) → click '1. Boot SSH Ramdisk' → click '3. Start iproxy' to refresh the USB tunnel → click '4. Flash to NAND' and type FLASH-N56AP again.\n"
                "   • Pass 2 (~5–7 min): Streams 3 GB RootFS, repacks onto Apple-native HFSX (4096-byte NAND blocks), runs clean fsck_hfs -n, and saves active_layout=gpt.",
            ],
            "expected": (
                "Pass 1 (from iOS 12 APFS):\n"
                "  [OK] Clean GPT written -> rebooting. Re-enter DFU + Ramdisk for Pass 2!\n"
                "Pass 2 (Final):\n"
                "  [OK] Apple-native HFSX System repacked & fsck_hfs -n PASSED\n"
                "  [DONE] Flash complete! Enter DFU and Boot iOS 6."
            ),
            "tips": [
                "NEVER unplug the USB cable during Pass 2 while RootFS is streaming or repacking.",
                "After Pass 1 auto-reboots into Pass 2, ALWAYS click '3. Start iproxy (Tab 3)' again once the new Ramdisk finishes booting.",
                "The confirmation word 'FLASH-N56AP' is case-sensitive (all uppercase).",
            ],
            "target_tab": "flash",
            "target_tab_key": "nav_flash",
        },
        {
            "id": "boot",
            "nav": "7. Boot & Daily Use",
            "title": "Stage 7 — First Boot, Daily Tethered Boot & 5.5\" Setup",
            "badge": "Daily Use • ~20 sec",
            "badge_kind": "ok",
            "summary": (
                "Boot into iOS 6.1.4 SpringBoard! Repeat this quick 20-second boot whenever the phone powers off "
                "or restarts — all apps, tweaks, photos, and settings stay intact."
            ),
            "actions": [
                {
                    "label": "1. Boot iOS 6 — FULL",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh boot",
                    "style": "btn-primary",
                    "note": "Boots full iOS 6.1.4 (GPU, Wi-Fi, BT, Cameras, Video, Cydia, OpenSSH) from DFU.",
                },
                {
                    "label": "2. Start usbmuxd (Tab 2)",
                    "kind": "usbmuxd",
                    "value": "",
                    "style": "action-btn",
                    "note": "Needed only if you want USB SSH into live iOS 6.",
                },
                {
                    "label": "3. Start iproxy (Tab 3)",
                    "kind": "iproxy",
                    "value": "",
                    "style": "action-btn",
                    "note": "Opens localhost:2222 → iPhone port 22.",
                },
                {
                    "label": "4. Open USB SSH Shell",
                    "kind": "ssh_usb",
                    "value": "",
                    "style": "btn-success",
                    "note": "Connects root@localhost:2222 (default password: alpine, or passwordless via ED25519).",
                },
                {
                    "label": "Restore System usbmuxd",
                    "kind": "restore_usbmuxd",
                    "value": "",
                    "style": "action-btn",
                    "note": "Restores normal Linux usbmuxd service when done using USB SSH.",
                },
            ],
            "steps": [
                "1. Put the iPhone 6 Plus into DFU Mode (Stage 5: 10s Power+Home → 10s Home).",
                "2. Click '1. Boot iOS 6 — FULL' above. Watch the Console: gaster pwns DFU (~3s) and sends iBSS, iBEC, DeviceTree, and Full Kernel (~15s). White verbose text scrolls, then the classic iOS 6 Lock Screen appears!",
                "3. On the iPhone:\n"
                "   • Connect to Wi-Fi in Settings → Wi-Fi.\n"
                "   • Open Settings → N56AP Display to customize 5.5\" scaling per app (all 3rd-party apps & Retina HD games default to Enlarged 5.5\" edge-to-edge @2x; Cydia & Veteris default to Full 5.5\").\n"
                "   • Open Cydia (wait a few seconds on first launch) and Veteris to install classic iOS 6 apps & games.",
                "4. Optional SSH on live iOS 6: click Steps 2 → 3 → 4 above to open a root shell directly in the Console.",
            ],
            "expected": (
                "[OK] Device pwned via gaster\n"
                "[OK] Sent iBSS, iBEC (Clean GPT), DeviceTree, kernelcache.full\n"
                "[DONE] iPhone 6 Plus is booting into iOS 6.1.4!"
            ),
            "tips": [
                "When done using USB SSH, click 'Restore System usbmuxd' so normal Linux USB services resume.",
                "Use 'Boot Minimal' (in the 'Boot & SSH' tab) ONLY for hardware debugging — for daily use always click 'Boot iOS 6 — FULL'.",
            ],
            "target_tab": "boot",
            "target_tab_key": "nav_boot",
        },
        {
            "id": "rescue",
            "nav": "8. Tweaks & Rescue",
            "title": "Stage 8 — Maintenance, Cydia Tweaks & Emergency Rescue",
            "badge": "Non-Destructive",
            "badge_kind": "ok",
            "summary": (
                "Update 5.5\" UI, repair Cydia/HTTPS/OpenSSH without losing data, and recover from "
                "any incompatible Cydia tweak in 30 seconds without ever reflashing."
            ),
            "actions": [
                {
                    "label": "Deploy UI v3.7 (Live)",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh ui-fix",
                    "style": "btn-primary",
                    "note": "Updates 5.5\" scaler, Settings → N56AP Display, 60 FPS GL & 0 ms delete via USB SSH.",
                },
                {
                    "label": "Install Native AppSync v2",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh install-appsync",
                    "style": "btn-success",
                    "note": "Installs safe installd-only AppSync v2 + Veteris Cydia shim.",
                },
                {
                    "label": "Fix Cydia (from DFU)",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh fix-cydia --dfu",
                    "style": "btn-primary",
                    "note": "Put phone in DFU first: deploys TRUE 4 KB skeuse_tweaks + BearSSL HTTPS + APT tuning.",
                },
                {
                    "label": "Fix OpenSSH (from DFU)",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh fix-ssh --dfu",
                    "style": "btn-primary",
                    "note": "Put phone in DFU first: repairs OpenSSH 6.7p1 + installs your local SSH public key.",
                },
                {
                    "label": "Fix 122+ Root CAs (Live)",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh fix-certs",
                    "style": "btn-success",
                    "note": "Installs all 122+ modern Mozilla + Apple Root CAs into TrustStore.sqlite3 & fixes Keychains (64:0).",
                },
                {
                    "label": "Ramdisk Inspect",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh rescue --inspect",
                    "style": "action-btn",
                    "note": "With SSH Ramdisk + iproxy active: inspects tweaks, dpkg & skeuse_tweaks.log.",
                },
                {
                    "label": "Rescue AppSync (--fix)",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh rescue --fix",
                    "style": "action-btn",
                    "note": "With SSH Ramdisk + iproxy active: quarantines conflicting external AppSync.",
                },
                {
                    "label": "Collect Debug Logs",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh logs",
                    "style": "action-btn",
                    "note": "Pulls dmesg, syslog, processes & 10 latest crash logs into logs/.",
                },
            ],
            "steps": [
                "1. For Live USB updates ('Deploy UI v3.7', 'Install Native AppSync v2', 'Collect Debug Logs'): make sure iOS 6 is booted and Tab 2 (usbmuxd) + Tab 3 (iproxy) are running, then click the desired button above.",
                "2. For one-click DFU repairs ('Fix Cydia (from DFU)' or 'Fix OpenSSH (from DFU)'): simply put the iPhone into DFU Mode (Stage 5) and click the button — the script handles Ramdisk boot, fsck, repair, and unmount automatically.",
                "3. EMERGENCY BLACK SCREEN / BOOTLOOP RESCUE (Zero Data Loss):\n"
                "   • Enter DFU → Boot SSH Ramdisk → start Tab 2 (usbmuxd) & Tab 3 (iproxy).\n"
                "   • Click 'Ramdisk Inspect' to see which tweak crashed in skeuse_tweaks.log.\n"
                "   • Click 'Rescue AppSync (--fix)' (or 'Quarantine All 3rd-Party Tweaks' in the 'Repair' tab) — bad tweaks are moved safely without deleting apps or data, then re-enter DFU & Boot iOS 6!",
                "4. Returning to Stock iOS 12.5.8 anytime: put the iPhone into DFU or Recovery Mode and restore official iOS 12.5.8 via iTunes / Finder / idevicerestore.",
            ],
            "expected": (
                "Emergency rescue output:\n"
                "  [OK] fsck_hfs -fy passed\n"
                "  [OK] Quarantined incompatible tweak(s) safely\n"
                "  [DONE] Re-enter DFU and click Boot iOS 6!"
            ),
            "tips": [
                "NEVER install 'AppSync Unified' from Karen's repo on iOS 6.1.4 N56AP — it hooks MobileSubstrate and conflicts with the kernel. Always use our built-in Native AppSync v2.",
                "Need Wi-Fi target mode or '--fix-all' / '--revert'? Click 'Open Repair Tab' below for every advanced option.",
            ],
            "target_tab": "maint",
            "target_tab_key": "nav_maint",
        },
    ],
    "vi": [
        {
            "id": "prep",
            "nav": "0. Trước khi bắt đầu",
            "title": "Giai đoạn 0 — Kiểm tra Phần cứng & Những điều cần biết",
            "badge": "Đọc trước • 2 phút",
            "badge_kind": "info",
            "summary": (
                "Kiểm tra đúng máy, dây cáp và sao lưu dữ liệu trước khi thao tác. "
                "Bộ công cụ này khóa cứng chỉ dành cho iPhone 6 Plus (iPhone7,1 / N56AP) chạy trên Linux x86_64."
            ),
            "actions": [
                {
                    "label": "Kiểm tra trạng thái dự án",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh status",
                    "style": "btn-primary",
                    "note": "Kiểm tra chỉ-đọc IPSW, keys, công cụ và các file đã build trong Console.",
                },
                {
                    "label": "Gỡ apple_mfi_fastcharge",
                    "kind": "cmd",
                    "value": UNLOAD_FASTCHARGE_CMD,
                    "style": "action-btn",
                    "note": "Gỡ module sạc nhanh Linux gây xung đột checkm8 DFU (có hỏi mật khẩu sudo).",
                },
            ],
            "steps": [
                "1. Xác nhận đúng máy iPhone 6 Plus (Mã A1522 / A1524 / A1593 — bo mạch N56AP, chip Apple A8). TUYỆT ĐỐI KHÔNG dùng cho iPhone 6s Plus (N66AP) hay iPhone 6 thường (N61AP).",
                "2. Kiểm tra dung lượng ổ cứng Linux: cần ít nhất 25 GB trống trên phân vùng ext4 (4 file IPSW ~8.3 GB + thư mục build ~10 GB + ảnh RootFS 3 GB).",
                "3. Dùng cáp USB-A → Lightning cắm trực tiếp vào cổng USB trên máy tính (tránh cáp USB-C → Lightning và hub chia cổng vì dễ trượt nhịp checkm8 DFU).",
                "4. Trên iPhone (khi đang ở iOS 12 / iOS 10): sao lưu ảnh/dữ liệu quan trọng, sau đó vào Cài đặt → ID Apple → Tìm → TẮT 'Tìm iPhone' (Find My iPhone).",
                "5. Hiểu rõ 2 đặc điểm của A8 no-SEP: (a) Tethered boot — mỗi khi tắt hẳn nguồn hoặc hết sạch pin, chỉ cần cắm Linux bấm Boot (~20 giây, không mất dữ liệu). (b) SIM/Sóng di động, Touch ID & Mật khẩu khóa máy không hỗ trợ (Wi-Fi, Bluetooth, Camera trước/sau, Quay video, GPU, Cydia, Game 60 FPS & OpenSSH đều hoạt động đầy đủ).",
            ],
            "expected": (
                "Nếu máy Linux này đã build sẵn thư mục out/:\n"
                "Xem mục 'Tổng quan' (hoặc bấm 'Kiểm tra trạng thái dự án' ở trên):\n"
                "  • Bootchain: 8/8 IMG4    • RootFS: Sẵn sàng (~3072 MiB)\n"
                "  • 10 Binary N56AP: 10/10 • Keys: 5/5 & IM4M OK\n"
                "Nếu tất cả đã xanh, bạn có thể bỏ qua Giai đoạn 1–4 và nhảy thẳng sang Giai đoạn 5 (Vào DFU) hoặc 6 (Flash)!"
            ),
            "tips": [
                "Trên Linux Mint/Ubuntu, nếu module nhân 'apple_mfi_fastcharge' đang chạy thì nhãn USB ở Tổng quan sẽ báo đỏ. Hãy bấm 'Gỡ apple_mfi_fastcharge' trước khi vào DFU.",
                "Mọi lệnh đều chạy trong tab 'Console' phía dưới. Khi Console hỏi '[sudo] password for ...', hãy bấm chuột vào khung Console, gõ mật khẩu Linux (chữ sẽ ẩn) rồi bấm Enter.",
            ],
            "target_tab": "dashboard",
            "target_tab_key": "nav_dashboard",
        },
        {
            "id": "env",
            "nav": "1. Cài môi trường",
            "title": "Giai đoạn 1 — Cài gói Linux, Python .venv & Công cụ",
            "badge": "Làm 1 lần • 3–5 phút",
            "badge_kind": "info",
            "summary": (
                "Chuẩn bị máy Linux x86_64 với đầy đủ trình biên dịch, công cụ HFS+, "
                "môi trường Python .venv, 4 repo tham chiếu cố định và bộ binary DFU/IMG4."
            ),
            "actions": [
                {
                    "label": "1. Cài gói Linux (apt)",
                    "kind": "cmd",
                    "value": APT_INSTALL_CMD,
                    "style": "btn-primary",
                    "note": "Cài clang, lld, hfsprogs, dmg2img, usbmuxd... (có hỏi mật khẩu sudo).",
                },
                {
                    "label": "2. Chạy Setup (.venv + Repos + Tools)",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh setup",
                    "style": "btn-success",
                    "note": "Tạo .venv, clone 4 repo cố định commit và liên kết bộ công cụ Linux.",
                },
                {
                    "label": "3. Liên kết lại công cụ (nếu thiếu)",
                    "kind": "cmd",
                    "value": "bash scripts/00_setup_missing_tools.sh",
                    "style": "action-btn",
                    "note": "Quét và liên kết lại gaster/irecovery/img4/ldid vào work/tools_bin/.",
                },
            ],
            "steps": [
                "1. Bấm '1. Cài gói Linux (apt)' ở trên. Gõ mật khẩu sudo trong Console phía dưới và đợi cài xong hoàn toàn.",
                "2. Bấm '2. Chạy Setup (.venv + Repos + Tools)'. Lệnh sẽ tự tạo .venv (pyimg4, capstone, lief, keystone), tải 4 repo (DoubleSix, ios6-iphone5s, n0ir, Skeuse) đúng commit và liên kết gaster, irecovery, img4, iBoot64Patcher, ldid, hfsplus, vfdecrypt vào work/tools_bin/.",
                "3. Bấm 'Quét lại' ở góc trên và kiểm tra ở 'Tổng quan' thấy: 'venv OK • Repos 4/4 • Tools 10/10'.",
            ],
            "expected": (
                "[OK] .venv sẵn sàng (pyimg4, capstone, lief, keystone)\n"
                "[OK] 4/4 repo tham chiếu đã khóa đúng commit\n"
                "[OK] 10/10 công cụ Linux đã liên kết vào work/tools_bin/"
            ),
            "tips": [
                "Chờ Bước 1 (apt) chạy xong hoàn toàn rồi mới bấm Bước 2 (setup).",
                "Nếu thiếu công cụ nào sau khi chạy setup, kiểm tra mạng rồi bấm '3. Liên kết lại công cụ'.",
            ],
            "target_tab": "setup",
            "target_tab_key": "nav_setup",
        },
        {
            "id": "ipsw",
            "nav": "2. Tải 4 IPSW",
            "title": "Giai đoạn 2 — Tải & Xác minh SHA256 đủ 4 file IPSW Apple",
            "badge": "Làm 1 lần • ~8.3 GB",
            "badge_kind": "info",
            "summary": (
                "Tải trực tiếp 4 file firmware IPSW gốc từ máy chủ Apple và tự động kiểm tra mã băm SHA256 "
                "để đảm bảo không lỗi tệp."
            ),
            "actions": [
                {
                    "label": "1. Tải & kiểm tra SHA256 đủ 4 IPSW",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh download-ipsw",
                    "style": "btn-primary",
                    "note": "Tải ~8.3 GB trực tiếp từ máy chủ Apple, hỗ trợ tải nối tiếp & kiểm tra SHA256.",
                },
                {
                    "label": "Mở thư mục ipsw/",
                    "kind": "open_path",
                    "value": "ipsw",
                    "style": "action-btn",
                    "note": "Mở thư mục ipsw/ bằng trình quản lý tệp.",
                },
            ],
            "steps": [
                "1. Bấm '1. Tải & kiểm tra SHA256 đủ 4 IPSW' ở trên (hoặc ở Chuẩn bị → Khung 2).",
                "2. Đợi tải xong đủ 4 file vào thư mục ipsw/:\n"
                "   • iPhone5,1_6.1.4_10B350_Restore.ipsw (~0.97 GB) — Hệ thống & ứng dụng iOS 6.1.4.\n"
                "   • iPhone_5.5_10.2.1_14D27_Restore.ipsw (~2.50 GB) — Kernel, bootchain & firmware iPhone 6 Plus N56AP.\n"
                "   • iPodtouch_10.2.1_14D27_Restore.ipsw (~2.06 GB) — Tham chiếu chip Apple A8.\n"
                "   • iPhoneSE_10.2.1_14D27_Restore.ipsw (~2.19 GB) — Tham chiếu thư viện đồ họa 10.2.1.",
                "3. Khi xong, cả 4 nhãn ở Chuẩn bị → Khung 2 sẽ chuyển sang màu xanh lá kèm dung lượng chính xác.",
            ],
            "expected": (
                "[OK] iPhone5,1_6.1.4_10B350_Restore.ipsw — SHA256 OK\n"
                "[OK] iPhone_5.5_10.2.1_14D27_Restore.ipsw — SHA256 OK\n"
                "[OK] iPodtouch_10.2.1_14D27_Restore.ipsw — SHA256 OK\n"
                "[OK] iPhoneSE_10.2.1_14D27_Restore.ipsw — SHA256 OK"
            ),
            "tips": [
                "Quá trình tải hỗ trợ tải nối tiếp (resume): nếu rớt mạng, chỉ cần bấm lại nút tải là tiếp tục phần còn thiếu.",
                "IPSW 10.2.1 chứa chung cả N56 (6 Plus) và N66/N66m (6s Plus). Script trích xuất đã tự động chặn 100% file của N66/N66m.",
            ],
            "target_tab": "setup",
            "target_tab_key": "nav_setup",
        },
        {
            "id": "keys",
            "nav": "3. Keys & IM4M",
            "title": "Giai đoạn 3 — Điền 5 Khóa giải mã & Tạo Ticket IM4M",
            "badge": "Làm 1 lần • 2 phút",
            "badge_kind": "warn",
            "summary": (
                "Điền 5 khóa giải mã firmware công khai của iOS 6.1.4 & 10.2.1 (N56AP) "
                "và tạo ticket ký IMG4 boot/IM4M.n56."
            ),
            "actions": [
                {
                    "label": "1. Tạo boot/keys.env",
                    "kind": "create_keys",
                    "value": "",
                    "style": "action-btn",
                    "note": "Tạo boot/keys.env từ file mẫu boot/keys.env.example (nếu chưa có).",
                },
                {
                    "label": "2. Mở sửa boot/keys.env",
                    "kind": "open_path",
                    "value": "boot/keys.env",
                    "style": "btn-primary",
                    "note": "Mở boot/keys.env để dán đủ 5 chuỗi key hex.",
                },
                {
                    "label": "3. Tự tải boot/IM4M.n56",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh fetch-im4m",
                    "style": "btn-success",
                    "note": "Tự động lấy ticket N56AP hợp lệ và lưu vào boot/IM4M.n56.",
                },
            ],
            "steps": [
                "1. Bấm '1. Tạo boot/keys.env' ở trên.",
                "2. Bấm '2. Mở sửa boot/keys.env' rồi điền đủ 5 chuỗi hex (không khoảng trắng, không ngoặc kép):\n"
                "   • IOS6_ROOTFS_KEY (72 ký tự hex — khóa RootFS iPhone5,1 6.1.4)\n"
                "   • N56_IBSS_IV (32 hex) & N56_IBSS_KEY (64 hex — iBSS 10.2.1 của iPhone7,1)\n"
                "   • N56_IBEC_IV (32 hex) & N56_IBEC_KEY (64 hex — iBEC 10.2.1 của iPhone7,1)\n"
                "   Lưu file và đóng trình soạn thảo.",
                "3. Bấm '3. Tự tải boot/IM4M.n56' để tự lấy ticket (hoặc dùng ô chọn file .shsh2 ở mục 'Chuẩn bị' nếu bạn có sẵn file .shsh2 riêng).",
                "4. Bấm 'Quét lại' và kiểm tra ở 'Tổng quan' thấy 'Keys 5/5 • IM4M OK'.",
            ],
            "expected": (
                "Trạng thái ở Tổng quan:\n"
                "  Khóa giải mã & Ticket: Keys 5/5 • IM4M OK (Màu xanh)"
            ),
            "tips": [
                "boot/keys.env và boot/IM4M.n56 đã nằm trong .gitignore nên chỉ lưu nội bộ trên máy bạn.",
                "Nếu thấy Keys chưa đủ 5/5, hãy mở lại file kiểm tra xem còn sót dòng mẫu hoặc khoảng trắng thừa không.",
            ],
            "target_tab": "setup",
            "target_tab_key": "nav_setup",
        },
        {
            "id": "build",
            "nav": "4. Build Hệ thống",
            "title": "Giai đoạn 4 — Build Bootchain, Kernel 4 KB & RootFS 3 GB",
            "badge": "Làm 1 lần • 8–12 phút",
            "badge_kind": "info",
            "summary": (
                "Biên dịch và đóng gói đủ 8 file boot IMG4, 10 binary N56AP chuẩn 4 KB "
                "và ảnh hệ thống Hybrid iOS 6.1.4 RootFS 3 GB với kiểm toán 0 lỗi."
            ),
            "actions": [
                {
                    "label": "1. Build Boot + Kernels + 10 Bins",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh build-boot",
                    "style": "btn-primary",
                    "note": "Chạy pha 01–05 & biên dịch 10 binary N56AP (~3–5 phút, kiểm toán 0 lỗi).",
                },
                {
                    "label": "2. Build RootFS 3 GB (sudo)",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh build-rootfs",
                    "style": "btn-success",
                    "note": "Build out/rootfs_n56.dmg có sẵn Cydia, OpenSSH & UI 5.5\" (~5–8 phút, hỏi sudo).",
                },
                {
                    "label": "3. Kiểm toán RootFS (8 mục, sudo)",
                    "kind": "cmd",
                    "value": "sudo ./.venv/bin/python3 scripts/07_verify_rootfs.py",
                    "style": "action-btn",
                    "note": "Kiểm toán độc lập 8 hạng mục trên out/rootfs_n56.dmg.",
                },
            ],
            "steps": [
                "1. Bấm '1. Build Boot + Kernels + 10 Bins' ở trên và đợi ~3–5 phút đến khi xong:\n"
                "   • Đủ 8/8 file IMG4 trong out/boot/\n"
                "   • Kiểm toán Kernel (minimal & full): 0 errors\n"
                "   • Đủ 10/10 binary N56AP (0 lỗi chữ ký CodeDirectory).",
                "2. Sau khi Bước 1 chạy xong sạch lỗi, bấm '2. Build RootFS 3 GB (sudo)' và nhập mật khẩu sudo trong Console. Đợi ~5–8 phút.",
                "3. Cuối quá trình, script tự chạy kiểm toán 8 hạng mục (0 file N66/N61/A9, 11/11 vị trí 4 KB DSC, board N56, 100% dylib, 208 plists) — bắt buộc báo '0 errors'.",
                "4. Kiểm tra ở 'Tổng quan': Bootchain = 8/8, RootFS = Sẵn sàng (3072 MiB), Bins = 10/10.",
            ],
            "expected": (
                "=== Kiểm toán Kernel: minimal 0 errors, full 0 errors ===\n"
                "=== 10/10 binary N56AP đạt chuẩn (0 bad CS hashes) ===\n"
                "=== Kiểm toán RootFS (8/8 hạng mục): 0 errors ===\n"
                "Kết quả: out/rootfs_n56.dmg (3072 MiB)"
            ),
            "tips": [
                "Chờ Bước 1 hoàn tất hoàn toàn rồi mới bấm Bước 2.",
                "Muốn build lại RootFS không cần mạng sau này? Dùng nút 'Build RootFS Offline (--offline, sudo)' trong mục 'Build'.",
            ],
            "target_tab": "build",
            "target_tab_key": "nav_build",
        },
        {
            "id": "dfu",
            "nav": "5. Cách vào DFU",
            "title": "Giai đoạn 5 — Kỹ thuật vào DFU trên iPhone 6 Plus (10s + 10s)",
            "badge": "Kỹ năng cốt lõi • 20s",
            "badge_kind": "ok",
            "summary": (
                "Chế độ DFU là bắt buộc trước mỗi lần Boot Ramdisk, Flash NAND và Boot iOS 6 hàng ngày. "
                "Chỉ cần quen nhịp 10 giây + 10 giây này 1 lần là thao tác cực nhanh."
            ),
            "actions": [
                {
                    "label": "1. Bắt đầu đếm DFU 20s",
                    "kind": "dfu_timer",
                    "value": "",
                    "style": "btn-primary",
                    "note": "Chuyển sang mục 'Boot & SSH' và chạy ngay thanh đếm ngược 10s + 10s.",
                },
                {
                    "label": "2. Kiểm tra DFU (irecovery -q)",
                    "kind": "cmd",
                    "value": "./work/tools_bin/irecovery -q",
                    "style": "btn-success",
                    "note": "Xác nhận Linux nhận đúng CPID: 0x7000 và MODE: DFU.",
                },
                {
                    "label": "Gỡ fastcharge",
                    "kind": "cmd",
                    "value": UNLOAD_FASTCHARGE_CMD,
                    "style": "action-btn",
                    "note": "Chạy nếu irecovery -q không hiện gì do xung đột driver fastcharge.",
                },
            ],
            "steps": [
                "1. Cắm iPhone 6 Plus trực tiếp vào máy tính Linux bằng cáp USB-A → Lightning.",
                "2. Đặt sẵn ngón tay lên nút Nguồn (cạnh phải) và nút Home, sau đó bấm '1. Bắt đầu đếm DFU 20s' ở trên và làm theo thanh đếm:\n"
                "   • 10 giây đầu (BƯỚC 1): Giữ CHẶT đồng thời cả NGUỒN + HOME. Dù màn hình tắt đen ở giây thứ 7–8 vẫn PHẢI GIỮ TIẾP đến hết 10 giây!",
                "   • 10 giây sau (BƯỚC 2): THẢ tay khỏi nút NGUỒN ngay lập tức, nhưng VẪN GIỮ CHẶT nút HOME liên tục cho đến khi đồng hồ về 0.",
                "3. Nhìn màn hình iPhone: màn hình PHẢI ĐEN HOÀN TOÀN (không hiện táo, không hiện hình dây cáp iTunes).",
                "4. Bấm '2. Kiểm tra DFU (irecovery -q)' ở trên để xác nhận Linux báo 'MODE: DFU' và 'CPID: 0x7000'.",
            ],
            "expected": (
                "CPID: 0x7000\n"
                "BDID: 0x04\n"
                "PRODUCT: iPhone7,1\n"
                "MODE: DFU"
            ),
            "tips": [
                "Hiện logo quả Táo? Bạn giữ nút Nguồn hơi quá tay — làm lại nhịp 10s + 10s.",
                "Hiện hình dây cáp cắm iTunes? Đó là chế độ Recovery (không phải DFU) — làm lại nhịp 10s + 10s.",
                "Nếu 'irecovery -q' không ra gì: rút cáp cắm lại rồi bấm 'Gỡ fastcharge'.",
            ],
            "target_tab": "boot",
            "target_tab_key": "nav_boot",
        },
        {
            "id": "flash",
            "nav": "6. Flash NAND",
            "title": "Giai đoạn 6 — Flash iOS 6.1.4 xuống NAND (4 bước tuần tự)",
            "badge": "Xóa dữ liệu • 6–8 phút",
            "badge_kind": "err",
            "summary": (
                "Đổ ảnh hệ thống iOS 6.1.4 (3 GB) xuống bộ nhớ trong iPhone bằng 3 tab Terminal tích hợp. "
                "Nếu máy đang ở iOS 12 (APFS), quá trình tự chia thành 2 lượt rất an toàn."
            ),
            "actions": [
                {
                    "label": "1. Boot SSH Ramdisk (DFU)",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh ramdisk",
                    "style": "btn-primary",
                    "note": "Pwn DFU và nạp SSH Ramdisk N56AP vào RAM (~20 giây).",
                },
                {
                    "label": "2. Bật usbmuxd (Tab 2)",
                    "kind": "usbmuxd",
                    "value": "",
                    "style": "action-btn",
                    "note": "Chạy 'usbmuxd -f -v --no-preflight' trong Tab 2 (hỏi mật khẩu sudo ở Tab 2).",
                },
                {
                    "label": "3. Bật iproxy (Tab 3)",
                    "kind": "iproxy",
                    "value": "",
                    "style": "action-btn",
                    "note": "Chạy 'iproxy 2222 22' trong Tab 3 để mở cầu nối USB SSH.",
                },
                {
                    "label": "4. Flash xuống NAND (Xóa dữ liệu)",
                    "kind": "flash_confirm",
                    "value": "",
                    "style": "btn-danger",
                    "note": "Hiện hộp thoại xác nhận YES/NO trước, sau đó chạy ./ios6-6plus.sh flash (vẫn yêu cầu gõ FLASH-N56AP).",
                },
            ],
            "steps": [
                "1. Đưa iPhone 6 Plus vào DFU trước (Giai đoạn 5), rồi bấm '1. Boot SSH Ramdisk (DFU)' ở trên. Đợi ~20s cho tới khi chữ trắng trên màn hình iPhone ngừng chạy.",
                "2. Bấm '2. Bật usbmuxd (Tab 2)'. Nhập mật khẩu sudo trong tab 'usbmuxd' nếu được hỏi rồi để tab đó chạy nền.",
                "3. Bấm '3. Bật iproxy (Tab 3)'. Tab 'iproxy' sẽ mở cổng 2222 → 22 kết nối tới iPhone. Để nguyên tab này chạy.",
                "4. Bấm '4. Flash xuống NAND (Xóa dữ liệu)', xác nhận hộp thoại, sau đó trong tab 'Console' gõ chính xác chữ:  FLASH-N56AP  rồi bấm Enter.",
                "5. LƯU Ý QUAN TRỌNG — Nếu máy đang từ iOS 12 (APFS) sẽ chạy 2 lượt:\n"
                "   • Lượt 1 (~5 giây): Tạo bảng phân vùng Clean GPT (disk0s2 System + disk0s1 Data) rồi máy TỰ REBOOT. Đây là bình thường, không phải lỗi!\n"
                "   • Đưa máy vào lại DFU (Giai đoạn 5) → bấm lại '1. Boot SSH Ramdisk' → bấm lại '3. Bật iproxy' để làm mới cầu nối → bấm '4. Flash xuống NAND' và gõ lại FLASH-N56AP.\n"
                "   • Lượt 2 (~5–7 phút): Truyền 3 GB RootFS, đóng gói lại sang HFSX chuẩn Apple (block 4096 byte), chạy fsck_hfs -n sạch lỗi và tự lưu active_layout=gpt.",
            ],
            "expected": (
                "Lượt 1 (từ iOS 12 APFS):\n"
                "  [OK] Clean GPT written -> rebooting. Vào lại DFU + Ramdisk cho Lượt 2!\n"
                "Lượt 2 (Hoàn tất):\n"
                "  [OK] Đóng gói HFSX chuẩn Apple & fsck_hfs -n ĐẠT\n"
                "  [DONE] Flash xong! Hãy vào DFU và Boot iOS 6."
            ),
            "tips": [
                "TUYỆT ĐỐI KHÔNG rút cáp USB trong Lượt 2 khi đang đổ hoặc đóng gói RootFS.",
                "Sau khi Lượt 1 tự reboot sang Lượt 2, nhớ bấm lại '3. Bật iproxy (Tab 3)' sau khi Ramdisk mới lên xong.",
                "Chuỗi xác nhận 'FLASH-N56AP' phân biệt chữ HOA.",
            ],
            "target_tab": "flash",
            "target_tab_key": "nav_flash",
        },
        {
            "id": "boot",
            "nav": "7. Boot & Dùng máy",
            "title": "Giai đoạn 7 — Boot lần đầu, Boot hàng ngày & Thiết lập 5.5\"",
            "badge": "Hàng ngày • ~20 giây",
            "badge_kind": "ok",
            "summary": (
                "Khởi động vào màn hình chính iOS 6.1.4! Lặp lại thao tác 20 giây này mỗi khi máy tắt nguồn "
                "hoặc khởi động lại — toàn bộ ứng dụng, game, tweak và ảnh vẫn còn nguyên."
            ),
            "actions": [
                {
                    "label": "1. Boot iOS 6 — FULL",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh boot",
                    "style": "btn-primary",
                    "note": "Boot bản đầy đủ (GPU, Wi-Fi, BT, Camera, Video, Cydia, OpenSSH) từ DFU.",
                },
                {
                    "label": "2. Bật usbmuxd (Tab 2)",
                    "kind": "usbmuxd",
                    "value": "",
                    "style": "action-btn",
                    "note": "Chỉ cần khi muốn SSH qua cáp USB vào iOS 6 đang chạy.",
                },
                {
                    "label": "3. Bật iproxy (Tab 3)",
                    "kind": "iproxy",
                    "value": "",
                    "style": "action-btn",
                    "note": "Mở cầu nối localhost:2222 → cổng 22 của iPhone.",
                },
                {
                    "label": "4. Mở SSH USB",
                    "kind": "ssh_usb",
                    "value": "",
                    "style": "btn-success",
                    "note": "Mở root@localhost:2222 (mật khẩu mặc định: alpine, hoặc tự đăng nhập ED25519).",
                },
                {
                    "label": "Khôi phục usbmuxd hệ thống",
                    "kind": "restore_usbmuxd",
                    "value": "",
                    "style": "action-btn",
                    "note": "Trả lại dịch vụ usbmuxd bình thường của Linux sau khi dùng xong SSH USB.",
                },
            ],
            "steps": [
                "1. Đưa iPhone 6 Plus vào DFU (Giai đoạn 5: 10s Nguồn+Home → 10s Home).",
                "2. Bấm '1. Boot iOS 6 — FULL' ở trên. Theo dõi Console: gaster pwn DFU (~3s) rồi nạp iBSS, iBEC, DeviceTree và Kernel Full (~15s). Dòng chữ trắng chạy xong là màn hình khóa iOS 6 huyền thoại hiện ra!",
                "3. Trên iPhone:\n"
                "   • Vào Cài đặt → Wi-Fi để kết nối mạng.\n"
                "   • Vào Cài đặt → N56AP Display để tùy chỉnh tỷ lệ màn hình 5.5\" cho từng app (mọi app/game ngoài mặc định chạy Enlarged 5.5\" full viền sắc nét @2x; Cydia & Veteris chạy Full 5.5\").\n"
                "   • Mở Cydia (đợi vài giây ở lần mở đầu) và Veteris để tải app/game iOS 6.",
                "4. Nếu muốn vào SSH trên iOS 6 đang chạy: bấm lần lượt Bước 2 → Bước 3 → Bước 4 ở trên.",
            ],
            "expected": (
                "[OK] Device pwned via gaster\n"
                "[OK] Đã nạp iBSS, iBEC (Clean GPT), DeviceTree, kernelcache.full\n"
                "[DONE] iPhone 6 Plus đang khởi động vào iOS 6.1.4!"
            ),
            "tips": [
                "Khi dùng xong SSH USB, bấm 'Khôi phục usbmuxd hệ thống' để dịch vụ USB Linux trở về bình thường.",
                "Chỉ dùng 'Boot MINIMAL' (trong mục Boot & SSH) khi cần gỡ lỗi phần cứng — dùng hàng ngày luôn chọn 'Boot iOS 6 — FULL'.",
            ],
            "target_tab": "boot",
            "target_tab_key": "nav_boot",
        },
        {
            "id": "rescue",
            "nav": "8. Tweak & Cứu hộ",
            "title": "Giai đoạn 8 — Bảo trì, Tweak Cydia & Cứu hộ không mất dữ liệu",
            "badge": "Không mất dữ liệu",
            "badge_kind": "ok",
            "summary": (
                "Cập nhật giao diện 5.5\", sửa Cydia/HTTPS/OpenSSH không mất dữ liệu và cứu màn hình đen "
                "do cài nhầm tweak chỉ trong 30 giây mà không cần flash lại máy."
            ),
            "actions": [
                {
                    "label": "Cập nhật UI v3.7 (Live)",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh ui-fix",
                    "style": "btn-primary",
                    "note": "Cập nhật giao diện 5.5\", Settings → N56AP Display, 60 FPS GL & xóa app 0 ms qua USB SSH.",
                },
                {
                    "label": "Cài Native AppSync v2",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh install-appsync",
                    "style": "btn-success",
                    "note": "Cài Native AppSync v2 (riêng installd) + shim Veteris an toàn.",
                },
                {
                    "label": "Fix Cydia (từ DFU)",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh fix-cydia --dfu",
                    "style": "btn-primary",
                    "note": "Đưa máy vào DFU trước: tự cài skeuse_tweaks 4 KB + BearSSL HTTPS + 90n56-apt.",
                },
                {
                    "label": "Fix OpenSSH (từ DFU)",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh fix-ssh --dfu",
                    "style": "btn-primary",
                    "note": "Đưa máy vào DFU trước: sửa OpenSSH 6.7p1 + tự nạp SSH public key máy Linux.",
                },
                {
                    "label": "Cài 122+ Root CA (Live)",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh fix-certs",
                    "style": "btn-success",
                    "note": "Nạp đủ 122+ Root CA Mozilla + Apple vào TrustStore.sqlite3 & sửa quyền Keychains (64:0).",
                },
                {
                    "label": "Chẩn đoán Ramdisk",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh rescue --inspect",
                    "style": "action-btn",
                    "note": "Khi đang bật SSH Ramdisk + iproxy: kiểm tra tweaks, dpkg & skeuse_tweaks.log.",
                },
                {
                    "label": "Cứu AppSync (--fix)",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh rescue --fix",
                    "style": "action-btn",
                    "note": "Khi đang bật SSH Ramdisk + iproxy: cách ly AppSync Unified ngoài gây lỗi.",
                },
                {
                    "label": "Thu thập Debug Logs",
                    "kind": "cmd",
                    "value": "./ios6-6plus.sh logs",
                    "style": "action-btn",
                    "note": "Kéo dmesg, syslog, tiến trình & 10 file crash mới nhất vào thư mục logs/.",
                },
            ],
            "steps": [
                "1. Với các bản cập nhật Live USB ('Cập nhật UI v3.7', 'Cài Native AppSync v2', 'Thu thập Debug Logs'): đảm bảo iOS 6 đang mở và Tab 2 (usbmuxd) + Tab 3 (iproxy) đang chạy, rồi bấm nút tương ứng ở trên.",
                "2. Với bản sửa trọn gói từ DFU ('Fix Cydia (từ DFU)' hoặc 'Fix OpenSSH (từ DFU)'): chỉ cần đưa iPhone vào DFU (Giai đoạn 5) rồi bấm nút — script tự boot Ramdisk, fsck, vá file và tháo đĩa sạch sẽ.",
                "3. CỨU HỘ KHẨN CẤP KHI MÀN HÌNH ĐEN / TREO TWEAK (Không mất dữ liệu):\n"
                "   • Vào DFU → Boot SSH Ramdisk → bật Tab 2 (usbmuxd) & Tab 3 (iproxy).\n"
                "   • Bấm 'Chẩn đoán Ramdisk' để xem đúng tweak nào gây crash trong skeuse_tweaks.log.\n"
                "   • Bấm 'Cứu AppSync (--fix)' (hoặc 'Cách ly mọi tweak ngoài' trong mục 'Bảo trì') — các tweak lỗi được chuyển sang thư mục cách ly an toàn, sau đó vào lại DFU & Boot iOS 6 bình thường!",
                "4. Muốn quay về iOS 12.5.8 gốc bất cứ lúc nào: đưa iPhone vào DFU/Recovery rồi restore bản iOS 12.5.8 chính hãng bằng iTunes / Finder / idevicerestore.",
            ],
            "expected": (
                "Kết quả cứu hộ Ramdisk:\n"
                "  [OK] fsck_hfs -fy sạch lỗi\n"
                "  [OK] Đã cách ly an toàn các tweak xung đột\n"
                "  [DONE] Đưa máy vào DFU và bấm Boot iOS 6!"
            ),
            "tips": [
                "TUYỆT ĐỐI KHÔNG cài 'AppSync Unified' từ nguồn ngoài trên Cydia vì sẽ đụng MobileSubstrate — hãy luôn dùng Native AppSync v2 tích hợp sẵn.",
                "Cần chạy qua Wi-Fi hoặc các lệnh nâng cao ('--fix-all', '--revert')? Bấm 'Mở mục Bảo trì' ở góc dưới trái.",
            ],
            "target_tab": "maint",
            "target_tab_key": "nav_maint",
        },
    ],
}
