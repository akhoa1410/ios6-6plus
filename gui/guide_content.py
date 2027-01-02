"""gui/guide_content.py — Comprehensive bilingual (EN default / VI) 9-stage Beginner Guide."""
from __future__ import annotations

GUIDE_UI: dict[str, dict[str, str]] = {
    "en": {
        "win_title": "Beginner's Step-by-Step Guide — iOS 6.1.4 on iPhone 6 Plus",
        "win_subtitle": "Complete zero-to-SpringBoard walkthrough with exact clicks, expected outputs & troubleshooting",
        "step_counter": "Stage {cur} of {total}",
        "sec_summary": "Goal & Requirements",
        "sec_steps": "Exact Steps to Follow",
        "sec_expected": "Expected Result / Console Output",
        "sec_tips": "Common Mistakes & Safety Tips",
        "btn_prev": "Previous",
        "btn_next": "Next Stage",
        "btn_close": "Close",
        "btn_goto_tab": "Go to '{tab}' Tab",
        "btn_run_safe": "Run in Console",
    },
    "vi": {
        "win_title": "Hướng dẫn từng bước cho Người mới — iOS 6.1.4 trên iPhone 6 Plus",
        "win_subtitle": "Hướng dẫn cực chi tiết từ con số 0 đến màn hình chính iOS 6, kèm kết quả mong đợi & cách tránh lỗi",
        "step_counter": "Giai đoạn {cur} / {total}",
        "sec_summary": "Mục tiêu & Yêu cầu",
        "sec_steps": "Các bước thao tác chi tiết",
        "sec_expected": "Kết quả mong đợi trong Console",
        "sec_tips": "Lưu ý quan trọng & Lỗi người mới hay gặp",
        "btn_prev": "Bước trước",
        "btn_next": "Bước tiếp theo",
        "btn_close": "Đóng",
        "btn_goto_tab": "Mở mục '{tab}'",
        "btn_run_safe": "Chạy ngay ở Console",
    },
}


