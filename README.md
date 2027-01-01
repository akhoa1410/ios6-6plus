# ios6-6plus — Native Linux Port of iOS 6.1.4 for iPhone 6 Plus (`iPhone7,1` / `N56AP`)

A native **Linux x86_64** build, patching, flashing, and tethered-boot toolkit for running **iOS 6.1.4 (`10B350`)** on the **iPhone 6 Plus (`iPhone7,1` / `N56AP`, Apple A8 `T7000`)** on top of an **iOS 10.2.1 (`14D27`)** XNU kernel — with **zero macOS / Xcode dependencies**.

> **Tested on real hardware:** Verified end-to-end on Linux Mint x86_64 + a physical **iPhone 6 Plus (`N56AP`, 16 GB)** — booting to SpringBoard with working PowerVR GX6450 GPU acceleration, 5.5" `1080x1920` (`360x640pt @3x`) UI, multitouch (including sleep/wake), Wi-Fi (`BCM4345 Barbera`), Bluetooth (`BCM4345B0 Barbera`), front & rear cameras (`IMX237` / `IMX190` Athena ISP + flash), M8 motion coprocessor, Cydia, and OpenSSH.

> **Legal & redistribution notice:** This repository contains **no Apple firmware, IPSW, DMG, kernelcache, kext, or proprietary binaries**. All Apple system components are extracted and rebuilt locally on your Linux machine from official Apple IPSW files.

---

## Hardware Target & Architecture

This toolkit is **hard-locked** to the **iPhone 6 Plus (`iPhone7,1` / `N56AP`)** and actively aborts if any `iPhone 6s Plus` (`N66AP`/`N66mAP`) or non-`N56AP` device/component is detected.

| Property | Value / Implementation |
|---|---|
| **Device / Board** | iPhone 6 Plus — Model `iPhone7,1`, Board `N56AP`, `CPID 0x7000`, `BDID 0x04` |
| **SoC / GPU** | Apple A8 (`T7000`), PowerVR GX6450 (`AGXMetalA8` + `OpenGLE1`/`DoubleSixGL` + `skeuse_mtlcd`) |
| **Hardware Page Size** | **True 4 KB** (`radar_20804515=0 -use_hwpagesize`, `page_shift = 12`). All 7 A9 16 KB kernel workarounds and `iomfb_pa` contiguous-surface hacks are intentionally excluded; all 11 sites in `dyld_shared_cache_armv7s` are restored to 4 KB (`cache_4k_5s.py`). |
| **Security Model** | **Pure-Python No-SEP** (`AppleKeyStoreUserClient::externalMethod` stub + `IOAESAccelerator` 32-bit / UID `0x835` / `0xbb8` FairPlay key). No `seprmvr64` binary required. |
| **Display & UI** | 5.5" `1080x1920` (`360x640pt @3x`), `CA_DISABLE_DETACHED=1`, custom `SkeuseFullScreen.dylib` v2 (360x640pt `@3x` modal/splash/keyboard/app layouts + `@3x` shared artwork & Photos index-sheet fixes). |
| **Host OS / Tooling** | Native Linux x86_64 (`ext4`): `clang`, `ld64.lld`, custom pure-Python 32-bit Mach-O linker (`scripts/_macho32_ld.py`), `ldid`, `pyimg4`, `capstone`, `lief`, `dmg2img`, `hfsprogs`, `7z`, `zstd`, `Pillow`, `gaster`, `irecovery`, `img4`. |

---

## Feature Compatibility Matrix (Verified on Real `N56AP`)

