"""gui/i18n.py — Complete English (default) and Vietnamese localization for ios6-6plus GUI."""
from __future__ import annotations

STRINGS: dict[str, dict[str, str]] = {
    "en": {
        # Header & Sidebar
        "app_title": "ios6-6plus Toolkit",
        "app_subtitle": "iPhone 6 Plus (iPhone7,1 / N56AP) — iOS 6.1.4 • Apple A8 4 KB • no-SEP",
        "hdr_ssh": "SSH",
        "hdr_ssh_tip": "Open interactive root SSH shell (USB localhost:2222)",
        "hdr_guide": "Beginner Guide",
        "hdr_guide_tip": "Open step-by-step beginner walkthrough (zero to iOS 6 SpringBoard)",
        "hdr_refresh": "Refresh",
        "hdr_lang_tip": "Switch interface language (English / Tiếng Việt)",
        "hdr_usb_scan": "Scanning...",
        "hdr_usb_fastcharge": "Warning: fastcharge loaded",
        "hdr_usb_ready": "USB SSH :{port} Ready",
        "hdr_usb_mux": "usbmuxd --no-preflight",
        "hw_lock_title": "N56AP • A8 4 KB",
        "hw_lock_body": "iPhone7,1 • no-SEP",
        "nav_dashboard": "Overview",
        "nav_dashboard_sub": "Status & quick actions",
        "nav_boot": "Boot & SSH",
        "nav_boot_sub": "DFU timer, boot, USB & SSH",
        "nav_setup": "Setup",
        "nav_setup_sub": "Environment, 4 IPSWs, keys",
        "nav_build": "Build",
        "nav_build_sub": "Bootchain, kernel, RootFS",
        "nav_flash": "Flash",
        "nav_flash_sub": "Write 3 GB RootFS to NAND",
        "nav_maint": "Repair",
        "nav_maint_sub": "UI, Cydia, SSH, rescue & logs",
        "nav_credits": "Credits",
        "nav_credits_sub": "Author, AI help, upstream & license",

        # Terminal Dock
        "term_title": "Console (interactive sudo, SSH, FLASH-N56AP)",
        "term_stop": "Stop",
        "term_stop_tip": "Send Ctrl+C to active terminal tab",
        "term_clear": "Clear",
        "term_clear_tip": "Clear active terminal screen",
        "term_copy": "Copy",
        "term_copy_tip": "Copy selected text",
        "term_paste": "Paste",
        "term_paste_tip": "Paste from clipboard",
        "term_save": "Save",
        "term_save_tip": "Save terminal output into logs/",
        "term_reset": "Reset",
        "term_reset_tip": "Restart bash in active tab",
        "term_ext": "External",
        "term_ext_tip": "Open external system terminal in project directory",
        "term_tab_main": "Console",
        "term_tab_mux": "usbmuxd",
        "term_tab_iproxy": "iproxy",
        "toast_log_saved": "Saved console log to: {path}",
        "toast_log_err": "Failed to save log: {err}",

        # Page 1: Dashboard
        "p1_title": "Overview",
        "p1_sub": "Read-only workspace and USB status summary. New here? Open the Step-by-Step Beginner Guide.",
        "p1_guide_title": "New to iOS 6 on iPhone 6 Plus?",
        "p1_guide_desc": "Follow the built-in 9-stage interactive walkthrough covering setup, IPSWs, keys, building, DFU, 2-pass Flash, daily boot & emergency rescue.",
        "btn_open_guide_wizard": "Open Beginner Guide (Step-by-Step)",
        "p1_c1_title": "System & Workspace Status",
        "p1_c1_desc": "Live check of local build outputs, IPSWs, decryption keys, tools, and Linux USB services.",
        "row_boot": "Bootchain, Ramdisk & Kernels (out/boot/)",
        "row_rootfs": "Hybrid 3 GB HFSX RootFS (out/rootfs_n56.dmg)",
        "row_bins": "10 N56AP Mach-O Binaries (UI v3.7, 4 KB tweaks, BearSSL)",
        "row_ipsw": "4 Official Apple IPSW Files (ipsw/)",
        "row_keys": "Decryption Keys (boot/keys.env) & Ticket (boot/IM4M.n56)",
        "row_tools": "Python .venv, 4 Pinned Repos & 10 Linux Tools",
        "row_usb": "Linux USB Stack (usbmuxd / iproxy / fastcharge)",
        "badge_scanning": "Scanning...",
        "badge_boot_fmt": "{ok}/{total} IMG4 ({layout})",
        "badge_rootfs_ok": "Ready ({mib:.0f} MiB)",
        "badge_rootfs_no": "Not built",
        "badge_bins_fmt": "{ok}/{total} verified",
        "badge_ipsw_fmt": "{ok}/{total} complete",
        "badge_keys_fmt": "Keys {filled}/5 • IM4M {im4m}",
        "badge_tools_fmt": "venv {venv} • Repos {r}/{rt} • Tools {t}/{tt}",
        "st_ok": "OK",
        "st_missing": "Missing",
        "usb_fastcharge": "Conflict: apple_mfi_fastcharge loaded",
        "usb_ready": "usbmuxd --no-preflight + iproxy Ready",
        "usb_mux_only": "usbmuxd --no-preflight active (iproxy off)",
        "usb_default": "Default usbmuxd active (OK for boot)",
        "usb_off": "usbmuxd stopped",
        "p1_c2_title": "Daily Quick Actions",
        "p1_c2_desc": "Commands execute in the Main Console below with full interactive prompt support.",
        "btn_boot_full": "Boot iOS 6 (FULL)",
        "btn_boot_min": "Boot Minimal",
        "btn_open_ssh": "Open SSH Shell",
        "btn_check_dfu": "Check DFU (irecovery -q)",
        "btn_rm_fastcharge": "Unload fastcharge",
        "btn_cli_status": "Detailed CLI Status",
        "p1_c3_title": "Workspace Shortcuts",
        "p1_c3_desc": "Open project folders, guides, or create a desktop application launcher.",
        "btn_open_root": "Project Folder",
        "btn_open_logs": "Logs Folder",
        "btn_open_guide": "Desktop Guide (.txt)",
        "btn_make_shortcut": "Create Desktop Shortcut",
        "toast_shortcut_ok": "Desktop shortcut created: {path}",
        "toast_shortcut_err": "Could not create shortcut: {err}",
        "toast_no_desktop": "Desktop directory ~/Desktop not found.",

        # Page 2: Boot & SSH
        "p2_title": "Daily Tethered Boot & SSH",
        "p2_sub": "Tethered checkm8 boot after power-off (~20 s, preserves all data) and USB/Wi-Fi SSH controls.",
        "p2_c1_title": "1. DFU Mode Countdown Helper (10 s + 10 s)",
        "p2_c1_desc": "Connect iPhone 6 Plus via USB-A to Lightning directly to the PC, then start the timer.",
        "dfu_ready": "Ready to start DFU countdown",
        "dfu_stopped": "DFU timer stopped",
        "dfu_step1": "STEP 1 ({rem}s): Hold Power + Home together",
        "dfu_step2": "STEP 2 ({rem}s): Release Power — keep holding Home",
        "dfu_done": "Done! Screen should stay completely black — click Boot.",
        "btn_dfu_start": "Start DFU Timer (20s)",
        "btn_dfu_stop": "Stop",
        "p2_c2_title": "2. Tethered Boot (DFU → iOS 6.1.4 / SSH Ramdisk)",
        "p2_c2_desc": "FULL includes GPU, Wi-Fi, Bluetooth, Touch sleep/wake, Cameras, H.264, Cydia & OpenSSH.",
        "lbl_layout": "Partition layout:",
        "lay_auto": "Auto (work/flash_n56/active_layout)",
        "lay_gpt": "Clean GPT (rd=disk0s2)",
        "lay_lwvm": "LwVM iOS 10 (rd=disk0s1s1)",
        "btn_boot_full_long": "Boot iOS 6 — FULL (Daily)",
        "btn_boot_min_long": "Boot iOS 6 — MINIMAL (Rescue)",
        "btn_boot_ramdisk": "Boot SSH Ramdisk (RAM only)",
        "p2_c3_title": "3. USB Tunnel (Tabs 2 & 3) & SSH Connection",
        "p2_c3_desc": "Start usbmuxd and iproxy inside the built-in tabs below — no extra terminal windows needed.",
        "btn_start_mux": "Tab 2: Start usbmuxd --no-preflight",
        "btn_start_iproxy": "Tab 3: Start iproxy",
        "btn_stop_iproxy": "Stop iproxy",
        "btn_restore_mux": "Restore System usbmuxd",
        "lbl_usb_port": "USB iproxy port:",
        "lbl_wifi_ip": "iPhone Wi-Fi IP:",
        "ph_wifi_ip": "e.g. 192.168.1.50",
        "lbl_wifi_port": "Wi-Fi port:",
        "btn_ssh_usb": "Open USB SSH (localhost)",
        "btn_ssh_wifi": "Open Wi-Fi SSH",
        "toast_need_wifi_ip": "Enter the iPhone Wi-Fi IP first (Settings → Wi-Fi → i).",

        # Page 3: Setup & IPSW
        "p3_title": "Setup, IPSWs, Keys & IM4M",
        "p3_sub": "One-time Linux environment preparation. Skip this page if out/ artifacts are already built.",
        "p3_c1_title": "1. Linux Dependencies, .venv, 4 Reference Repos & Tools",
        "p3_c1_desc": "Installs required apt packages, creates .venv, clones pinned repos, and links Linux tools.",
        "btn_apt_deps": "Install Linux Packages (apt)",
        "btn_run_setup": "Run Setup (.venv + Repos + Tools)",
        "btn_link_tools": "Re-link Tools (00_setup_missing_tools.sh)",
        "p3_c2_title": "2. Official Apple IPSWs (4 Files, SHA256 Verified)",
        "p3_c2_desc": "Strict N56AP extraction only — N66/N66m (6s Plus) files are automatically blocked.",
        "ipsw_missing": "Not downloaded",
        "ipsw_partial": "Incomplete ({mb:.0f} MB)",
        "btn_dl_ipsw": "Download & Verify All 4 IPSWs",
        "btn_open_ipsw": "Open ipsw/ Folder",
        "p3_c3_title": "3. Decryption Keys (boot/keys.env) & Ticket (boot/IM4M.n56)",
        "p3_c3_desc": "Kept local and ignored by git. Provide an existing .shsh2 or leave empty to fetch automatically.",
        "btn_create_keys": "Create boot/keys.env from Template",
        "btn_edit_keys": "Edit boot/keys.env",
        "lbl_shsh_opt": "Optional .shsh2 file:",
        "shsh_dialog_title": "Select iPhone7,1 .shsh2 file (optional)",
        "btn_fetch_im4m": "Generate / Fetch boot/IM4M.n56",
        "toast_keys_exists": "boot/keys.env already exists.",
        "toast_keys_created": "Created boot/keys.env from boot/keys.env.example.",
        "toast_keys_no_example": "Template boot/keys.env.example not found.",
        "toast_path_missing": "Path does not exist yet: {path}",

        # Page 4: Build
        "p4_title": "Build Bootchain, Kernel & RootFS",
        "p4_sub": "Run full automated pipelines or execute individual phases for rapid iteration and auditing.",
        "p4_c1_title": "1. Full Build Pipelines (Recommended)",
        "p4_c1_desc": "Both kernel and RootFS audits enforce 0 errors before completing.",
        "btn_build_boot": "Build Bootchain + Ramdisk + Kernels + 10 Bins",
        "btn_build_rootfs": "Build 3 GB RootFS (Cydia + OpenSSH, sudo)",
        "btn_build_rootfs_off": "Build RootFS Offline (--offline, sudo)",
        "p4_c2_title": "2. Individual Bootchain, Kernel & Binary Phases",
        "p4_c2_desc": "Rebuild or re-audit a single component without re-running the entire pipeline.",
        "btn_s01": "01. Extract N56AP",
        "btn_s02": "02. Build Bootchain",
        "btn_s03": "03. Build Ramdisk",
        "btn_s04a": "04a. Diff A8 Kernels",
        "btn_s04m": "04. Patch Minimal Kernel",
        "btn_s04f": "04. Patch Full Kernel (+Cam)",
        "btn_s05": "05. Audit Kernels (0 errors)",
        "btn_bins": "Build & Verify 10 N56AP Bins",
        "p4_c3_title": "3. Independent 8-Point RootFS Verification",
        "p4_c3_desc": "Checks 0 N66/N61/A9 files, 11/11 4 KB DSC sites, N56 board IDs, 100% dylibs & 208 plists.",
        "btn_s07": "Run 07_verify_rootfs.py (sudo)",

        # Page 5: Flash
        "p5_title": "Flash iOS 6.1.4 to Internal NAND",
        "p5_sub": "Supports Clean GPT (from iOS 12 APFS, 2 passes) and LwVM (iOS 10) with Apple-native HFSX repack.",
        "p5_warn_title": "Safety Warning — Erases All Device Data",
        "p5_warn_desc": (
            "Flashing formats internal NAND and erases all data on the iPhone 6 Plus.\n"
            "• Turn OFF Find My iPhone and back up your data first.\n"
            "• From iOS 12 APFS: Pass 1 writes Clean GPT (~5 s) and reboots → re-enter DFU + Ramdisk → Pass 2 flashes 3 GB RootFS (~5–7 min).\n"
            "• In Step 4 you will still type 'FLASH-N56AP' inside the Main Console to confirm."
        ),
        "flash_ready_ok": "Ready: rootfs_n56.dmg ({mib:.0f} MiB) + 8/8 boot IMG4s",
        "flash_ready_no": "Incomplete build outputs — run Build first",
        "p5_steps_title": "Guided 4-Step Flash Workflow",
        "p5_steps_desc": "Put the device into DFU mode first, then click Steps 1 through 4 in order:",
        "btn_f1": "1. Boot SSH Ramdisk (DFU)",
        "btn_f2": "2. Start usbmuxd (Tab 2)",
        "btn_f3": "3. Start iproxy (Tab 3)",
        "btn_f4": "4. Flash to NAND (Erases Device)",
        "btn_f_fin": "Finalize Only (--finalize-only)",
        "btn_f_boot": "Boot iOS 6 After Flash",
        "dlg_flash_title": "Confirm NAND Flash on iPhone 6 Plus?",
        "dlg_flash_body": (
            "This will ERASE ALL DATA on internal NAND.\n"
            "Verify the device is booted into SSH Ramdisk and Tab 2 (usbmuxd) + Tab 3 (iproxy) are active.\n"
            "You will still confirm by typing 'FLASH-N56AP' in the Main Console."
        ),

        # Page 6: Maintenance & Rescue
        "p6_title": "Maintenance, Tweaks, SSH & Rescue",
        "p6_sub": "Non-destructive live and Ramdisk/DFU repair tools — preserves all apps and user data.",
        "p6_target_title": "Connection Target for Live Commands",
        "p6_target_desc": "Choose USB (localhost via iproxy) or Wi-Fi (using the IP set in Boot & SSH).",
        "rb_usb": "USB (localhost via iproxy)",
        "rb_wifi": "Wi-Fi (configured IP)",
        "p6_c1_title": "1. 5.5\" UI v3.7, Native AppSync v2 & Camera Video",
        "p6_c1_desc": "Retina @2x/@3x game & DarkSix icon scaler, 16:9 Wallpaper preview, Settings → N56AP Display, 60 FPS GL, 0 ms delete, H.264 video fix.",
        "btn_ui_live": "Deploy UI v3.7 (Live)",
        "btn_ui_rd": "Deploy UI v3.7 (Ramdisk)",
        "btn_appsync": "Install Native AppSync v2 + Veteris Shim",
        "btn_fix_vid": "Fix Camera Video (fix-video)",
        "btn_chk_vid": "Inspect Video Logs (Ramdisk)",
        "p6_c2_title": "2. Cydia & 4 KB Tweaks (WinterBoard, Activator, BearSSL HTTPS)",
        "p6_c2_desc": "Deploys TRUE 4 KB skeuse_tweaks.dylib (fixes MSHookFunction SIGBUS), BearSSL TLS 1.2 HTTPS, 90n56-apt & dead-repo cleanup.",
        "btn_cydia_live": "Fix Cydia (Live / Active Ramdisk)",
        "btn_cydia_dfu": "Fix Cydia from DFU (--dfu)",
        "btn_cydia_insp": "Inspect Cydia (--inspect)",
        "btn_cydia_rev": "Revert Stock Files (--revert)",
        "p6_c3_title": "3. OpenSSH 6.7p1 (Live iOS 6 ED25519 + UsePrivilegeSeparation no)",
        "p6_c3_desc": "Fixes immediate disconnect after port 22 accept and installs your local SSH public key.",
        "btn_ssh_fix": "Fix OpenSSH (Live / Active Ramdisk)",
        "btn_ssh_dfu": "Fix OpenSSH from DFU (--dfu)",
        "btn_ssh_insp": "Inspect OpenSSH (--inspect)",
        "p6_c3b_title": "4. Modern Root CA Certificates & Profile Installer (tlsroot Fix)",
        "p6_c3b_desc": "Installs all 122+ modern Mozilla + Apple Root CAs into TrustStore.sqlite3 and fixes /var/Keychains (64:0) & ConfigurationProfiles (501:501) so Safari profile/cert installs work.",
        "btn_certs_live": "Fix Root CAs & Profiles (Live / Ramdisk)",
        "btn_certs_dfu": "Fix Root CAs from DFU (--dfu)",
        "btn_certs_insp": "Inspect TrustStore (--inspect)",
        "p6_c4_title": "5. Ramdisk Rescue & Debug Logs",
        "p6_c4_desc": "Safe recovery from incompatible tweaks without reflashing, plus full crash/syslog export.",
        "btn_res_insp": "Ramdisk Inspect (--inspect)",
        "btn_res_fix": "Rescue AppSync (--fix)",
        "btn_res_all": "Quarantine All 3rd-Party Tweaks (--fix-all)",
        "btn_res_dpkg": "Restore dpkg/status (--restore-dpkg)",
        "btn_logs": "Collect Debug & 10 Crash Logs",
        "logs_recent": "Recent log folders: {items}",
        "logs_empty": "Recent log folders: (none)",

        # Page 7: Credits & About
        "p7_title": "Credits & About",
        "p7_sub": "Project ownership, honest acknowledgments, upstream research, open-source tooling & license.",
        "p7_c1_title": "1. Project Owner & Development Story",
        "p7_c1_body": (
            "Project Owner & Maintainer:  akhoa1410\n"
            "GitHub Repository:           https://github.com/akhoa1410/ios6-6plus\n"
            "Target Hardware:             iPhone 6 Plus (iPhone7,1 / N56AP) — Apple A8 T7000 • True 4 KB • no-SEP\n"
            "Host Platform:               Native Linux x86_64 (Linux Mint / Ubuntu, zero macOS/Xcode required)\n\n"
            "AI Engineering Assistance — Antigravity (Google DeepMind):\n"
            "Built, tested, and verified on a real physical iPhone 6 Plus by akhoa1410 with heavy assistance "
            "from Antigravity. Saying it straight: I'm broke as hell so I used Antigravity instead of buying a Mac "
            "or hiring help — and together we ported, debugged, audited (0 errors), and polished this entire "
            "native Linux toolkit from scratch."
        ),
        "p7_c2_title": "2. Upstream iOS 6 / Apple A8 Open-Source Projects",
        "p7_c2_body": (
            "• Skeuse (KiwiOnGit — github.com/KiwiOnGit/Skeuse)\n"
            "  Core iOS 6.1.4 on XNU 10.2.1 architecture, skeuse_mtlcd, skeuse_tlsd, 5.5\" @3x artwork/layout "
            "foundation, CA_DISABLE_DETACHED=1, hfsx, and skeuse_gpt.py.\n\n"
            "• DoubleSix (calvinkNT & Edqsws Linux port — github.com/Edqsws/DoubleSix)\n"
            "  Apple A8 (T7000) PowerVR GX6450 graphics stack, IMX237 Athena camera plugin, FFmpeg NEON H.264 "
            "decoder, doublesix_oscar (M8), doublesix_appport, and modal/splash/keyboard layout hooks.\n\n"
            "• n0ir (Dani-error — github.com/Dani-error/n0ir)\n"
            "  Apple A8 (n102ap) XNU 10.2.1 kernel & firmware reference, Darwin SDK headers, offline OpenSSH/OpenSSL "
            "vendor packages, and pure no-SEP workflow reference.\n\n"
            "• ios6-iphone5s (RosemGuy — github.com/RosemGuy/ios6-iphone5s)\n"
            "  Native Linux x86_64 workflow, cache_4k_5s.py 4 KB dyld_shared_cache restoration, libA5sLockbot, "
            "libA5sInstall base, and a5s_wifi_link.\n\n"
            "• Legacy-iOS-Kit (LukeZGD — github.com/LukeZGD/Legacy-iOS-Kit)\n"
            "  Prebuilt Linux x86_64 DFU, IMG4, iBoot, HFS+ and TSS binaries plus sshtars."
        ),
        "p7_c3_title": "3. Core Exploit, Cryptographic, Jailbreak & Linux Tooling",
        "p7_c3_body": (
            "• BootROM / IMG4 / Signing:  checkm8 (axi0mX), gaster (0x7ff), libirecovery / libimobiledevice / usbmuxd "
            "(libimobiledevice team), img4lib (xerub), img4tool (tihmstar), iBoot64Patcher v2 (LukeZGD), "
            "ldid (saurik / ProcursusTeam), KPlooshFinder (plooshi).\n"
            "• TLS & Jailbreak Ecosystem: BearSSL (Thomas Pornin — powering skeuse_tlsd & native 32-bit armv7s "
            "n56_apt_http HTTPS), Cydia & Cydia Substrate (Jay Freeman / saurik), OpenSSH (OpenBSD Project).\n"
            "• Native Linux Toolchain:    LLVM clang & ld64.lld, Python (pyimg4, Capstone, LIEF, Keystone, Pillow, "
            "PyGObject GTK3 + VTE 2.91), hfsprogs, dmg2img, p7zip, zstd, curl, sshpass.\n"
            "• Icon Attribution:          Classic iOS 6 (2012) logo fetched from Wikimedia Commons for visual recognition."
        ),
        "p7_c4_title": "4. Original N56AP Engineering in ios6-6plus & License",
        "p7_c4_body": (
            "What akhoa1410 + Antigravity built & fixed specifically for iPhone 6 Plus (N56AP):\n"
            "• Strict N56AP-only 4 KB pipeline (blocks N66/N66m/N61/A9), 05_audit_kernel_n56.py (0-error branch/ADRP/IMG4 "
            "auditor) & 07_verify_rootfs.py (8-point independent RootFS auditor).\n"
            "• Pure-Python 32-bit armv7s Mach-O linker (_macho32_ld.py: DYLIB/EXECUTE/BUNDLE) & fixed SHA1/SHA256 "
            "ad-hoc CodeDirectory signer (0 bad page hashes across all 10 N56AP binaries).\n"
            "• SkeuseFullScreen.dylib v3.7 (caller-aware @2x Retina HD game scaler, universal @3x/@2x theme icon fix, "
            "16:9 Wallpaper preview & DarkSix compatibility, 60 FPS CAEAGLLayer queue, 0 ms SpringBoard app-delete fix) "
            "+ Settings → N56AP Display (N56Display.bundle).\n"
            "• TRUE 4 KB skeuse_tweaks.dylib (fixes 16 KB _poke self-unmap SIGBUS on WinterBoard/Activator/RocketBootstrap), "
            "native 32-bit BearSSL TLS 1.2 n56_apt_http + 90n56-apt, 122+ modern Root CA TrustStore builder & Keychains "
            "(64:0) fix (fix-certs), Native AppSync v2 + Veteris shim, H.264 Athena video recording fix, OpenSSH 6.7p1 "
            "live fix (UsePrivilegeSeparation no + Ed25519), non-destructive Ramdisk Rescue, unified CLI (ios6-6plus.sh) "
            "& this native Linux GTK3 + VTE Desktop GUI with 9-stage Beginner Guide.\n\n"
            "License: GNU General Public License v2.0 or later (GPL-2.0-or-later).\n"
            "Redistribution Notice: Contains zero Apple firmware, IPSWs, DMGs, kernelcaches, kexts, or decryption keys."
        ),
        "btn_open_github": "Open GitHub (akhoa1410/ios6-6plus)",
        "btn_open_readme": "Open README.md",
        "btn_open_license": "Open LICENSE",
    },
    "vi": {
        # Header & Sidebar
        "app_title": "ios6-6plus Toolkit",
        "app_subtitle": "iPhone 6 Plus (iPhone7,1 / N56AP) — iOS 6.1.4 • Apple A8 4 KB • no-SEP",
        "hdr_ssh": "SSH",
        "hdr_ssh_tip": "Mở SSH Root Shell qua USB (localhost:2222)",
        "hdr_guide": "Hướng dẫn",
        "hdr_guide_tip": "Mở hướng dẫn từng bước cực chi tiết cho người mới bắt đầu",
        "hdr_refresh": "Quét lại",
        "hdr_lang_tip": "Chuyển ngôn ngữ giao diện (English / Tiếng Việt)",
        "hdr_usb_scan": "Đang quét...",
        "hdr_usb_fastcharge": "Cảnh báo: fastcharge đang bật",
        "hdr_usb_ready": "USB SSH :{port} Sẵn sàng",
        "hdr_usb_mux": "usbmuxd --no-preflight",
        "hw_lock_title": "N56AP • A8 4 KB",
        "hw_lock_body": "iPhone7,1 • no-SEP",
        "nav_dashboard": "Tổng quan",
        "nav_dashboard_sub": "Trạng thái & thao tác nhanh",
        "nav_boot": "Boot & SSH",
        "nav_boot_sub": "Đếm DFU, Boot, USB & SSH",
        "nav_setup": "Chuẩn bị",
        "nav_setup_sub": "Môi trường, 4 IPSW, Keys",
        "nav_build": "Build",
        "nav_build_sub": "Bootchain, Kernel, RootFS",
        "nav_flash": "Flash",
        "nav_flash_sub": "Đổ RootFS 3 GB xuống NAND",
        "nav_maint": "Bảo trì",
        "nav_maint_sub": "UI, Cydia, SSH, cứu hộ, logs",
        "nav_credits": "Ghi công",
        "nav_credits_sub": "Tác giả, Antigravity, nguồn & giấy phép",

        # Terminal Dock
        "term_title": "Console (hỗ trợ sudo, SSH, FLASH-N56AP)",
        "term_stop": "Dừng",
        "term_stop_tip": "Gửi Ctrl+C vào tab đang chọn",
        "term_clear": "Xóa",
        "term_clear_tip": "Xóa màn hình tab hiện tại",
        "term_copy": "Copy",
        "term_copy_tip": "Chép vùng đang chọn",
        "term_paste": "Dán",
        "term_paste_tip": "Dán từ clipboard",
        "term_save": "Lưu",
        "term_save_tip": "Lưu nội dung terminal vào logs/",
        "term_reset": "Reset",
        "term_reset_tip": "Khởi động lại bash ở tab hiện tại",
        "term_ext": "Ngoài",
        "term_ext_tip": "Mở cửa sổ terminal hệ thống ngoài",
        "term_tab_main": "Console",
        "term_tab_mux": "usbmuxd",
        "term_tab_iproxy": "iproxy",
        "toast_log_saved": "Đã lưu log tại: {path}",
        "toast_log_err": "Không thể lưu log: {err}",

        # Page 1: Dashboard
        "p1_title": "Tổng quan",
        "p1_sub": "Quét trạng thái chỉ-đọc. Người mới bắt đầu? Hãy mở Hướng dẫn từng bước chi tiết.",
        "p1_guide_title": "Người mới bắt đầu cài iOS 6 lên iPhone 6 Plus?",
        "p1_guide_desc": "Xem hướng dẫn tương tác 9 giai đoạn cực chi tiết: chuẩn bị, 4 IPSW, key, build, vào DFU, Flash 2 lượt, boot hàng ngày & cứu hộ.",
        "btn_open_guide_wizard": "Mở Hướng dẫn Người mới (Từng bước)",
        "p1_c1_title": "Trạng thái dự án & USB Linux",
        "p1_c1_desc": "Kiểm tra nhanh các file build, IPSW, khóa giải mã, công cụ Linux và dịch vụ USB.",
        "row_boot": "Bootchain, Ramdisk & Kernels (out/boot/)",
        "row_rootfs": "Ảnh hệ thống Hybrid RootFS 3 GB (out/rootfs_n56.dmg)",
        "row_bins": "10 Binary N56AP (UI v3.7, tweaks 4 KB, BearSSL HTTPS)",
        "row_ipsw": "4 file IPSW gốc Apple (ipsw/)",
        "row_keys": "Khóa giải mã (boot/keys.env) & Ticket (boot/IM4M.n56)",
        "row_tools": "Python .venv, 4 Repo tham chiếu & 10 công cụ Linux",
        "row_usb": "Trạng thái USB Linux (usbmuxd / iproxy / fastcharge)",
        "badge_scanning": "Đang quét...",
        "badge_boot_fmt": "{ok}/{total} IMG4 ({layout})",
        "badge_rootfs_ok": "Sẵn sàng ({mib:.0f} MiB)",
        "badge_rootfs_no": "Chưa build",
        "badge_bins_fmt": "{ok}/{total} đã kiểm toán",
        "badge_ipsw_fmt": "{ok}/{total} đầy đủ",
        "badge_keys_fmt": "Keys {filled}/5 • IM4M {im4m}",
        "badge_tools_fmt": "venv {venv} • Repos {r}/{rt} • Tools {t}/{tt}",
        "st_ok": "OK",
        "st_missing": "Thiếu",
        "usb_fastcharge": "Xung đột: apple_mfi_fastcharge đang bật",
        "usb_ready": "usbmuxd --no-preflight + iproxy Sẵn sàng",
        "usb_mux_only": "usbmuxd --no-preflight đang chạy (chưa mở iproxy)",
        "usb_default": "usbmuxd mặc định đang chạy (đủ để Boot)",
        "usb_off": "usbmuxd đang tắt",
        "p1_c2_title": "Thao tác nhanh hàng ngày",
        "p1_c2_desc": "Mọi lệnh chạy trong Console Chính phía dưới, hỗ trợ đầy đủ tương tác & mật khẩu sudo.",
        "btn_boot_full": "Boot iOS 6 (FULL)",
        "btn_boot_min": "Boot Minimal",
        "btn_open_ssh": "Mở SSH Shell",
        "btn_check_dfu": "Kiểm tra DFU (irecovery -q)",
        "btn_rm_fastcharge": "Gỡ fastcharge",
        "btn_cli_status": "Status chi tiết",
        "p1_c3_title": "Thư mục & Tiện ích nhanh",
        "p1_c3_desc": "Mở nhanh thư mục làm việc, file hướng dẫn Desktop hoặc tạo biểu tượng ứng dụng.",
        "btn_open_root": "Thư mục dự án",
        "btn_open_logs": "Thư mục logs/",
        "btn_open_guide": "Hướng dẫn Desktop (.txt)",
        "btn_make_shortcut": "Tạo Shortcut Desktop",
        "toast_shortcut_ok": "Đã tạo shortcut ngoài Desktop: {path}",
        "toast_shortcut_err": "Không thể tạo shortcut: {err}",
        "toast_no_desktop": "Không tìm thấy thư mục ~/Desktop.",

        # Page 2: Boot & SSH
        "p2_title": "Boot Tethered hàng ngày & SSH",
        "p2_sub": "Boot lại iOS 6 sau mỗi lần tắt nguồn (~20 giây, không mất dữ liệu) và quản lý cầu nối SSH.",
        "p2_c1_title": "1. Bộ đếm giờ vào DFU (10s + 10s)",
        "p2_c1_desc": "Cắm cáp USB-A → Lightning trực tiếp vào máy tính trước khi bấm bắt đầu.",
        "dfu_ready": "Sẵn sàng đếm ngược DFU",
        "dfu_stopped": "Đã dừng bộ đếm DFU",
        "dfu_step1": "BƯỚC 1 ({rem}s): Giữ đồng thời Nguồn + Home",
        "dfu_step2": "BƯỚC 2 ({rem}s): Thả Nguồn — giữ tiếp Home",
        "dfu_done": "Xong! Màn hình đen hoàn toàn → bấm Boot ngay.",
        "btn_dfu_start": "Bắt đầu đếm DFU (20s)",
        "btn_dfu_stop": "Dừng",
        "p2_c2_title": "2. Nạp chuỗi Boot Tethered (DFU → iOS 6.1.4 / Ramdisk)",
        "p2_c2_desc": "Bản FULL bật đủ GPU, Wi-Fi, Bluetooth, Cảm ứng Sleep/Wake, Camera, H.264, Cydia & OpenSSH.",
        "lbl_layout": "Layout phân vùng:",
        "lay_auto": "Tự động (work/flash_n56/active_layout)",
        "lay_gpt": "Clean GPT (rd=disk0s2)",
        "lay_lwvm": "LwVM iOS 10 (rd=disk0s1s1)",
        "btn_boot_full_long": "Boot iOS 6 — FULL (Hàng ngày)",
        "btn_boot_min_long": "Boot iOS 6 — MINIMAL (Cứu hộ)",
        "btn_boot_ramdisk": "Boot SSH Ramdisk (chạy RAM)",
        "p2_c3_title": "3. Cầu nối USB (Tab 2 & Tab 3) & Kết nối SSH",
        "p2_c3_desc": "Bật usbmuxd và iproxy ngay trong 2 tab tích hợp bên dưới — không cần mở thêm cửa sổ ngoài.",
        "btn_start_mux": "Tab 2: Bật usbmuxd --no-preflight",
        "btn_start_iproxy": "Tab 3: Bật iproxy",
        "btn_stop_iproxy": "Dừng iproxy",
        "btn_restore_mux": "Khôi phục usbmuxd hệ thống",
        "lbl_usb_port": "Cổng USB iproxy:",
        "lbl_wifi_ip": "IP Wi-Fi iPhone:",
        "ph_wifi_ip": "VD: 192.168.1.50",
        "lbl_wifi_port": "Cổng Wi-Fi:",
        "btn_ssh_usb": "Mở SSH qua USB (localhost)",
        "btn_ssh_wifi": "Mở SSH qua Wi-Fi",
        "toast_need_wifi_ip": "Vui lòng nhập IP Wi-Fi của iPhone (Cài đặt → Wi-Fi → chữ i).",

        # Page 3: Setup & IPSW
        "p3_title": "Chuẩn bị môi trường, IPSW, Keys & IM4M",
        "p3_sub": "Chỉ cần làm 1 lần trên máy Linux mới. Bỏ qua trang này nếu đã có đủ file trong out/.",
        "p3_c1_title": "1. Gói Linux, .venv, 4 Repo tham chiếu & Công cụ",
        "p3_c1_desc": "Cài gói apt hệ thống, tạo .venv, clone 4 repo cố định commit và liên kết công cụ.",
        "btn_apt_deps": "Cài gói Linux (apt)",
        "btn_run_setup": "Chạy Setup (.venv + Repos + Tools)",
        "btn_link_tools": "Liên kết lại công cụ (00_setup_missing_tools.sh)",
        "p3_c2_title": "2. 4 file IPSW gốc Apple (Tự kiểm tra SHA256)",
        "p3_c2_desc": "Chỉ trích xuất N56AP — chặn tuyệt đối mọi file của N66/N66m (6s Plus).",
        "ipsw_missing": "Chưa tải",
        "ipsw_partial": "Chưa đủ ({mb:.0f} MB)",
        "btn_dl_ipsw": "Tải & xác minh SHA256 đủ 4 IPSW",
        "btn_open_ipsw": "Mở thư mục ipsw/",
        "p3_c3_title": "3. Khóa giải mã (boot/keys.env) & Ticket (boot/IM4M.n56)",
        "p3_c3_desc": "Giữ local, không commit lên git. Chọn sẵn file .shsh2 hoặc để trống để tự tải.",
        "btn_create_keys": "Tạo boot/keys.env từ mẫu",
        "btn_edit_keys": "Mở sửa boot/keys.env",
        "lbl_shsh_opt": "File .shsh2 (tùy chọn):",
        "shsh_dialog_title": "Chọn file iPhone7,1 .shsh2 (tùy chọn)",
        "btn_fetch_im4m": "Tạo / Lấy boot/IM4M.n56",
        "toast_keys_exists": "boot/keys.env đã tồn tại.",
        "toast_keys_created": "Đã tạo boot/keys.env từ boot/keys.env.example.",
        "toast_keys_no_example": "Không tìm thấy file mẫu boot/keys.env.example.",
        "toast_path_missing": "Đường dẫn chưa tồn tại: {path}",

        # Page 4: Build
        "p4_title": "Build Bootchain, Kernel 4 KB & RootFS",
        "p4_sub": "Hỗ trợ build trọn gói 1 nút hoặc chạy lẻ từng pha để kiểm toán và tái biên dịch nhanh.",
        "p4_c1_title": "1. Build trọn gói (Khuyên dùng)",
        "p4_c1_desc": "Cả Kernel và RootFS đều tự kiểm toán bắt buộc đạt 0 errors.",
        "btn_build_boot": "Build Bootchain + Ramdisk + Kernels + 10 Bins",
        "btn_build_rootfs": "Build RootFS 3 GB (Cydia + OpenSSH, sudo)",
        "btn_build_rootfs_off": "Build RootFS Offline (--offline, sudo)",
        "p4_c2_title": "2. Chạy lẻ từng pha Bootchain, Kernel & Binary",
        "p4_c2_desc": "Tái biên dịch hoặc kiểm toán riêng từng phần mà không cần build lại cả hệ thống.",
        "btn_s01": "01. Trích xuất N56AP",
        "btn_s02": "02. Build Bootchain",
        "btn_s03": "03. Build Ramdisk",
        "btn_s04a": "04a. Diff Kernel A8",
        "btn_s04m": "04. Vá Kernel Minimal",
        "btn_s04f": "04. Vá Kernel Full (+Cam)",
        "btn_s05": "05. Kiểm toán Kernel (0 lỗi)",
        "btn_bins": "Build & Audit 10 Binary N56AP",
        "p4_c3_title": "3. Kiểm toán độc lập RootFS (8 hạng mục)",
        "p4_c3_desc": "Kiểm tra 0 file N66/N61/A9, 11/11 vị trí 4 KB DSC, board N56, 100% dylib & 208 plists.",
        "btn_s07": "Chạy 07_verify_rootfs.py (sudo)",

        # Page 5: Flash
        "p5_title": "Flash iOS 6.1.4 xuống NAND iPhone 6 Plus",
        "p5_sub": "Tự hỗ trợ Clean GPT (từ iOS 12 APFS, 2 lượt) và LwVM (iOS 10), tự đóng gói HFSX native.",
        "p5_warn_title": "Cảnh báo an toàn — Xóa sạch toàn bộ dữ liệu",
        "p5_warn_desc": (
            "Thao tác Flash sẽ định dạng NAND và xóa sạch dữ liệu trên iPhone 6 Plus.\n"
            "• Bắt buộc tắt Tìm iPhone (Find My iPhone) và sao lưu dữ liệu trước.\n"
            "• Từ iOS 12 APFS: Lượt 1 tạo Clean GPT (~5s) rồi tự reboot → vào lại DFU + Ramdisk → Lượt 2 đổ 3 GB RootFS (~5–7 phút).\n"
            "• Ở Bước 4 bạn vẫn cần gõ 'FLASH-N56AP' trong Console Chính để xác nhận lần cuối."
        ),
        "flash_ready_ok": "Sẵn sàng: rootfs_n56.dmg ({mib:.0f} MiB) + đủ 8/8 file boot",
        "flash_ready_no": "Chưa đủ file build — cần chạy mục Build trước",
        "p5_steps_title": "Quy trình Flash 4 bước tuần tự",
        "p5_steps_desc": "Đưa máy vào DFU trước, sau đó bấm lần lượt từ Bước 1 đến Bước 4:",
        "btn_f1": "1. Boot SSH Ramdisk (DFU)",
        "btn_f2": "2. Bật usbmuxd (Tab 2)",
        "btn_f3": "3. Bật iproxy (Tab 3)",
        "btn_f4": "4. Flash xuống NAND (Xóa dữ liệu)",
        "btn_f_fin": "Chỉ hoàn tất (--finalize-only)",
        "btn_f_boot": "Boot iOS 6 sau khi Flash xong",
        "dlg_flash_title": "Xác nhận Flash NAND trên iPhone 6 Plus?",
        "dlg_flash_body": (
            "Thao tác này sẽ XÓA SẠCH DỮ LIỆU trên bộ nhớ máy.\n"
            "Đảm bảo máy đang ở SSH Ramdisk và Tab 2 (usbmuxd) + Tab 3 (iproxy) đang chạy.\n"
            "Bạn vẫn sẽ xác nhận lần cuối bằng cách gõ 'FLASH-N56AP' trong Console Chính."
        ),

        # Page 6: Maintenance & Rescue
        "p6_title": "Bảo trì, Tweak Cydia, OpenSSH & Cứu hộ",
        "p6_sub": "Các công cụ sửa lỗi & cập nhật không làm mất dữ liệu — chạy qua Live iOS 6, Ramdisk hoặc DFU.",
        "p6_target_title": "Kênh kết nối cho các lệnh Live",
        "p6_target_desc": "Chọn USB (localhost qua iproxy) hoặc Wi-Fi (dùng IP đã nhập ở trang Boot & SSH).",
        "rb_usb": "USB (localhost qua iproxy)",
        "rb_wifi": "Wi-Fi (IP đã cấu hình)",
        "p6_c1_title": "1. Giao diện 5.5\" v3.7, Native AppSync v2 & Camera Video",
        "p6_c1_desc": "Retina @2x/@3x cho game & icon DarkSix, preview Hình nền 16:9, Settings → N56AP Display, 60 FPS GL, xóa app 0 ms, vá video H.264.",
        "btn_ui_live": "Cập nhật UI v3.7 (Live)",
        "btn_ui_rd": "Cập nhật UI v3.7 (Ramdisk)",
        "btn_appsync": "Cài Native AppSync v2 + Shim Veteris",
        "btn_fix_vid": "Vá quay video Camera (fix-video)",
        "btn_chk_vid": "Kiểm tra log video (Ramdisk)",
        "p6_c2_title": "2. Cydia & Tweaks 4 KB (WinterBoard, Activator, BearSSL HTTPS)",
        "p6_c2_desc": "Cài skeuse_tweaks.dylib chuẩn 4 KB (hết SIGBUS MSHookFunction), BearSSL TLS 1.2 HTTPS, 90n56-apt & dọn repo chết.",
        "btn_cydia_live": "Fix Cydia (Live / Ramdisk đang mở)",
        "btn_cydia_dfu": "Fix Cydia từ DFU (--dfu)",
        "btn_cydia_insp": "Kiểm tra Cydia (--inspect)",
        "btn_cydia_rev": "Hoàn tác bản gốc (--revert)",
        "p6_c3_title": "3. OpenSSH 6.7p1 (Live iOS 6 ED25519 + UsePrivilegeSeparation no)",
        "p6_c3_desc": "Sửa lỗi nhận cổng 22 nhưng ngắt kết nối ngay và tự nạp khóa SSH public của máy Linux.",
        "btn_ssh_fix": "Fix OpenSSH (Live / Ramdisk đang mở)",
        "btn_ssh_dfu": "Fix OpenSSH từ DFU (--dfu)",
        "btn_ssh_insp": "Kiểm tra OpenSSH (--inspect)",
        "p6_c3b_title": "4. Chứng chỉ Root CA hiện đại & Cài hồ sơ (Fix tlsroot.litten.ca)",
        "p6_c3b_desc": "Cài đủ 122+ chứng chỉ Root CA Mozilla + Apple vào TrustStore.sqlite3 và sửa quyền /var/Keychains (64:0) & ConfigurationProfiles (501:501) để cài hồ sơ/chứng chỉ từ Safari.",
        "btn_certs_live": "Cài 122+ Root CA & Fix Hồ sơ (Live)",
        "btn_certs_dfu": "Fix Root CA từ DFU (--dfu)",
        "btn_certs_insp": "Kiểm tra TrustStore (--inspect)",
        "p6_c4_title": "5. Cứu hộ Ramdisk & Thu thập Debug Logs",
        "p6_c4_desc": "Cứu màn hình đen do tweak xung đột không cần flash lại, và kéo toàn bộ crash/syslog.",
        "btn_res_insp": "Chẩn đoán Ramdisk (--inspect)",
        "btn_res_fix": "Cứu AppSync (--fix)",
        "btn_res_all": "Cách ly mọi tweak ngoài (--fix-all)",
        "btn_res_dpkg": "Khôi phục dpkg/status (--restore-dpkg)",
        "btn_logs": "Thu thập Debug & 10 Crash Logs",
        "logs_recent": "Thư mục log gần đây: {items}",
        "logs_empty": "Thư mục log gần đây: (chưa có)",

        # Page 7: Credits & About
        "p7_title": "Ghi công & Thông tin dự án (Credits)",
        "p7_sub": "Chủ dự án, lời cảm ơn thẳng thắn, các dự án nguồn mở nền tảng, công cụ Linux & giấy phép.",
        "p7_c1_title": "1. Chủ dự án & Câu chuyện phát triển",
        "p7_c1_body": (
            "Chủ dự án & Người duy trì:   akhoa1410\n"
            "Kho mã nguồn GitHub:         https://github.com/akhoa1410/ios6-6plus\n"
            "Thiết bị mục tiêu:           iPhone 6 Plus (iPhone7,1 / N56AP) — Apple A8 T7000 • Trang 4 KB • no-SEP\n"
            "Hệ điều hành build:          Linux x86_64 thuần (Linux Mint / Ubuntu, không cần macOS/Xcode)\n\n"
            "Trợ giúp kỹ thuật từ AI — Antigravity (Google DeepMind):\n"
            "Dự án do akhoa1410 làm chủ, trực tiếp chạy và kiểm thử trên máy thật iPhone 6 Plus, với sự trợ giúp "
            "rất nhiều từ Antigravity. Nói thẳng luôn là tôi nghèo vl nên mới xài nó thay vì mua Mac/Xcode hay "
            "thuê người làm — vậy mà hai bên vẫn cùng nhau port, gỡ lỗi phần cứng, kiểm toán đạt 0 lỗi và hoàn "
            "thiện trọn bộ công cụ chạy thuần trên Linux Mint từ đầu đến cuối."
        ),
        "p7_c2_title": "2. Các dự án nguồn mở nền tảng (Upstream iOS 6 / Apple A8)",
        "p7_c2_body": (
            "• Skeuse (KiwiOnGit — github.com/KiwiOnGit/Skeuse)\n"
            "  Kiến trúc cốt lõi iOS 6.1.4 trên XNU 10.2.1, skeuse_mtlcd, skeuse_tlsd, nền tảng giao diện/artwork "
            "5.5\" @3x, CA_DISABLE_DETACHED=1, hfsx và skeuse_gpt.py.\n\n"
            "• DoubleSix (calvinkNT & bản port Linux của Edqsws — github.com/Edqsws/DoubleSix)\n"
            "  Ngăn xếp đồ họa Apple A8 (T7000) PowerVR GX6450, plugin camera Athena IMX237, giải mã H.264 NEON "
            "FFmpeg, doublesix_oscar (M8), doublesix_appport và hook bố cục modal/splash/bàn phím.\n\n"
            "• n0ir (Dani-error — github.com/Dani-error/n0ir)\n"
            "  Tham chiếu kernel & firmware Apple A8 (n102ap) trên XNU 10.2.1, header Darwin SDK, gói OpenSSH/OpenSSL "
            "offline và phương pháp no-SEP.\n\n"
            "• ios6-iphone5s (RosemGuy — github.com/RosemGuy/ios6-iphone5s)\n"
            "  Quy trình Linux x86_64 thuần, cache_4k_5s.py khôi phục dyld_shared_cache 4 KB, libA5sLockbot, "
            "nền tảng libA5sInstall và a5s_wifi_link.\n\n"
            "• Legacy-iOS-Kit (LukeZGD — github.com/LukeZGD/Legacy-iOS-Kit)\n"
            "  Bộ binary dựng sẵn cho Linux x86_64 (DFU, IMG4, iBoot, HFS+, TSS) cùng gói sshtars."
        ),
        "p7_c3_title": "3. Công cụ Exploit, Mật mã, Jailbreak & Hệ sinh thái Linux",
        "p7_c3_body": (
            "• BootROM / IMG4 / Ký số:    checkm8 (axi0mX), gaster (0x7ff), libirecovery / libimobiledevice / usbmuxd "
            "(đội ngũ libimobiledevice), img4lib (xerub), img4tool (tihmstar), iBoot64Patcher v2 (LukeZGD), "
            "ldid (saurik / ProcursusTeam), KPlooshFinder (plooshi).\n"
            "• TLS & Hệ sinh thái Cydia:  BearSSL (Thomas Pornin — chạy trong skeuse_tlsd & n56_apt_http HTTPS "
            "32-bit armv7s), Cydia & Cydia Substrate (Jay Freeman / saurik), OpenSSH (OpenBSD Project).\n"
            "• Công cụ biên dịch Linux:   LLVM clang & ld64.lld, Python (pyimg4, Capstone, LIEF, Keystone, Pillow, "
            "PyGObject GTK3 + VTE 2.91), hfsprogs, dmg2img, p7zip, zstd, curl, sshpass.\n"
            "• Biểu tượng ứng dụng:       Logo iOS 6 gốc (2012) lấy từ Wikimedia Commons để dễ nhận diện."
        ),
        "p7_c4_title": "4. Đóng góp riêng cho N56AP trong ios6-6plus & Giấy phép",
        "p7_c4_body": (
            "Những phần akhoa1410 + Antigravity tự xây dựng & vá riêng cho iPhone 6 Plus (N56AP):\n"
            "• Quy trình khóa cứng N56AP 4 KB (chặn tuyệt đối N66/N66m/N61/A9), trình kiểm toán 05_audit_kernel_n56.py "
            "(0 lỗi lệnh nhảy/ADRP/IMG4) & 07_verify_rootfs.py (kiểm toán độc lập 8 hạng mục RootFS).\n"
            "• Trình liên kết Mach-O 32-bit thuần Python (_macho32_ld.py: DYLIB/EXECUTE/BUNDLE) & bộ ký ad-hoc "
            "SHA1/SHA256 chuẩn hóa (0 lỗi hash trang trên toàn bộ 10 binary N56AP).\n"
            "• SkeuseFullScreen.dylib v3.7 (tỷ lệ @2x Retina HD thông minh cho game, sửa nét icon @3x/@2x theme/DarkSix, "
            "preview Hình nền 16:9 & tương thích DarkSix, hàng đợi 60 FPS CAEAGLLayer, xóa app 0 ms trên SpringBoard) "
            "+ Cài đặt → N56AP Display (N56Display.bundle).\n"
            "• skeuse_tweaks.dylib chuẩn 4 KB thật (dứt điểm SIGBUS trên WinterBoard/Activator/RocketBootstrap), "
            "n56_apt_http BearSSL TLS 1.2 32-bit + 90n56-apt, bộ nạp 122+ Root CA TrustStore & sửa quyền Keychains (64:0) "
            "(fix-certs), Native AppSync v2 + shim Veteris, vá quay video H.264 Athena, sửa OpenSSH 6.7p1 "
            "(UsePrivilegeSeparation no + Ed25519), Cứu hộ Ramdisk không mất dữ liệu, CLI hợp nhất (ios6-6plus.sh) "
            "& App GUI GTK3 + VTE kèm Hướng dẫn Người mới 9 giai đoạn.\n\n"
            "Giấy phép: GNU General Public License v2.0 trở lên (GPL-2.0-or-later).\n"
            "Lưu ý pháp lý: Kho mã nguồn không chứa firmware Apple, IPSW, DMG, kernelcache, kext hay khóa giải mã."
        ),
        "btn_open_github": "Mở GitHub (akhoa1410/ios6-6plus)",
        "btn_open_readme": "Mở README.md",
        "btn_open_license": "Mở LICENSE",
    },
}


def tr(lang: str, key: str, **kwargs) -> str:
    table = STRINGS.get(lang, STRINGS["en"])
    val = table.get(key, STRINGS["en"].get(key, key))
    return val.format(**kwargs) if kwargs else val