# Each stage has:
#   id, nav_label, title, badge_text, badge_kind (ok|info|warn|err),
#   summary, steps (list[str]), expected (str), tips (list[str]),
#   target_tab (page key in app stack), target_tab_key (i18n nav key),
#   optional safe_cmd + safe_btn_label (read-only / non-destructive helper only!)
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
            "steps": [
                "1. Confirm your phone is an iPhone 6 Plus (Model A1522 / A1524 / A1593 — internal board N56AP, Apple A8). Do NOT use this toolkit on iPhone 6s Plus (N66AP) or iPhone 6 (N61AP).",
                "2. Check free Linux disk space: you need at least 25 GB free on an ext4 partition (4 IPSWs ~8.3 GB + build workspace ~10 GB + 3 GB RootFS).",
                "3. Use a standard USB-A to Lightning cable plugged directly into a PC motherboard USB port (avoid USB-C to Lightning cables and unpowered hubs — they break checkm8 DFU timing).",
                "4. On the iPhone (while still on iOS 12 / iOS 10): back up all photos/data, then go to Settings → Apple ID → Find My → turn OFF Find My iPhone.",
                "5. Understand the 2 architectural trade-offs of A8 no-SEP: (a) Tethered boot — if the phone powers off or battery hits 0%, plug into Linux and click Boot (~20 seconds, zero data loss). (b) Cellular/SIM, Touch ID & Passcode are disabled (Wi-Fi, Bluetooth, Cameras, Video, GPU, Cydia, Games & OpenSSH all work).",
            ],
            "expected": (
                "Already built out/ on this PC?\n"
                "Check the 'Overview' tab:\n"
                "  • Bootchain: 8/8 IMG4    • RootFS: Ready (~3072 MiB)\n"
                "  • 10 N56AP Bins: 10/10   • Keys: 5/5 & IM4M OK\n"
                "If all are green, you can skip Stages 1–4 and jump straight to Stage 5 (DFU) or Stage 6 (Flash)!"
            ),
            "tips": [
                "On Linux Mint/Ubuntu, if the kernel module 'apple_mfi_fastcharge' is loaded, the Overview USB badge turns red. Click 'Unload fastcharge' before entering DFU.",
                "Every command in this app runs inside the bottom 'Console' tab. Whenever a command asks '[sudo] password for ...', click inside the Console, type your Linux password (characters stay invisible), and press Enter.",
            ],
            "target_tab": "dashboard",
            "target_tab_key": "nav_dashboard",
            "safe_cmd": "./ios6-6plus.sh status",
            "safe_btn": "Check Current Status",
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
            "steps": [
                "1. Open the 'Setup' tab in the left sidebar.",
                "2. Click 'Install Linux Packages (apt)' (Card 1). Enter your Linux sudo password in the bottom Console and wait until apt finishes.",
                "3. Click 'Run Setup (.venv + Repos + Tools)'. This automatically creates .venv (pyimg4, capstone, lief, keystone), clones DoubleSix / ios6-iphone5s / n0ir / Skeuse at verified commits, and links gaster, irecovery, img4, iBoot64Patcher, ldid, hfsplus, and vfdecrypt into work/tools_bin/.",
                "4. Click 'Refresh' in the top bar and confirm the Overview tab shows 'venv OK • Repos 4/4 • Tools 10/10'.",
            ],
            "expected": (
                "[OK] .venv ready (pyimg4, capstone, lief, keystone)\n"
                "[OK] 4/4 reference repositories pinned\n"
                "[OK] 10/10 tools linked in work/tools_bin/"
            ),
            "tips": [
                "If a single tool wasn't found during setup, click 'Re-link Tools (00_setup_missing_tools.sh)' after checking your internet connection.",
                "Never interrupt apt or git clone mid-way; if you did, just click the same button again — it safely resumes.",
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
            "steps": [
                "1. In the 'Setup' tab → Card 2 ('Official Apple IPSWs'), click 'Download & Verify All 4 IPSWs'.",
                "2. Wait for all 4 files to finish downloading into ipsw/:\n"
                "   • iPhone5,1_6.1.4_10B350_Restore.ipsw (~0.97 GB) — iOS 6.1.4 system & apps.\n"
                "   • iPhone_5.5_10.2.1_14D27_Restore.ipsw (~2.50 GB) — iPhone 6 Plus N56AP kernel, bootchain & firmware.\n"
                "   • iPodtouch_10.2.1_14D27_Restore.ipsw (~2.06 GB) — Apple A8 reference firmware.\n"
                "   • iPhoneSE_10.2.1_14D27_Restore.ipsw (~2.19 GB) — iOS 10.2.1 shared graphics/library reference.",
                "3. When done, all 4 badges in Card 2 will turn green with their exact GB sizes.",
            ],
            "expected": (
                "[OK] iPhone5,1_6.1.4_10B350_Restore.ipsw — SHA256 OK\n"
                "[OK] iPhone_5.5_10.2.1_14D27_Restore.ipsw — SHA256 OK\n"
                "[OK] iPodtouch_10.2.1_14D27_Restore.ipsw — SHA256 OK\n"
                "[OK] iPhoneSE_10.2.1_14D27_Restore.ipsw — SHA256 OK"
            ),
            "tips": [
                "Downloads support automatic resume: if your Wi-Fi drops, simply click 'Download & Verify All 4 IPSWs' again.",
                "Note: iPhone_5.5_10.2.1 IPSW contains both N56 (6 Plus) and N66/N66m (6s Plus). The extractor automatically rejects any N66/N66m file.",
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
            "steps": [
                "1. In the 'Setup' tab → Card 3, click 'Create boot/keys.env from Template'.",
                "2. Click 'Edit boot/keys.env' to open it in your text editor and paste the 5 hex values (no spaces, no quotes):\n"
                "   • IOS6_ROOTFS_KEY (72 hex chars — iPhone5,1 6.1.4 RootFS key)\n"
                "   • N56_IBSS_IV (32 hex) & N56_IBSS_KEY (64 hex — iPhone7,1 10.2.1 iBSS)\n"
                "   • N56_IBEC_IV (32 hex) & N56_IBEC_KEY (64 hex — iPhone7,1 10.2.1 iBEC)\n"
                "   Save and close the editor.",
                "3. For boot/IM4M.n56: if you already have a saved iPhone7,1 .shsh2 blob, pick it using the file chooser; otherwise leave it blank and simply click 'Generate / Fetch boot/IM4M.n56' to automatically fetch a valid ticket.",
                "4. Click 'Refresh' and verify the Overview badge says 'Keys 5/5 • IM4M OK'.",
            ],
            "expected": (
                "Overview status:\n"
                "  Decryption Keys & Ticket: Keys 5/5 • IM4M OK (Green)"
            ),
            "tips": [
                "boot/keys.env and boot/IM4M.n56 are listed in .gitignore so they stay strictly local on your machine.",
                "If Keys shows less than 5/5, re-check that there are no extra spaces or placeholder text like 'REPLACE_ME' left in boot/keys.env.",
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
            "steps": [
                "1. Open the 'Build' tab in the left sidebar.",
                "2. In Card 1 ('Full Build Pipelines'), click 'Build Bootchain + Ramdisk + Kernels + 10 Bins'. Wait ~3–5 minutes until it finishes with:\n"
                "   • 8/8 IMG4 files in out/boot/\n"
                "   • Kernel audit (minimal & full): 0 errors\n"
                "   • 10/10 N56AP binaries compiled & CodeDirectory verified (0 bad hashes).",
                "3. Next, click 'Build 3 GB RootFS (Cydia + OpenSSH, sudo)' and enter your sudo password in the Console. Wait ~5–8 minutes.",
                "4. The script automatically runs an 8-point independent audit (07_verify_rootfs.py) checking 0 N66/N61/A9 files, 11/11 4 KB DSC sites, board ID N56, 100% dylibs, and 208 plists — it must end with '0 errors'.",
                "5. Verify on the Overview tab: Bootchain = 8/8, RootFS = Ready (3072 MiB), Bins = 10/10.",
            ],
            "expected": (
                "=== Kernel Audit: minimal 0 errors, full 0 errors ===\n"
                "=== 10/10 N56AP binaries verified (0 bad CS hashes) ===\n"
                "=== RootFS Verification (8/8 checks): 0 errors ===\n"
                "Output: out/rootfs_n56.dmg (3072 MiB)"
            ),
            "tips": [
                "No internet during RootFS rebuild? Click 'Build RootFS Offline (--offline, sudo)' if Cydia/deb cache was downloaded previously.",
                "Card 2 lets advanced users rebuild a single phase (01..05 or 10 Bins) in seconds without redoing everything.",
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
            "steps": [
                "1. Plug the iPhone 6 Plus directly into your Linux PC using a USB-A to Lightning cable.",
                "2. Open the 'Boot & SSH' tab → Card 1 ('DFU Mode Countdown Helper').",
                "3. Click 'Start DFU Timer (20s)' and follow the blue progress bar:\n"
                "   • Seconds 10 → 0 (STEP 1): Press and HOLD BOTH the Power (side) button AND the Home button together. Even if the screen goes black around second 7–8, DO NOT release yet!",
                "   • Seconds 10 → 0 (STEP 2): Immediately RELEASE the Power button, while KEEPING the Home button held continuously until the timer reaches 0.",
                "4. Look at the iPhone screen: it MUST stay completely BLACK (no Apple logo, no 'Connect to iTunes' cable icon).",
                "5. Click 'Check DFU (irecovery -q)' to confirm Linux detects 'MODE: DFU' and 'CPID: 0x7000'.",
            ],
            "expected": (
                "CPID: 0x7000\n"
                "BDID: 0x04\n"
                "PRODUCT: iPhone7,1\n"
                "MODE: DFU"
            ),
            "tips": [
                "Saw the Apple logo? You held Power slightly too long — wait or just start the 10s+10s sequence again.",
                "Saw the 'Connect to iTunes' icon? That is Recovery Mode, not DFU — start the 10s+10s sequence again.",
                "If 'irecovery -q' prints nothing: unplug & replug the USB cable, and make sure 'apple_mfi_fastcharge' is unloaded (Overview → Unload fastcharge).",
            ],
            "target_tab": "boot",
            "target_tab_key": "nav_boot",
            "safe_cmd": "./work/tools_bin/irecovery -q",
            "safe_btn": "Check DFU Now (irecovery -q)",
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
            "steps": [
                "1. Put the iPhone 6 Plus into DFU Mode (Stage 5) and open the 'Flash' tab. Confirm the readiness badge is green.",
                "2. Click '1. Boot SSH Ramdisk (DFU)'. Wait ~20 seconds while gaster pwns DFU and sends iBSS, iBEC, DeviceTree, Ramdisk, and Kernel. Verbose white text will scroll on the iPhone screen until Ramdisk finishes booting.",
                "3. Click '2. Start usbmuxd (Tab 2)'. Switch to the 'usbmuxd' tab below if prompted for your sudo password, type it, and leave that tab running.",
                "4. Click '3. Start iproxy (Tab 3)'. The 'iproxy' tab opens port 2222 → 22 to the iPhone. Leave it running.",
                "5. Click '4. Flash to NAND (Erases Device)', confirm the dialog, then inside the 'Console' tab type the exact word:  FLASH-N56AP  and press Enter.",
                "6. IMPORTANT — If coming from iOS 12 (APFS) — 2-Pass Process:\n"
                "   • Pass 1 (~5 sec): Creates a clean GPT partition table (disk0s2 System + disk0s1 Data) and automatically REBOOTS the phone. This is normal!\n"
                "   • Re-enter DFU Mode (Stage 5) → click Step 1 ('Boot SSH Ramdisk') → click Step 3 ('Start iproxy') to refresh the tunnel → click Step 4 ('Flash to NAND') and type FLASH-N56AP again.\n"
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
                "When switching from Pass 1 reboot to Pass 2, always restart iproxy (Step 3) after the new Ramdisk finishes booting so the old USB socket is refreshed.",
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
            "steps": [
                "1. Put the iPhone 6 Plus into DFU Mode (Stage 5: 10s Power+Home → 10s Home).",
                "2. Open the 'Boot & SSH' tab (or 'Overview' tab) and click 'Boot iOS 6 — FULL (Daily)'. Keep partition layout on 'Auto'.",
                "3. Watch the Console: gaster pwns DFU (~3s) and sends iBSS, iBEC, DeviceTree, and Full Kernel (~15s). White verbose boot logs scroll on the iPhone, then the classic iOS 6 Lock Screen appears!",
                "4. On the iPhone:\n"
                "   • Connect to Wi-Fi in Settings → Wi-Fi.\n"
                "   • Open Settings → N56AP Display to customize 5.5\" scaling per app (all 3rd-party apps & Retina HD games default to Enlarged 5.5\" edge-to-edge @2x; Cydia & Veteris default to Full 5.5\").\n"
                "   • Open Cydia (wait a few seconds on first launch) and Veteris to install classic iOS 6 apps & games.",
                "5. To connect via SSH on live iOS 6: start Tab 2 ('usbmuxd --no-preflight') and Tab 3 ('iproxy'), then click 'SSH' in the top bar (default password: alpine, or passwordless after running Fix OpenSSH).",
            ],
            "expected": (
                "[OK] Device pwned via gaster\n"
                "[OK] Sent iBSS, iBEC (Clean GPT), DeviceTree, kernelcache.full\n"
                "[DONE] iPhone 6 Plus is booting into iOS 6.1.4!"
            ),
            "tips": [
                "When done using USB SSH, click 'Restore System usbmuxd' in Boot & SSH so standard Linux USB services return to normal.",
                "Need to charge overnight? Keep the battery above 5% or simply run a 20-second tethered boot whenever it powers off.",
                "Use 'Boot Minimal' ONLY for debugging if a tweak broke graphics/camera — for daily use always click 'Boot FULL'.",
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
            "steps": [
                "1. Open the 'Repair' tab. At the top, choose whether your iPhone is connected via USB (localhost via iproxy) or Wi-Fi (IP set in Boot & SSH).",
                "2. Updating UI / AppSync / Video (non-destructive):\n"
                "   • 'Deploy UI v3.4': pushes the latest 5.5\" scaler, Settings → N56AP Display, 60 FPS GL & 0 ms app delete.\n"
                "   • 'Install Native AppSync v2': installs native installd-only AppSync + Veteris shim (do NOT install external AppSync Unified from Cydia!).\n"
                "   • 'Fix Camera Video': repairs H.264 recording on Athena ISP.",
                "3. Fixing Cydia / Tweaks (WinterBoard, Activator, HTTPS repos):\n"
                "   • Click 'Fix Cydia' (Live/Ramdisk) or 'Fix Cydia from DFU (--dfu)' to deploy TRUE 4 KB skeuse_tweaks.dylib + BearSSL TLS 1.2 HTTPS + 90n56-apt anti-hang config.",
                "4. Fixing Live OpenSSH 6.7p1:\n"
                "   • Click 'Fix OpenSSH' or 'Fix OpenSSH from DFU (--dfu)' to enable UsePrivilegeSeparation no + ED25519 keys + auto-install your Linux SSH public key.",
                "5. EMERGENCY BLACK SCREEN / BOOTLOOP RESCUE (Zero Data Loss):\n"
                "   • Enter DFU → Boot SSH Ramdisk → start Tab 2 (usbmuxd) & Tab 3 (iproxy).\n"
                "   • Click 'Ramdisk Inspect (--inspect)' to see which tweak crashed in skeuse_tweaks.log.\n"
                "   • Click 'Rescue AppSync (--fix)' or 'Quarantine All 3rd-Party Tweaks (--fix-all)' — your bad tweaks are safely moved to a disabled folder, then re-enter DFU & Boot iOS 6!",
                "6. Returning to Stock iOS 12.5.8 anytime: put the iPhone into DFU or Recovery Mode and restore official iOS 12.5.8 via iTunes / Finder / idevicerestore.",
            ],
            "expected": (
                "Emergency rescue output:\n"
                "  [OK] fsck_hfs -fy passed\n"
                "  [OK] Quarantined incompatible tweak(s) safely\n"
                "  [DONE] Re-enter DFU and click Boot iOS 6!"
            ),
            "tips": [
                "NEVER install 'AppSync Unified' from Karen's repo on iOS 6.1.4 N56AP — it hooks MobileSubstrate and conflicts with the kernel. Always use our built-in Native AppSync v2.",
                "If a bug happens, click 'Collect Debug & 10 Crash Logs' to export full syslogs & crash reports into logs/.",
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
            "steps": [
                "1. Xác nhận đúng máy iPhone 6 Plus (Mã A1522 / A1524 / A1593 — bo mạch N56AP, chip Apple A8). TUYỆT ĐỐI KHÔNG dùng cho iPhone 6s Plus (N66AP) hay iPhone 6 thường (N61AP).",
                "2. Kiểm tra dung lượng ổ cứng Linux: cần ít nhất 25 GB trống trên phân vùng ext4 (4 file IPSW ~8.3 GB + thư mục build ~10 GB + ảnh RootFS 3 GB).",
                "3. Dùng cáp USB-A → Lightning cắm trực tiếp vào cổng USB trên máy tính (tránh cáp USB-C → Lightning và hub chia cổng vì dễ trượt nhịp checkm8 DFU).",
                "4. Trên iPhone (khi đang ở iOS 12 / iOS 10): sao lưu ảnh/dữ liệu quan trọng, sau đó vào Cài đặt → ID Apple → Tìm → TẮT 'Tìm iPhone' (Find My iPhone).",
                "5. Hiểu rõ 2 đặc điểm của A8 no-SEP: (a) Tethered boot — mỗi khi tắt hẳn nguồn hoặc hết sạch pin, chỉ cần cắm Linux bấm Boot (~20 giây, không mất dữ liệu). (b) SIM/Sóng di động, Touch ID & Mật khẩu khóa máy không hỗ trợ (Wi-Fi, Bluetooth, Camera trước/sau, Quay video, GPU, Cydia, Game 60 FPS & OpenSSH đều hoạt động đầy đủ).",
            ],
            "expected": (
                "Nếu máy Linux này đã build sẵn thư mục out/:\n"
                "Xem mục 'Tổng quan':\n"
                "  • Bootchain: 8/8 IMG4    • RootFS: Sẵn sàng (~3072 MiB)\n"
                "  • 10 Binary N56AP: 10/10 • Keys: 5/5 & IM4M OK\n"
                "Nếu tất cả đã xanh, bạn có thể bỏ qua Giai đoạn 1–4 và nhảy thẳng sang Giai đoạn 5 (Vào DFU) hoặc 6 (Flash)!"
            ),
            "tips": [
                "Trên Linux Mint/Ubuntu, nếu module nhân 'apple_mfi_fastcharge' đang chạy thì nhãn USB ở Tổng quan sẽ báo đỏ. Hãy bấm 'Gỡ fastcharge' trước khi vào DFU.",
                "Mọi lệnh đều chạy trong tab 'Console' phía dưới. Khi Console hỏi '[sudo] password for ...', hãy bấm chuột vào khung Console, gõ mật khẩu Linux (chữ sẽ ẩn) rồi bấm Enter.",
            ],
            "target_tab": "dashboard",
            "target_tab_key": "nav_dashboard",
            "safe_cmd": "./ios6-6plus.sh status",
            "safe_btn": "Kiểm tra trạng thái ngay",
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
            "steps": [
                "1. Mở mục 'Chuẩn bị' ở thanh bên trái.",
                "2. Bấm 'Cài gói Linux (apt)' (Khung 1). Gõ mật khẩu sudo trong Console phía dưới và đợi cài xong.",
                "3. Bấm 'Chạy Setup (.venv + Repos + Tools)'. Lệnh sẽ tự tạo .venv (pyimg4, capstone, lief, keystone), tải 4 repo (DoubleSix, ios6-iphone5s, n0ir, Skeuse) đúng commit và liên kết gaster, irecovery, img4, iBoot64Patcher, ldid, hfsplus, vfdecrypt vào work/tools_bin/.",
                "4. Bấm 'Quét lại' ở góc trên và kiểm tra ở 'Tổng quan' thấy: 'venv OK • Repos 4/4 • Tools 10/10'.",
            ],
            "expected": (
                "[OK] .venv sẵn sàng (pyimg4, capstone, lief, keystone)\n"
                "[OK] 4/4 repo tham chiếu đã khóa đúng commit\n"
                "[OK] 10/10 công cụ Linux đã liên kết vào work/tools_bin/"
            ),
            "tips": [
                "Nếu thiếu công cụ nào sau khi chạy setup, kiểm tra mạng rồi bấm 'Liên kết lại công cụ (00_setup_missing_tools.sh)'.",
                "Đừng tắt cửa sổ giữa chừng khi apt hoặc git đang chạy; nếu lỡ dừng, cứ bấm lại nút đó để chạy tiếp an toàn.",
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
            "steps": [
                "1. Ở mục 'Chuẩn bị' → Khung 2 ('4 file IPSW gốc Apple'), bấm 'Tải & xác minh SHA256 đủ 4 IPSW'.",
                "2. Đợi tải xong đủ 4 file vào thư mục ipsw/:\n"
                "   • iPhone5,1_6.1.4_10B350_Restore.ipsw (~0.97 GB) — Hệ thống & ứng dụng iOS 6.1.4.\n"
                "   • iPhone_5.5_10.2.1_14D27_Restore.ipsw (~2.50 GB) — Kernel, bootchain & firmware iPhone 6 Plus N56AP.\n"
                "   • iPodtouch_10.2.1_14D27_Restore.ipsw (~2.06 GB) — Tham chiếu chip Apple A8.\n"
                "   • iPhoneSE_10.2.1_14D27_Restore.ipsw (~2.19 GB) — Tham chiếu thư viện đồ họa 10.2.1.",
                "3. Khi xong, cả 4 nhãn ở Khung 2 sẽ chuyển sang màu xanh lá kèm dung lượng chính xác.",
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
            "steps": [
                "1. Ở mục 'Chuẩn bị' → Khung 3, bấm 'Tạo boot/keys.env từ mẫu'.",
                "2. Bấm 'Mở sửa boot/keys.env' rồi điền đủ 5 chuỗi hex (không khoảng trắng, không ngoặc kép):\n"
                "   • IOS6_ROOTFS_KEY (72 ký tự hex — khóa RootFS iPhone5,1 6.1.4)\n"
                "   • N56_IBSS_IV (32 hex) & N56_IBSS_KEY (64 hex — iBSS 10.2.1 của iPhone7,1)\n"
                "   • N56_IBEC_IV (32 hex) & N56_IBEC_KEY (64 hex — iBEC 10.2.1 của iPhone7,1)\n"
                "   Lưu file và đóng trình soạn thảo.",
                "3. Tạo boot/IM4M.n56: nếu có sẵn file .shsh2 của iPhone7,1 thì chọn ở ô chọn file; nếu không có cứ để trống và bấm 'Tạo / Lấy boot/IM4M.n56' để tự tải ticket hợp lệ.",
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
            "steps": [
                "1. Mở mục 'Build' ở thanh bên trái.",
                "2. Ở Khung 1 ('Build trọn gói'), bấm 'Build Bootchain + Ramdisk + Kernels + 10 Bins'. Đợi ~3–5 phút đến khi xong:\n"
                "   • Đủ 8/8 file IMG4 trong out/boot/\n"
                "   • Kiểm toán Kernel (minimal & full): 0 errors\n"
                "   • Đủ 10/10 binary N56AP (0 lỗi chữ ký CodeDirectory).",
                "3. Tiếp theo bấm 'Build RootFS 3 GB (Cydia + OpenSSH, sudo)' và nhập mật khẩu sudo trong Console. Đợi ~5–8 phút.",
                "4. Cuối quá trình, script tự chạy kiểm toán 8 hạng mục độc lập (07_verify_rootfs.py: 0 file N66/N61/A9, 11/11 vị trí 4 KB DSC, board N56, 100% dylib, 208 plists) — bắt buộc báo '0 errors'.",
                "5. Kiểm tra ở 'Tổng quan': Bootchain = 8/8, RootFS = Sẵn sàng (3072 MiB), Bins = 10/10.",
            ],
            "expected": (
                "=== Kiểm toán Kernel: minimal 0 errors, full 0 errors ===\n"
                "=== 10/10 binary N56AP đạt chuẩn (0 bad CS hashes) ===\n"
                "=== Kiểm toán RootFS (8/8 hạng mục): 0 errors ===\n"
                "Kết quả: out/rootfs_n56.dmg (3072 MiB)"
            ),
            "tips": [
                "Nếu build lại khi không có mạng, chọn 'Build RootFS Offline (--offline, sudo)' (yêu cầu đã từng tải cache Cydia trước đó).",
                "Khung 2 cho phép build hoặc kiểm toán riêng từng pha nhỏ (01..05 hoặc 10 Binary) chỉ trong vài chục giây.",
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
            "steps": [
                "1. Cắm iPhone 6 Plus trực tiếp vào máy tính Linux bằng cáp USB-A → Lightning.",
                "2. Mở mục 'Boot & SSH' → Khung 1 ('Bộ đếm giờ vào DFU').",
                "3. Bấm 'Bắt đầu đếm DFU (20s)' và làm theo thanh đếm ngược:\n"
                "   • 10 giây đầu (BƯỚC 1): Giữ CHẶT đồng thời cả nút NGUỒN (cạnh phải) + nút HOME. Dù màn hình tắt đen ở giây thứ 7–8 vẫn PHẢI GIỮ TIẾP đến hết 10 giây!",
                "   • 10 giây sau (BƯỚC 2): THẢ tay khỏi nút NGUỒN ngay lập tức, nhưng VẪN GIỮ CHẶT nút HOME liên tục cho đến khi đồng hồ về 0.",
                "4. Nhìn màn hình iPhone: màn hình PHẢI ĐEN HOÀN TOÀN (không hiện táo, không hiện hình dây cáp iTunes).",
                "5. Bấm 'Kiểm tra DFU (irecovery -q)' để xác nhận Linux báo 'MODE: DFU' và 'CPID: 0x7000'.",
            ],
            "expected": (
                "CPID: 0x7000\n"
                "BDID: 0x04\n"
                "PRODUCT: iPhone7,1\n"
                "MODE: DFU"
            ),
            "tips": [
                "Hiện logo quả Táo? Bạn giữ nút Nguồn hơi quá tay — chỉ cần làm lại nhịp 10s + 10s.",
                "Hiện hình dây cáp cắm iTunes? Đó là chế độ Recovery (không phải DFU) — làm lại nhịp 10s + 10s.",
                "Nếu 'irecovery -q' không ra gì: rút cáp cắm lại và kiểm tra đã 'Gỡ fastcharge' ở trang Tổng quan chưa.",
            ],
            "target_tab": "boot",
            "target_tab_key": "nav_boot",
            "safe_cmd": "./work/tools_bin/irecovery -q",
            "safe_btn": "Kiểm tra DFU ngay (irecovery -q)",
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
            "steps": [
                "1. Đưa iPhone 6 Plus vào DFU (Giai đoạn 5) rồi mở mục 'Flash'. Đảm bảo nhãn sẵn sàng có màu xanh lá.",
                "2. Bấm '1. Boot SSH Ramdisk (DFU)'. Đợi ~20 giây để gaster pwn DFU và nạp iBSS, iBEC, DeviceTree, Ramdisk, Kernel. Chữ trắng sẽ chạy trên màn hình iPhone cho tới khi Ramdisk khởi động xong.",
                "3. Bấm '2. Bật usbmuxd (Tab 2)'. Chuyển qua tab 'usbmuxd' phía dưới nếu có hỏi mật khẩu sudo, gõ mật khẩu rồi để tab đó chạy nền.",
                "4. Bấm '3. Bật iproxy (Tab 3)'. Tab 'iproxy' sẽ mở cổng 2222 → 22 kết nối tới iPhone. Để nguyên tab này chạy.",
                "5. Bấm '4. Flash xuống NAND (Xóa dữ liệu)', xác nhận hộp thoại, sau đó trong tab 'Console' gõ chính xác chữ:  FLASH-N56AP  rồi bấm Enter.",
                "6. LƯU Ý QUAN TRỌNG — Nếu máy đang từ iOS 12 (APFS) sẽ chạy 2 lượt:\n"
                "   • Lượt 1 (~5 giây): Tạo bảng phân vùng Clean GPT (disk0s2 System + disk0s1 Data) rồi máy TỰ REBOOT. Đây là bình thường, không phải lỗi!\n"
                "   • Đưa máy vào lại DFU (Giai đoạn 5) → bấm lại Bước 1 ('Boot SSH Ramdisk') → bấm lại Bước 3 ('Bật iproxy') để làm mới cầu nối → bấm Bước 4 ('Flash xuống NAND') và gõ lại FLASH-N56AP.\n"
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
                "Sau khi Lượt 1 tự reboot sang Lượt 2, nhớ bấm lại Bước 3 ('Bật iproxy') sau khi Ramdisk mới lên xong để làm mới kết nối USB.",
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
            "steps": [
                "1. Đưa iPhone 6 Plus vào DFU (Giai đoạn 5: 10s Nguồn+Home → 10s Home).",
                "2. Mở mục 'Boot & SSH' (hoặc 'Tổng quan') và bấm 'Boot iOS 6 — FULL (Hàng ngày)'. Giữ Layout phân vùng ở 'Tự động'.",
                "3. Theo dõi Console: gaster pwn DFU (~3s) rồi nạp iBSS, iBEC, DeviceTree và Kernel Full (~15s). Dòng chữ trắng chạy xong là màn hình khóa iOS 6 huyền thoại hiện ra!",
                "4. Trên iPhone:\n"
                "   • Vào Cài đặt → Wi-Fi để kết nối mạng.\n"
                "   • Vào Cài đặt → N56AP Display để tùy chỉnh tỷ lệ màn hình 5.5\" cho từng app (mọi app/game ngoài mặc định chạy Enlarged 5.5\" full viền sắc nét @2x; Cydia & Veteris chạy Full 5.5\").\n"
                "   • Mở Cydia (đợi vài giây ở lần mở đầu) và Veteris để tải app/game iOS 6.",
                "5. Kết nối SSH trên iOS 6 đang chạy: bật Tab 2 ('usbmuxd --no-preflight') và Tab 3 ('iproxy'), sau đó bấm nút 'SSH' trên thanh tiêu đề (mật khẩu mặc định: alpine, hoặc tự đăng nhập không cần mật khẩu sau khi chạy Fix OpenSSH).",
            ],
            "expected": (
                "[OK] Device pwned via gaster\n"
                "[OK] Đã nạp iBSS, iBEC (Clean GPT), DeviceTree, kernelcache.full\n"
                "[DONE] iPhone 6 Plus đang khởi động vào iOS 6.1.4!"
            ),
            "tips": [
                "Khi dùng xong SSH USB, bấm 'Khôi phục usbmuxd hệ thống' ở mục Boot & SSH để dịch vụ USB Linux trở về bình thường.",
                "Cố gắng đừng để máy sập nguồn cạn pin; nếu có tắt máy thì chỉ mất 20 giây để boot lại.",
                "Chỉ dùng 'Boot MINIMAL' khi cần gỡ lỗi phần cứng — dùng hàng ngày luôn chọn 'Boot FULL'.",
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
            "steps": [
                "1. Mở mục 'Bảo trì'. Ở trên cùng, chọn kênh kết nối USB (localhost qua iproxy) hoặc Wi-Fi (IP đã nhập ở Boot & SSH).",
                "2. Cập nhật Giao diện / AppSync / Camera Video (không mất dữ liệu):\n"
                "   • 'Cập nhật UI v3.4': nạp bản vá màn hình 5.5\", Settings → N56AP Display, 60 FPS GL & xóa app 0 ms.\n"
                "   • 'Cài Native AppSync v2': cài AppSync chuẩn chạy riêng trong installd + shim Veteris (KHÔNG cài AppSync Unified ngoài trên Cydia!).\n"
                "   • 'Vá quay video Camera': sửa lỗi quay video H.264.",
                "3. Sửa lỗi Cydia & Tweak (WinterBoard, Activator, nguồn HTTPS):\n"
                "   • Bấm 'Fix Cydia' (Live/Ramdisk) hoặc 'Fix Cydia từ DFU (--dfu)' để nạp skeuse_tweaks.dylib chuẩn 4 KB + BearSSL TLS 1.2 HTTPS + chống treo APT 90n56-apt.",
                "4. Sửa OpenSSH 6.7p1 trên Live iOS 6:\n"
                "   • Bấm 'Fix OpenSSH' hoặc 'Fix OpenSSH từ DFU (--dfu)' để bật UsePrivilegeSeparation no + khóa ED25519 + tự nạp public key máy Linux.",
                "5. CỨU HỘ KHẨN CẤP KHI MÀN HÌNH ĐEN / TREO TWEAK (Không mất dữ liệu):\n"
                "   • Vào DFU → Boot SSH Ramdisk → bật Tab 2 (usbmuxd) & Tab 3 (iproxy).\n"
                "   • Bấm 'Chẩn đoán Ramdisk (--inspect)' để xem đúng tweak nào gây crash trong skeuse_tweaks.log.\n"
                "   • Bấm 'Cứu AppSync (--fix)' hoặc 'Cách ly mọi tweak ngoài (--fix-all)' — các tweak lỗi được chuyển sang thư mục cách ly an toàn, sau đó vào lại DFU & Boot iOS 6 bình thường!",
                "6. Muốn quay về iOS 12.5.8 gốc bất cứ lúc nào: đưa iPhone vào DFU/Recovery rồi restore bản iOS 12.5.8 chính hãng bằng iTunes / Finder / idevicerestore.",
            ],
            "expected": (
                "Kết quả cứu hộ Ramdisk:\n"
                "  [OK] fsck_hfs -fy sạch lỗi\n"
                "  [OK] Đã cách ly an toàn các tweak xung đột\n"
                "  [DONE] Đưa máy vào DFU và bấm Boot iOS 6!"
            ),
            "tips": [
                "TUYỆT ĐỐI KHÔNG cài 'AppSync Unified' từ nguồn ngoài trên Cydia vì sẽ đụng MobileSubstrate — hãy luôn dùng Native AppSync v2 tích hợp sẵn.",
                "Khi gặp lỗi lạ, bấm 'Thu thập Debug & 10 Crash Logs' để gom toàn bộ nhật ký lỗi vào thư mục logs/.",
            ],
            "target_tab": "maint",
            "target_tab_key": "nav_maint",
        },
    ],
}