| Subsystem | Status | Implementation Details |
|---|---|---|
| **Bootchain & Kernel** | Working | Patched `iBSS.n56` / `iBEC.n56` (`4 KB`), `DeviceTree.n56ap` (`camera-panorama=1`), 46 dynamically-located kernel patches audited to **0 errors** (`scripts/05_audit_kernel_n56.py`). |
| **GPU & Display (5.5")** | Working | PowerVR GX6450 via `AGXMetalA8.bundle`, `OpenGLE1.framework`, `DoubleSixGL`, `skeuse_mtlcd` (`arm64` under `/usr/lib/dyld64`), 5.5" linen (`1080x1251` & `1280x1280`) + iris (`720x1280`) generated natively via pure-Python CgBI/Pillow. |
| **Multitouch & Sleep/Wake** | Working | `N56.mtprops` (`DisablePowerForUILock=true`), kernel patch `p31_multitouch_sleep_wake`, and `doublesix_appport.dylib` (`skeuse_mtpower`). |
| **Wi-Fi (`BCM4345`)** | Working | Strict whitelist `C-4345__s-B1/*barbera*` (0 `C-4350`/`tempranillo`/`pinotnoir`), `skeuse_wifiloader`, sandbox-free `wifiFirmwareLoaderLegacy`, `a5s_wifi_dhcp.sh`, kernel `apple80211_ios6`. |
| **Bluetooth (`BCM4345B0`)** | Working | 3 Barbera `.hcd` blobs (`Murata`/`TDK`/`USI`) extracted from 10.2.1 `BlueTool`, `product-id` scripts (`21a4d740953b746cec1360a18c6ad1bcff246dd0`), `libSkeuSEBTFix.dylib`, `doublesix_ble.dylib`. |
| **Front & Rear Camera + Flash** | Working | Athena ISP (`adc-athena.bin`), `IMX237` (rear 8 MP) & `IMX190` (front) setfiles, `H6ISP.mediacapture`, `SkeuseTorchFix.dylib`, kernel `p29_camera_iosurf_accel`. |
| **Video Playback & Recording** | Working | `H264H2.videodecoder` (FFmpeg NEON), `H264H2.videoencoder`, `skeuse_vtd` (`arm64` under `/usr/lib/dyld64`). |
| **Motion Sensors (M8)** | Working | `coremotion-oscar2-iphone7.image`, `SmartIOFirmwareT7000.bin`, `doublesix_oscar`, `CoreLocation`/`CoreMotion`/`locationd` patched to `N56`. |
| **Audio & Microphone** | Working | `CS42L67` / `CS35L19`, `Library/Audio/Tunings/N56`, `MediaToolbox/N56`, `VirtualAudio` patched to `N56` and ad-hoc re-signed. |
| **Cydia, Substrate & Modern TLS** | Working | Cydia `1.1.30`, Cydia Substrate `0.9.6301`, `skeuse_tweaks.dylib`, `skeuse_tlsd` (`arm64` BearSSL), updated `TrustStore.sqlite3` & `cacert.pem`, `libA5sLockbot` & `libA5sInstall` (USB `.ipa` install). |
| **OpenSSH Root Access** | Working | Pre-configured `sshd` (`PermitRootLogin yes`, PEM host keys compatible with OpenSSH 6.7p1, root password `alpine` + optional host public key) enabled at boot for both USB (`iproxy`) and Wi-Fi. |
| **Cellular / Passcode / SEP** | Unsupported | Inherent limitation of the no-SEP path on Apple A8 (no `turdus_merula`). |

---

## Prerequisites (Linux Mint / Ubuntu x86_64)

### 1. System Packages
```bash
sudo apt update
sudo apt install -y \
    git python3 python3-venv python3-pil python3-numpy \
    clang lld p7zip-full dmg2img hfsprogs libplist-utils zstd curl \
    sshpass libimobiledevice-utils usbmuxd pv openssl
```

### 2. Boot / DFU / IMG4 Linux Binaries
Ensure the following Linux x86_64 binaries are available on your `$PATH` or in `~/Desktop/surrealra1n/bin/` (automatically discovered and symlinked into `work/tools_bin/` by `./ios6-6plus.sh setup`):
- `gaster`, `irecovery`, `img4`, `img4tool`, `iBoot64Patcher`, `hfsplus`, `ldid`, `KPlooshFinder`, `kerneldiff`

### 3. Official Apple IPSWs
Download these 4 official IPSW files into `ipsw/`:

| Filename in `ipsw/` | Purpose |
|---|---|
| `iPhone5,1_6.1.4_10B350_Restore.ipsw` | Base iOS 6.1.4 userland RootFS (`048-2939-001.dmg`) |
| `iPhone_5.5_10.2.1_14D27_Restore.ipsw` | Target `N56AP` `iBSS`, `iBEC`, `DeviceTree`, `kernelcache`, `RestoreRamDisk`, and whitelisted `N56AP` hardware firmware *(shared IPSW with `N66AP`; strict `N56AP`-only filtering enforced)* |
| `iPodtouch_10.2.1_14D27_Restore.ipsw` | Reference Apple A8 (`n102ap`, `T7000`) kernel for 17-instruction ARM64 context cross-verification |
| `iPhoneSE_10.2.1_14D27_Restore.ipsw` | Reference `14D27` (`n69`) kernel for cross-verification |

### 4. Firmware Decryption Keys & SHSH / IM4M Ticket
```bash
cp boot/keys.env.example boot/keys.env
```
Edit `boot/keys.env` and populate all 5 hex keys (`N56_IBSS_IV`, `N56_IBSS_KEY`, `N56_IBEC_IV`, `N56_IBEC_KEY` for `iPhone7,1` `14D27`, and `IOS6_ROOTFS_KEY` for `iPhone5,1` `10B350`).

Place a valid A8 (`CPID=0x7000`, `BDID=0x04`) `IM4M` manifest at `boot/IM4M.n56` (extractable from an A8 SHSH blob via `img4tool -e -s <blob.shsh> -m boot/IM4M.n56`).

---

## Unified Installation & Boot Guide (`./ios6-6plus.sh`)

All operations are consolidated into a single entrypoint: **`./ios6-6plus.sh`** (run without arguments for an interactive menu, or pass subcommands directly).

### Step 1 — Environment Setup & Full Host Build (No Phone Connected Yet)
```bash
# 1. Create .venv, clone the 4 pinned upstream reference repos, and link Linux tools
./ios6-6plus.sh setup

# 2. Extract N56AP components, build Bootchain + SSH Ramdisk + minimal/full Kernels
#    (must pass 0-error disassembly & IMG4 round-trip audit) + compile 7 N56AP Mach-O binaries
./ios6-6plus.sh build-boot

# 3. Build the hybrid 3 GB HFSX RootFS image (out/rootfs_n56.dmg) and run the 8-point verifier
./ios6-6plus.sh build-rootfs
# (Optional offline mode without Cydia packages, OpenSSH still included):
# ./ios6-6plus.sh build-rootfs --offline
```
Verify everything is green before touching the device:
```bash
./ios6-6plus.sh status
```

---

### Step 2 — Flash iOS 6.1.4 to NAND (Erases the Device)

> **WARNING:** Disable **Find My iPhone** and back up your data before proceeding. Flashing completely erases internal storage.

Open **3 terminal tabs** side by side:
- **Tab 1:** Main commands (`./ios6-6plus.sh`)
- **Tab 2:** USB multiplexer (`usbmuxd --no-preflight`)
- **Tab 3:** USB SSH tunnel (`iproxy 2222 22`)

1. **Enter DFU Mode on iPhone 6 Plus:**
   - Connect via USB-A → Lightning cable.
   - Hold **Power + Home for 10 seconds** (screen turns black around 7–8 s).
   - At 10 s, **release Power** while continuing to **hold Home for 10 more seconds**.
   - The screen must remain completely black.

2. **Tab 1 — Boot the SSH Ramdisk:**
   ```bash
   ./ios6-6plus.sh ramdisk
   ```
   Wait ~15–25 s until the iPhone screen displays `[SSHRD] Listening on TCP port 22`.

3. **Tab 2 — Start `usbmuxd` with `--no-preflight` (leave running):**
   ```bash
   sudo systemctl stop usbmuxd 2>/dev/null || true
   sudo pkill -9 -x usbmuxd 2>/dev/null || true
   sudo rm -f /var/run/usbmuxd /var/run/usbmuxd.pid
   sudo /usr/sbin/usbmuxd -f -v --no-preflight
   ```

4. **Tab 3 — Forward USB port 22 to `localhost:2222` (leave running):**
   ```bash
   iproxy 2222 22
   ```

5. **Tab 1 — Flash `out/rootfs_n56.dmg` to NAND:**
   ```bash
   ./ios6-6plus.sh flash
   ```
   Confirm the device check (`N56AP` / `iPhone7,1`) and type **`FLASH-N56AP`** when prompted.

   - **If the device is coming from iOS 12 (APFS):**
     * **Pass 1** detects the GPT `EFI PART` header, backs up your original GPT to `work/flash_n56/`, performs a write-safety trial, writes a **Clean GPT** (`disk0s2` = 3200 MiB `SkeuSE_Root`, `disk0s1` = `Data`), verifies read-back, and automatically reboots the device.
     * Re-enter **DFU** → run `./ios6-6plus.sh ramdisk` (leave Tabs 2 & 3 running) → run `./ios6-6plus.sh flash` again (**Pass 2**).
     * **Pass 2** streams `out/rootfs_n56.dmg` over USB SSH (~4–6 min), repacks into an Apple-native `newfs_hfs` HFSX volume on internal NAND, seeds `/private/var`, writes `/private/etc/fstab`, verifies all 5 vital system files, unmounts cleanly, and runs `fsck_hfs -n` to confirm both partitions are OK.
   - **If the device is already on iOS 10 LwVM (`disk0s1s1`/`disk0s1s2`):** Flashes directly in a single pass.

---

### Step 3 — Tethered Boot into iOS 6.1.4

Because the bootchain uses checkm8 (`gaster`), booting is **tethered** after every full power-off:

1. Put the iPhone 6 Plus into **DFU mode**.
2. Run in **Tab 1**:
   ```bash
   # Full profile (recommended — all 46 kernel patches: GPU, Wi-Fi, Touch Sleep/Wake, Camera ISP):
   ./ios6-6plus.sh boot

   # Minimal profile (38 kernel patches — rescue / first-boot bring-up without Wi-Fi/Camera):
   ./ios6-6plus.sh boot-minimal
   ```

The script automatically selects `iBEC.n56.ios6_gpt.img4` (Clean GPT `rd=disk0s2`) or `iBEC.n56.ios6.img4` (LwVM `rd=disk0s1s1`) based on `work/flash_n56/active_layout`.

---

## Live Maintenance, UI Updates & Debugging

```bash
# Collect dmesg, syslog, daemon logs, ps aux, launchctl list, hardware IORegistry,
# and the 10 latest crash logs into logs/boot_<timestamp>/
./ios6-6plus.sh logs

# Hot-deploy updated 5.5" SkeuseFullScreen.dylib v2 over live USB SSH + Respring (~3 s)
./ios6-6plus.sh ui-fix

# Hot-deploy over Wi-Fi instead of USB
./ios6-6plus.sh ui-fix --host <IPHONE_WIFI_IP> --port 22

# Deploy UI tweak + regenerate PEM OpenSSH host keys from SSH Ramdisk (auto-runs fsck_hfs -fy)
./ios6-6plus.sh ui-fix --ramdisk
```

---

## Troubleshooting

- **`apple_mfi_fastcharge` USB conflict on Linux:** Run `sudo modprobe -r apple_mfi_fastcharge` before running `gaster` or `irecovery`.
- **`iproxy` disconnects immediately (`Connection reset by peer`):**
  1. Ensure `usbmuxd` is running with `--no-preflight` (Tab 2) and restart `iproxy 2222 22` (Tab 3) after rebooting between Ramdisk and iOS 6.
  2. If `sshd` host keys were generated without `-m PEM` (OpenSSH 6.7p1 rejects newer OpenSSH key format), boot SSH Ramdisk and run `./ios6-6plus.sh ui-fix --ramdisk` to install PEM keys and `/var/empty`.
- **`mount_hfs: Invalid argument` on Ramdisk after a hard reboot:** Hard-resetting out of iOS 6 leaves non-journaled HFS+ marked dirty. `./ios6-6plus.sh ui-fix --ramdisk` automatically runs `/sbin/fsck_hfs -fy` before mounting.
- **5.5" UI tweaks & per-app sizing:** `SkeuseFullScreen.dylib` v2 swizzles `-[UIScreen bounds]`, `-[UIScreen _applicationFrameForInterfaceOrientation:]` (preventing modal sheets like Settings Wi-Fi password from shrinking the window), `-[UIApplication _setIsClassic:]`, and `SBApplication` launch splash scaling. Fixed 4" apps (`Calculator`, `MobileNotes`, `Compass`, `Weather`) automatically scale to fill `360x640pt @3x`.

---

## Repository Structure

```text
ios6-6plus/
├── ios6-6plus.sh                     # Unified CLI & interactive menu
├── README.md                         # Full technical & installation guide
├── PROJECT_STATE.md                  # Build state, verification logs & artifact SHA256s
├── requirements.txt                  # Python .venv dependencies
├── boot/keys.env.example             # Decryption key template (never commit boot/keys.env)
└── scripts/
    ├── 00_setup_missing_tools.sh     # Discover & link Linux DFU/IMG4/Mach-O tools
    ├── 01_extract_n56.py             # Strict N56AP IPSW extractor (blocks n66/n66m)
    ├── 02_build_bootchain_n56.py     # iBSS/iBEC/DeviceTree (+panorama) patcher & IMG4 packer
    ├── 03_build_ramdisk_n56.sh       # Apple A8 N56AP SSH Ramdisk builder (no sudo)
    ├── 03_boot_ramdisk_test.sh       # RAM-only SSH Ramdisk booter (zero NAND writes)
    ├── 04a_diff_a8_kernels.py        # 189-kext VA/offset mapper (n56 vs n102/n69)
    ├── 04_patch_kernel_n56.py        # Modular 6-group XNU 10.2.1 patcher (4 KB, no-SEP)
    ├── 05_audit_kernel_n56.py        # Disassembly, branch/ADRP & IMG4 round-trip auditor (0 errors)
    ├── 06_build_rootfs_n56.sh        # 6-layer native Linux RootFS builder (decmpfs + HFSX)
    ├── 07_verify_rootfs.py           # 8-point independent RootFS auditor (0 errors)
    ├── 08_flash_n56.sh               # Safe NAND flasher (auto LwVM / Clean GPT + native HFSX)
    ├── 09_boot_ios6_n56.sh           # Tethered booter (minimal / full, auto LwVM / GPT)
    ├── 10_collect_debug_logs.sh      # One-command SSH debug & crash log collector
    ├── 11_deploy_ui_fix_n56.sh       # Live / Ramdisk deployer for 5.5" UI v2 & SSH PEM keys
    ├── _macho32_ld.py                # Pure-Python armv7s Mach-O 32-bit linker & SDK overlay
    ├── _build_n56_bins.py            # Native Linux cross-compiler for 7 N56AP Mach-O binaries
    ├── _ramdisk_helper_n56.py        # SSH Ramdisk Mach-O compatibility & libiconv helper
    └── _rootfs_helper_n56.py         # Selective A8 overlay + pure N56AP firmware + 5.5" UI assembler
```

---

## Upstream Credits & Acknowledgments

This port builds directly upon the foundational research and open-source work of:
- **[Skeuse](https://github.com/KiwiOnGit/Skeuse)** (KiwiOnGit) — iOS 6.1.4 on XNU 10.2.1 architecture, `skeuse_mtlcd`, `skeuse_tlsd`, `@3x` artwork/layout fixes, `hfsx`, `skeuse_gpt.py`.
- **[DoubleSix](https://github.com/Edqsws/DoubleSix)** (calvinkNT & Edqsws Linux port) — Apple A8 (`T7000`) PowerVR GX6450 graphics stack, `IMX237` Athena camera plugin, FFmpeg H.264 decoder, and modal/splash/keyboard/app layout tweaks.
- **[n0ir](https://github.com/Dani-error/n0ir)** (Dani-error) — Apple A8 (`n102ap`) kernel & firmware reference, Darwin SDK headers, and no-SEP tooling.
- **[ios6-iphone5s](https://github.com/RosemGuy/ios6-iphone5s)** (RosemGuy) — Native Linux workflow, `cache_4k_5s.py` 4 KB page-size restoration, `libA5sLockbot`, `libA5sInstall`, and `a5s_wifi_link`.

---

## License

Licensed under the **GNU General Public License v2.0 or later** (`GPL-2.0-or-later`). See [LICENSE](LICENSE) for full details.

