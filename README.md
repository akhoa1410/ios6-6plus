# ios6-6plus — Native Linux Port of iOS 6.1.4 for iPhone 6 Plus (`iPhone7,1` / `N56AP`)

A native **Linux x86_64** build, kernel-patching, flashing, and tethered-boot toolkit for running **iOS 6.1.4 (`10B350`)** on the **iPhone 6 Plus (`iPhone7,1` / `N56AP`, Apple A8 `T7000`)** on top of an **iOS 10.2.1 (`14D27`)** XNU kernel — with **zero macOS / Xcode dependencies**.

> **Tested on real hardware:** Verified end-to-end on Linux Mint x86_64 + a physical **iPhone 6 Plus (`N56AP`, 16 GB)** — booting cleanly to iOS 6.1.4 SpringBoard with PowerVR GX6450 GPU acceleration, 5.5" `1080x1920` (`360x640pt @3x`) UI, multitouch (including sleep/wake), Wi-Fi (`BCM4345 Barbera`), Bluetooth (`BCM4345B0 Barbera`), front & rear cameras (`IMX237` / `IMX190` Athena ISP + flash), M8 motion coprocessor, Cydia, and OpenSSH.

> **Legal & redistribution notice:** This repository contains **no Apple firmware, IPSW, DMG, kernelcache, kext, decryption keys, or proprietary binaries**. All Apple system components are downloaded directly from Apple's official servers and rebuilt locally on your Linux machine.

---

## Table of Contents

1. [Hardware Target & Architecture](#hardware-target--architecture)
2. [Feature Compatibility Matrix](#feature-compatibility-matrix-verified-on-real-n56ap)
3. [Expected Workspace Layout](#expected-workspace-layout)
4. [Step-by-Step Installation Guide (Zero to SpringBoard)](#step-by-step-installation-guide-zero-to-springboard)
   - [Step 1 — Install Linux System Packages](#step-1--install-linux-system-packages-linux-mint--ubuntu-x86_64)
   - [Step 2 — Clone Repository & Setup Environment](#step-2--clone-repository--setup-environment)
   - [Step 3 — Download All 4 Official Apple IPSWs into `ipsw/`](#step-3--download-all-4-official-apple-ipsws-into-ipsw)
   - [Step 4 — Configure `boot/keys.env` and `boot/IM4M.n56`](#step-4--configure-bootkeysenv-and-bootim4mn56)
   - [Step 5 — Build Bootchain, SSH Ramdisk, Audited Kernels & RootFS](#step-5--build-bootchain-ssh-ramdisk-audited-kernels--rootfs)
   - [Step 6 — Flash iOS 6.1.4 to iPhone 6 Plus NAND (3-Tab Workflow)](#step-6--flash-ios-614-to-iphone-6-plus-nand-erases-device)
   - [Step 7 — Daily Tethered Boot (After Every Power-Off)](#step-7--daily-tethered-boot-after-every-power-off)
5. [Post-Install Maintenance, SSH, 5.5" UI Updates & Logs](#post-install-maintenance-ssh-55-ui-updates--logs)
6. [Restoring Back to Stock iOS 12.5.8](#restoring-back-to-stock-ios-1258)
7. [Bugs & Hardware Issues Resolved (Verified on Real `N56AP`)](#bugs--hardware-issues-resolved-verified-on-real-n56ap)
8. [Troubleshooting](#troubleshooting)
9. [Repository Structure](#repository-structure)
10. [Author, Credits & License](#author-credits--acknowledgments)

---

## Hardware Target & Architecture

This toolkit is **hard-locked** to the **iPhone 6 Plus (`iPhone7,1` / `N56AP`)** and actively aborts if any `iPhone 6s Plus` (`N66AP`/`N66mAP`) or non-`N56AP` device/component is detected.

| Property | Value / Implementation |
|---|---|
| **Device / Board** | iPhone 6 Plus — Model `iPhone7,1`, Board `N56AP`, `CPID 0x7000`, `BDID 0x04` |
| **SoC / GPU** | Apple A8 (`T7000`), PowerVR GX6450 (`AGXMetalA8` + `OpenGLE1`/`DoubleSixGL` + `skeuse_mtlcd`) |
| **Hardware Page Size** | **True 4 KB** (`radar_20804515=0 -use_hwpagesize`, `page_shift = 12`). All 7 A9 16 KB kernel workarounds and `iomfb_pa` contiguous-surface hacks are excluded; all 11 sites in `dyld_shared_cache_armv7s` are restored to 4 KB (`cache_4k_5s.py`). |
| **Security Model** | **Pure-Python No-SEP** (`AppleKeyStoreUserClient::externalMethod` stub + `IOAESAccelerator` 32-bit / UID `0x835` / `0xbb8` FairPlay key). No `seprmvr64` binary required. |
| **Display & UI** | 5.5" `1080x1920` (`360x640pt @3x`), `CA_DISABLE_DETACHED=1`, custom `SkeuseFullScreen.dylib` v3 (360x640pt `@3x` modal/splash/keyboard/app layouts, default `Enlarged 5.5"` fullscreen scaling for 3rd-party games/apps, `Settings → N56AP Display` per-app switcher, global `@2x` artwork/scale fixes, 60 FPS OpenGL ES queue, and instant `X` app-uninstall fix). |
| **Host OS / Tooling** | Native Linux x86_64 (`ext4`, **>= 25 GB free disk space**): `clang`, `ld64.lld`, custom pure-Python 32-bit Mach-O linker (`scripts/_macho32_ld.py`), `ldid`, `pyimg4`, `capstone`, `lief`, `dmg2img`, `hfsprogs`, `7z`, `zstd`, `Pillow`, `gaster`, `irecovery`, `img4`. |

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
| **Video Playback & Recording** | Working | Hardware H.264 recording via `H264H2.videoencoder` + `skeuse_vtd` (`arm64` under `/usr/lib/dyld64`) with H4ISP EIS/HDR stripped from `MediaToolbox/N56/AVCaptureSession.plist`, and NEON H.264 playback via `H264H2.videodecoder` (FFmpeg). |
| **Motion Sensors (M8)** | Working | `coremotion-oscar2-iphone7.image`, `SmartIOFirmwareT7000.bin`, `doublesix_oscar`, `CoreLocation`/`CoreMotion`/`locationd` patched to `N56`. |
| **Audio & Microphone** | Working | `CS42L67` / `CS35L19`, `Library/Audio/Tunings/N56`, `MediaToolbox/N56`, `VirtualAudio` patched to `N56` and ad-hoc re-signed. |
| **Cydia, Substrate & Modern TLS** | Working | Cydia `1.1.30`, Cydia Substrate `0.9.6301`, **TRUE 4 KB `skeuse_tweaks.dylib`** (fixes `MSHookFunction` `SIGBUS` on WinterBoard/Activator/RocketBootstrap), native 32-bit `armv7s` BearSSL TLS 1.2 `/usr/lib/apt/methods/https` + `90n56-apt` anti-hang config + dead-repo cleanup, `skeuse_tlsd` (`arm64` BearSSL), updated `TrustStore.sqlite3` & `cacert.pem`, `libA5sLockbot`, and **Native AppSync v2** (`libA5sInstall.dylib` + virtual `net.angelxwind.appsyncunified 116.0` shim for signed/unsigned IPAs & Veteris). |
| **OpenSSH Root Access** | Working | Pre-configured OpenSSH 6.7p1 (`UsePrivilegeSeparation no`, `StrictModes no`, `PermitRootLogin yes`, Ed25519 + PEM RSA/ECDSA host keys, single clean `/System/Library/LaunchDaemons/com.openssh.sshd.plist`, root password `alpine` + automatic host `~/.ssh/id_*.pub` passwordless login) enabled at boot for both USB (`iproxy`) and Wi-Fi. |
| **Cellular / Passcode / SEP** | Unsupported | Inherent limitation of the no-SEP path on Apple A8 (no `turdus_merula`). |

---

## Expected Workspace Layout

After completing Steps 1–4, your local folder will look like this (ignored directories are auto-created and never committed to Git):

```text
ios6-6plus/
├── ios6-6plus.sh                  # Unified CLI & interactive menu
├── boot/
│   ├── keys.env.example           # Template (tracked in Git)
│   ├── keys.env                   # YOU create this (5 hex decryption keys)
│   └── IM4M.n56                   # Generated via ./ios6-6plus.sh fetch-im4m
├── ipsw/                          # Created & populated by ./ios6-6plus.sh download-ipsw
│   ├── iPhone5,1_6.1.4_10B350_Restore.ipsw
│   ├── iPhone_5.5_10.2.1_14D27_Restore.ipsw
│   ├── iPodtouch_10.2.1_14D27_Restore.ipsw
│   └── iPhoneSE_10.2.1_14D27_Restore.ipsw
├── repos/                         # Auto-cloned at pinned commits by ./ios6-6plus.sh setup
│   ├── DoubleSix/
│   ├── ios6-iphone5s/
│   ├── n0ir/
│   └── Skeuse/
├── work/                          # Intermediate files, linked tools & Legacy-iOS-Kit
└── out/                           # Final IMG4 bootchain, kernels & 3 GB rootfs_n56.dmg
```

---

### Optional: Launch the Native Linux Desktop GUI (1-Click or CLI)

If you prefer a clean graphical app instead of typing commands in 3 separate terminal windows, **double-click `iOS6-6Plus-Toolkit.desktop`** directly inside the project folder (zero terminal needed; shows the classic iOS 6 logo), or launch from CLI:

```bash
./ios6-6plus-gui.sh
# or:
./ios6-6plus.sh gui
```

Features of the bundled **minimalist Light-only, Bilingual (`EN` default / live `VI` toggle)** GTK3 + VTE Desktop App:
- **Interactive 9-Stage Beginner Guide (`Beginner Guide` button):** Complete zero-to-SpringBoard walkthrough with expected outputs, common pitfalls, and **33 verified one-click "Run For Me" step buttons** (keeping full `sudo` and `FLASH-N56AP` safety prompts).
- **7 ultra-compact sidebar tabs:** *Overview*, *Boot & SSH* (with interactive `10s + 10s` DFU countdown timer), *Setup*, *Build* (full pipelines + granular `01..07` phases), *Flash* (4-step guided NAND flash), *Repair* (UI v3.7, AppSync v2, Video, Cydia 4 KB, OpenSSH 6.7p1, 122+ Root CAs, Ramdisk Rescue & Logs), and *Credits*.
- **3-tab embedded light interactive terminal dock** (*Console*, *usbmuxd*, *iproxy*) and 1-click **Desktop & Applications Menu Shortcut** installer.

---

## Step-by-Step Installation Guide (Zero to SpringBoard)

> **Requirements:**
> - **PC:** Native Linux x86_64 (Linux Mint 21/22 or Ubuntu 22.04/24.04 on `ext4`) with **>= 25 GB free disk space**.
> - **Cable:** Direct **USB-A → Lightning** cable plugged into a motherboard USB port (avoid USB-C hubs/adapters; checkm8 DFU is much more reliable on USB-A).
> - **Device:** iPhone 6 Plus (`iPhone7,1` / `N56AP`) with **Find My iPhone turned OFF** and your personal data backed up.

---

### Step 1 — Install Linux System Packages (Linux Mint / Ubuntu x86_64)

```bash
sudo apt update
sudo apt install -y \
    git python3 python3-venv python3-dev python3-pil python3-numpy \
    clang lld p7zip-full dmg2img hfsprogs libplist-utils zstd curl \
    sshpass libimobiledevice-utils libusbmuxd-tools usbmuxd pv openssl
```

---

### Step 2 — Clone Repository & Setup Environment

```bash
git clone https://github.com/akhoa1410/ios6-6plus.git
cd ios6-6plus
./ios6-6plus.sh setup
```

What `./ios6-6plus.sh setup` does automatically:
1. Creates `.venv` and installs all Python dependencies from `requirements.txt` (`pyimg4`, `capstone`, `lief`, `keystone-engine`, `pycryptodome`, `pylzss`, `Pillow`, `zstandard`).
2. Clones the 4 upstream reference repositories into `repos/` at exact verified commits (`DoubleSix`, `ios6-iphone5s`, `n0ir`, `Skeuse`).
3. Searches for all required Linux x86_64 DFU/IMG4/iBoot/Mach-O binaries (`gaster`, `irecovery`, `img4`, `img4tool`, `iBoot64Patcher`, `hfsplus`, `ldid`, `KPlooshFinder`, `kerneldiff`, `tsschecker`).
   - If any binary is missing from your `$PATH` or `~/Legacy-iOS-Kit/bin/linux/x86_64`, **`setup` automatically shallow-clones [`LukeZGD/Legacy-iOS-Kit`](https://github.com/LukeZGD/Legacy-iOS-Kit) into `work/Legacy-iOS-Kit`** and symlinks every prebuilt Linux x86_64 binary into `work/tools_bin/` — zero manual compilation required.

<details>
<summary>Optional: Manual tool sources (if you prefer compiling DFU/IMG4 tools from source)</summary>

| Binary | Upstream Source |
|---|---|
| `gaster` | `https://github.com/0x7ff/gaster` |
| `irecovery` | `https://github.com/libimobiledevice/libirecovery` |
| `img4` | `https://github.com/xerub/img4lib` |
| `img4tool` | `https://github.com/tihmstar/img4tool` |
| `iBoot64Patcher` | `https://github.com/LukeZGD/iBoot64Patcher` *(must be v2 supporting iOS 10 `iBoot-3406`)* |
| `ldid` | `https://github.com/ProcursusTeam/ldid` |
| `KPlooshFinder` | `https://github.com/plooshi/KPlooshFinder` |
| `hfsplus` / `kerneldiff` / `tsschecker` | Prebuilt in `https://github.com/LukeZGD/Legacy-iOS-Kit` (`bin/linux/x86_64/`) |

</details>

---

### Step 3 — Download All 4 Official Apple IPSWs into `ipsw/`

Four official Apple IPSW files (~7.7 GB total) are required inside `ipsw/`:

| Filename in `ipsw/` | Size | Purpose |
|---|---|---|
| `iPhone5,1_6.1.4_10B350_Restore.ipsw` | 990 MiB | Base iOS 6.1.4 userland RootFS (`048-2939-001.dmg`) |
| `iPhone_5.5_10.2.1_14D27_Restore.ipsw` | 2.50 GiB | Target `N56AP` `iBSS`, `iBEC`, `DeviceTree`, `kernelcache`, `RestoreRamDisk`, and whitelisted `N56AP` hardware firmware *(shared IPSW with `N66AP`; strict `N56AP`-only filtering enforced)* |
| `iPodtouch_10.2.1_14D27_Restore.ipsw` | 2.06 GiB | Reference Apple A8 (`n102ap`, `T7000`) kernel for 17-instruction ARM64 context cross-verification |
| `iPhoneSE_10.2.1_14D27_Restore.ipsw` | 2.19 GiB | Reference `14D27` (`n69`) kernel for cross-verification |

#### Option A — Recommended: 1-Command Automatic Download & SHA256 Verification

```bash
./ios6-6plus.sh download-ipsw
```

This creates `ipsw/`, downloads all 4 official IPSWs directly from Apple's CDN with resume support (`curl -fL -C -`), skips already-verified files, and validates exact byte sizes + SHA256 checksums.

#### Option B — Manual Copy-Paste `curl` Commands (Downloads Directly into `ipsw/`)

If you prefer running `curl` manually (or downloading on another machine and copying into `ios6-6plus/ipsw/`):

```bash
mkdir -p ipsw

# 1. iPhone 5 — iOS 6.1.4 (10B350)
curl -fL -C - --retry 3 -o ipsw/iPhone5,1_6.1.4_10B350_Restore.ipsw \
  "https://secure-appldnld.apple.com/iOS6.1/091-3403.20130502.Xerz1/iPhone5,1_6.1.4_10B350_Restore.ipsw"

# 2. iPhone 6 Plus (N56AP) — iOS 10.2.1 (14D27)
curl -fL -C - --retry 3 -o ipsw/iPhone_5.5_10.2.1_14D27_Restore.ipsw \
  "http://appldnld.apple.com/ios10.2.1/031-96800-20170112-6151CD56-D81D-11E6-A447-F501D55B5B9D/iPhone_5.5_10.2.1_14D27_Restore.ipsw"

# 3. iPod touch 6G (A8 T7000 reference) — iOS 10.2.1 (14D27)
curl -fL -C - --retry 3 -o ipsw/iPodtouch_10.2.1_14D27_Restore.ipsw \
  "http://appldnld.apple.com/ios10.2.1/031-96702-20170112-61539B5E-D81D-11E6-A2F4-EA01D55B5B9D/iPodtouch_10.2.1_14D27_Restore.ipsw"

# 4. iPhone SE (14D27 reference) — iOS 10.2.1 (14D27)
curl -fL -C - --retry 3 -o ipsw/iPhoneSE_10.2.1_14D27_Restore.ipsw \
  "http://appldnld.apple.com/ios10.2.1/031-96769-20170112-61558B4E-D81D-11E6-9610-F301D55B5B9D/iPhoneSE_10.2.1_14D27_Restore.ipsw"
```

Verify all 4 downloaded IPSWs against their official SHA256 checksums:

```bash
sha256sum -c <<'EOF'
02f6073dbef688185f721455b795efd9501babd2976c8d2def70fdd9abadf20e  ipsw/iPhone5,1_6.1.4_10B350_Restore.ipsw
060cdb4aa7d3d7ade0c9da2edec695b339b9ec903a9815d6356556bf948bf208  ipsw/iPhone_5.5_10.2.1_14D27_Restore.ipsw
dd72f555d6524d2b7aad04b47834e4d6027fb27100830baa1cf13241e5da4324  ipsw/iPodtouch_10.2.1_14D27_Restore.ipsw
59903e0e126d05b695fbe730a7c61a17dac9d9cf0139817d943a32f6bd9f9a0e  ipsw/iPhoneSE_10.2.1_14D27_Restore.ipsw
EOF
```

---

### Step 4 — Configure `boot/keys.env` and `boot/IM4M.n56`

#### 4A. Create `boot/keys.env` (5 Firmware Decryption Keys)

```bash
cp boot/keys.env.example boot/keys.env
nano boot/keys.env
```

Replace the 5 placeholders in `boot/keys.env` with the publicly documented hex keys from [The Apple Wiki — Firmware Keys](https://theapplewiki.com/wiki/Firmware_Keys):
1. **`N56_IBSS_IV`** (32 hex chars) & **`N56_IBSS_KEY`** (64 hex chars):
   - Page: **iPhone 6 Plus (`iPhone7,1`) → iOS 10.2.1 (`14D27`) → `iBSS.n56.RELEASE.im4p`**
2. **`N56_IBEC_IV`** (32 hex chars) & **`N56_IBEC_KEY`** (64 hex chars):
   - Page: **iPhone 6 Plus (`iPhone7,1`) → iOS 10.2.1 (`14D27`) → `iBEC.n56.RELEASE.im4p`**
3. **`IOS6_ROOTFS_KEY`** (72 hex chars):
   - Page: **iPhone 5 (`iPhone5,1`) → iOS 6.1.4 (`10B350`) → Root Filesystem (`048-2939-001.dmg`)**

*(Note: `boot/keys.env` is listed in `.gitignore` and must never be committed.)*

#### 4B. Generate `boot/IM4M.n56` (Signed `N56AP` Ticket: `CPID 0x7000`, `BDID 0x04`)

Because iOS 12.5.x is signed by Apple for the iPhone 6 Plus (`iPhone7,1`), you can automatically fetch a valid `N56AP` SHSH2 blob and convert it to `boot/IM4M.n56` in **one command**:

```bash
./ios6-6plus.sh fetch-im4m
```

Or if you already have a saved `.shsh2` blob for your `iPhone7,1`, import it directly:

```bash
./ios6-6plus.sh fetch-im4m /path/to/your_iPhone7,1.shsh2
```

*(What it verifies: `pyimg4.IM4M` confirms `chip_id == 0x7000` and `board_id == 0x04` before writing `boot/IM4M.n56`.)*

#### 4C. Pre-Build Sanity Check

Verify that `.venv`, `boot/keys.env`, `boot/IM4M.n56`, all 4 `repos/`, all 4 `ipsw/` files, and all 10 tools in `work/tools_bin/` show `[OK]`:

```bash
./ios6-6plus.sh status
```

---

### Step 5 — Build Bootchain, SSH Ramdisk, Audited Kernels & RootFS

*(No iPhone connection needed yet — everything builds locally on Linux.)*

#### 5A. Build Bootchain, SSH Ramdisk, `minimal`/`full` Kernels & 10 N56AP Binaries (~2–4 min, no `sudo`)

```bash
./ios6-6plus.sh build-boot
```

This runs:
1. `scripts/01_extract_n56.py` — Strictly extracts `N56AP` components from `ipsw/` (blocks any `n66`/`n66m` hardware files).
2. `scripts/02_build_bootchain_n56.py` — Decrypts, patches, and packs `iBSS.n56.img4`, `iBEC.n56.ramdisk.img4`, `iBEC.n56.ios6.img4` (LwVM), `iBEC.n56.ios6_gpt.img4` (Clean GPT), and `DeviceTree.n56ap.img4` (`camera-panorama=1`).
3. `scripts/03_build_ramdisk_n56.sh` — Builds the Apple A8 `N56AP` SSH Ramdisk (`out/boot/ramdisk.n56.img4`).
4. `scripts/04a_diff_a8_kernels.py`, `04_patch_kernel_n56.py`, and `05_audit_kernel_n56.py` — Patches both `minimal` (38 patches) and `full` (46 patches) XNU 10.2.1 kernels and enforces **0 errors** across every branch, `ADRP+ADD/LDR` pair, and IMG4 round-trip.
5. `scripts/_build_n56_bins.py` — Cross-compiles & signs (verified `0` bad CodeDirectory hashes) all 10 `N56AP`-specific Mach-O binaries (`SkeuseFullScreen.dylib` v3.7, `N56Display.bundle`, `SkeuseN56Enhancements.dylib`, `SkeuseTorchFix.dylib`, `libA5sLockbot.dylib`, `libA5sInstall.dylib`, `a5s_wifi_link`, `skeuse_tlsd`, native 32-bit BearSSL `n56_apt_http`, and TRUE 4 KB `skeuse_tweaks.dylib`).

#### 5B. Build the Hybrid 3 GB HFSX RootFS (`out/rootfs_n56.dmg`, ~5–8 min, requires `sudo`)

```bash
./ios6-6plus.sh build-rootfs
```

- Automatically downloads & installs Cydia `1.1.30`, Cydia Substrate `0.9.6301`, OpenSSH `6.7p1`, and core utilities into the image, then runs the 8-point independent verifier (`scripts/07_verify_rootfs.py`) which must report **`100% PASS (0 errors)`**.
- Pass `--offline` (`./ios6-6plus.sh build-rootfs --offline`) if building without internet (OpenSSH is still pre-installed).

Confirm all 9 artifacts in `out/` are green before flashing:

```bash
./ios6-6plus.sh status
```

---

### Step 6 — Flash iOS 6.1.4 to iPhone 6 Plus NAND (Erases Device)

> **WARNING:** Flashing completely formats internal NAND and erases all data on the iPhone 6 Plus. Turn OFF **Find My iPhone** first.

Open **3 Terminal tabs** side by side:
- **Tab 1:** Main toolkit commands (`cd ~/ios6-6plus`)
- **Tab 2:** USB multiplexer (`usbmuxd --no-preflight`)
- **Tab 3:** USB SSH tunnel (`iproxy 2222 22`)

#### 6.1 — Enter DFU Mode on iPhone 6 Plus
1. Plug the iPhone 6 Plus directly into a **USB-A** port.
2. Hold **Power + Home for 10 seconds** (the screen turns black at ~7–8 s).
3. At 10 s, **release Power** while continuing to **hold Home for 10 more seconds**.
4. Release Home. The screen must remain **completely black**.

#### 6.2 — Tab 1: Boot the SSH Ramdisk in RAM
```bash
./ios6-6plus.sh ramdisk
```
Wait ~15–25 seconds until the iPhone screen displays:
```text
[SSHRD] Listening on TCP port 22
```

#### 6.3 — Tab 2: Start `usbmuxd --no-preflight` (Leave Running)
```bash
sudo systemctl stop usbmuxd 2>/dev/null || true
sudo pkill -9 -x usbmuxd 2>/dev/null || true
sudo rm -f /var/run/usbmuxd /var/run/usbmuxd.pid
sudo /usr/sbin/usbmuxd -f -v --no-preflight
```

#### 6.4 — Tab 3: Start USB Port Forwarding (Leave Running)
```bash
iproxy 2222 22
```

#### 6.5 — Tab 1: Flash `out/rootfs_n56.dmg` to Internal NAND
```bash
./ios6-6plus.sh flash
```
Verify the pre-flight check confirms `hw.model = N56AP`, `hw.machine = iPhone7,1`, and `rd=md0`, then type **`FLASH-N56AP`** when prompted.

- **If your iPhone 6 Plus is coming from iOS 12 (APFS — most devices):**
  * **Pass 1 (~15 s):** Detects GPT (`EFI PART` at byte 4096), backs up your original GPT to `work/flash_n56/`, performs a non-destructive write-safety check, writes a **Clean GPT** (`disk0s2` = 3200 MiB `SkeuSE_Root`, `disk0s1` = `Data`), verifies read-back, and **automatically reboots** the phone.
  * **Re-enter DFU** → in Tab 1 run `./ios6-6plus.sh ramdisk` *(keep Tabs 2 & 3 running)* → run `./ios6-6plus.sh flash` again (**Pass 2**).
  * **Pass 2 (~6–8 min):** Streams `out/rootfs_n56.dmg` over USB SSH, repacks it on internal NAND into an Apple-native 4 KB-sector `newfs_hfs` HFSX volume, seeds `/private/var`, writes `/private/etc/fstab`, verifies all 5 vital system files, unmounts cleanly, and runs `fsck_hfs -n` to confirm both partitions are `OK`.
- **If your iPhone 6 Plus is already on iOS 10 LwVM (`disk0s1s1`/`disk0s1s2`):** Flashes directly in a single pass.

---

### Step 7 — Daily Tethered Boot (After Every Power-Off)

Because checkm8 (`gaster`) runs from DFU, **booting is tethered** whenever the phone shuts down or restarts. You only need **1 terminal tab** (Tabs 2 & 3 are NOT required just to boot):

1. Put the iPhone 6 Plus into **DFU Mode** (hold Power + Home 10 s → release Power, hold Home 10 s).
2. Run:
   ```bash
   cd ~/ios6-6plus
   ./ios6-6plus.sh boot
   ```
   - **`./ios6-6plus.sh boot`** *(recommended)*: Boots the **FULL** profile (all 46 kernel patches: GPU, Wi-Fi, Bluetooth, Touch Sleep/Wake, Front & Rear Cameras + Flash, M8).
   - **`./ios6-6plus.sh boot-minimal`**: Boots the **MINIMAL** profile (38 kernel patches — rescue / first-boot bring-up without Wi-Fi/Camera).

The booter automatically selects `iBEC.n56.ios6_gpt.img4` (Clean GPT `rd=disk0s2`) or `iBEC.n56.ios6.img4` (LwVM `rd=disk0s1s1`) from `work/flash_n56/active_layout`. Wait ~30–60 seconds (white verbose boot text → Apple logo → iOS 6.1.4 Lock Screen).

---

## Post-Install Maintenance, SSH, 5.5" UI Updates & Logs

### SSH into Live iOS 6.1.4
Default root password is **`alpine`** (change it with `passwd` after first login):

- **Over USB** *(requires Tab 2 `usbmuxd --no-preflight` and Tab 3 `iproxy 2222 22`)*:
  ```bash
  ssh -o HostKeyAlgorithms=+ssh-rsa -o PubkeyAcceptedAlgorithms=+ssh-rsa -p 2222 root@localhost
  ```
- **Over Wi-Fi** *(find the IP in iOS 6 Settings → Wi-Fi → blue `(i)` icon)*:
  ```bash
  ssh -o HostKeyAlgorithms=+ssh-rsa -o PubkeyAcceptedAlgorithms=+ssh-rsa root@<IPHONE_WIFI_IP>
  ```

### Built-in Maintenance Subcommands

```bash
# Open an interactive root SSH shell directly into Live iOS 6 (no known_hosts / algorithm errors):
./ios6-6plus.sh ssh                    # Over USB (localhost:2222 via iproxy 2222 22)
./ios6-6plus.sh ssh <IPHONE_WIFI_IP>   # Over Wi-Fi (port 22, no cable/iproxy needed)

# Repair OpenSSH 6.7p1 on Live iOS 6 (UsePrivilegeSeparation no, StrictModes no, PEM RSA/ECDSA + Ed25519
# host keys, remove duplicate LaunchDaemon plist, auto-install ~/.ssh/id_*.pub):
./ios6-6plus.sh fix-ssh                # Active SSH Ramdisk or Live iOS 6
./ios6-6plus.sh fix-ssh --dfu          # Full DFU flow (boots Ramdisk -> repairs NAND -> unmounts)
./ios6-6plus.sh fix-ssh --inspect      # Read-only diagnosis (sshd.log, sshd_config, keys, plists)

# Install all 122+ modern Mozilla + Apple Root CAs into TrustStore.sqlite3 & fix Keychains (64:0) /
# ConfigurationProfiles (501:501) so Safari certificate/profile installs (e.g. tlsroot.litten.ca) work:
./ios6-6plus.sh fix-certs              # Live iOS 6 (or active SSH Ramdisk)
./ios6-6plus.sh fix-certs --dfu        # Full DFU flow (boots Ramdisk -> repairs NAND -> unmounts)
./ios6-6plus.sh fix-certs --inspect    # Read-only inspection (TrustStore row count, Keychains perms, clock)

# Hot-deploy updated 5.5" SkeuseFullScreen.dylib v3.7 + N56Display.bundle over live USB SSH + Respring (~3 s)
./ios6-6plus.sh ui-fix

# Hot-deploy over Wi-Fi instead of USB
./ios6-6plus.sh ui-fix --host <IPHONE_WIFI_IP> --port 22

# Deploy UI tweak + regenerate PEM OpenSSH host keys from SSH Ramdisk (auto-runs fsck_hfs -fy)
./ios6-6plus.sh ui-fix --ramdisk

# Collect dmesg, syslog, daemon logs, ps aux, launchctl list, hardware IORegistry,
# and the 10 latest crash logs into logs/boot_<timestamp>/
./ios6-6plus.sh logs

# Deploy Native AppSync v2 (libA5sInstall.dylib) + virtual net.angelxwind.appsyncunified 116.0
# shim onto an already-flashed device so Veteris installs cleanly without AppSync conflicts:
./ios6-6plus.sh install-appsync

# Patch N56 AVCaptureSession.plist (disable H4ISP EIS/HDR) if upgrading an older flash
# where recorded videos had audio only and a black screen:
./ios6-6plus.sh fix-video

# Deploy TRUE 4 KB skeuse_tweaks.dylib (fixes WinterBoard/Activator/RocketBootstrap MSHookFunction
# SIGBUS), BearSSL TLS 1.2 /usr/lib/apt/methods/https, 90n56-apt anti-hang config & dead-repo cleanup:
./ios6-6plus.sh fix-cydia              # Live iOS 6 (or active SSH Ramdisk)
./ios6-6plus.sh fix-cydia --dfu        # Full DFU flow (boots SSH Ramdisk -> applies to NAND -> unmounts)
./ios6-6plus.sh fix-cydia --inspect    # Read-only Cydia/APT/lists diagnosis + live HTTPS test
./ios6-6plus.sh fix-cydia --revert     # Restore backed-up stock binaries & remove 90n56-apt

# Rescue black screen / bootloop caused by incompatible Cydia tweaks (e.g. AppSync Unified)
# from SSH Ramdisk WITHOUT reflashing or losing data:
./ios6-6plus.sh rescue --fix          # Quarantines AppSync & cleans caches + fsck_hfs -fy
./ios6-6plus.sh rescue --fix-all      # Quarantines ALL non-stock MobileSubstrate dylibs
./ios6-6plus.sh rescue --inspect      # Read-only diagnosis (recent pkgs, dylibs, skeuse_tweaks.log, crash logs)
```

### Restoring Normal `usbmuxd` When You Are Done
When finished with flashing/USB SSH, press `Ctrl + C` in Tab 3 (`iproxy`) and Tab 2 (`usbmuxd`), then restore the system service:
```bash
sudo systemctl start usbmuxd
```

---

## Restoring Back to Stock iOS 12.5.8

Because checkm8 is tethered and your SecureROM/baseband are never permanently modified, you can return to stock signed **iOS 12.5.8** at any time:
1. Put the iPhone 6 Plus into **DFU Mode**.
2. Restore using **`idevicerestore -e -l`** on Linux (or Finder / iTunes on macOS / Windows).

---

## Bugs & Hardware Issues Resolved (Verified on Real `N56AP`)

Every issue below was encountered during end-to-end Linux build, NAND flashing, and live testing on a physical **iPhone 6 Plus (`iPhone7,1` / `N56AP`)**, root-caused from real device logs/binaries, and permanently fixed in the toolkit:

| # | Issue / Symptom on Hardware | Root Cause | Permanent Fix in Repo |
|---|---|---|---|
| 1 | **Shared 10.2.1 IPSW `N66AP`/`N66mAP` contamination & 16 KB page traps** | `iPhone_5.5_10.2.1_14D27_Restore.ipsw` bundles both `N56AP` (A8, 4 KB) and `N66AP`/`N66mAP` (A9, 16 KB). | Strict `N56AP`-only extractor (`01_extract_n56.py`), true 4 KB kernel (`-use_hwpagesize`, 0 A9 16 KB workarounds), 11/11 4 KB DSC sites restored, and `07_verify_rootfs.py` hard-fail on any `N66`/`N61`/`A9` blob. |
| 2 | **`Invalid B-tree node size` on `fsck_hfs -n` after `dd` of Linux-created DMG** | Linux `mkfs.hfsplus` writes 512-byte-sector HFS+ headers, while Apple A8 NAND exposes 4096-byte logical blocks. | `08_flash_n56.sh` automatically repacks the streamed RootFS on internal NAND into an Apple-native `newfs_hfs -s -v System` volume (`COPYFILE_DISABLE=1 tar`) and verifies clean `fsck_hfs -n`. |
| 3 | **iOS 12 APFS `Permission denied` when writing `/dev/rdisk0s1s1`** | APFS containers expose read-only virtual `disk0s1s1..s3` nodes on the iOS 10 Ramdisk. | `08_flash_n56.sh` detects `EFI PART` at byte 4096, backs up the original GPT, performs a write-safety trial, writes a 2-partition Clean GPT (`disk0s2` Root / `disk0s1` Data), reboots cleanly, and flashes on Pass 2. |
| 4 | **OpenSSH 6.7p1 immediate disconnect (`Connection reset by peer`)** | Modern Linux `ssh-keygen` defaults to OpenSSH private key format, rejected by iOS 6 OpenSSH 6.7p1, or missing `/var/empty`. | Generate RSA/ECDSA host keys with `-m PEM` + create `/var/empty` (`root:wheel 0755`) in `_rootfs_helper_n56.py` and `11_deploy_ui_fix_n56.sh`. |
| 5 | **`mount_hfs: Invalid argument` on Ramdisk after a hard reboot** | Hard-resetting out of iOS 6 leaves the non-journaled HFS+ system partition marked dirty. | `11_deploy_ui_fix_n56.sh` and `12_rescue_cydia_n56.sh` run `/sbin/fsck_hfs -fy` automatically before mounting `/dev/disk0s2` and `/dev/disk0s1`. |
| 6 | **Settings Wi-Fi modal shrinks window to corner & brief 320x480 app-launch flash** | Missing `_applicationFrameForInterfaceOrientation:`, `_setIsClassic:`, and `SBApplication` splash scaling hooks. | Integrated `DoubleSix` screen/modal/splash/keyboard hooks adapted to `360x640pt @3x` into `SkeuseFullScreen.dylib` (`scripts/_build_n56_bins.py`). |
| 7 | **3rd-party games blurry (`1x` non-Retina), narrow, or off-center on 5.5" `@3x` panel** | iOS 6 games check `[UIScreen scale] == 2.0` (falling back to blurry `1x` on `3.0` panels), hardcode `320x568`/`320x480` coordinates, and `+[UIImage imageNamed:]` picks `1x` PNGs when `scale != 2.0`. | `SkeuseFullScreen.dylib` v3.4 adds caller-aware `smart_scale` (`2.0f` only to main game executables in `W==320` `Enlarged 5.5"` mode while `UIKit`/`QuartzCore` and `Full 5.5"` apps stay at native `3.0f` — crisp Retina HD with zero 2/3 black borders), screen-space Portrait/Landscape `zoomed_layer()`, `@2x`-first `pathForResource:ofType:` + `initWithContentsOfFile:` scale clamping, 4-slot 60 FPS `CAEAGLLayer` queue (`skeuse_eagl_queue`), and **`Settings → N56AP Display`** (`N56Display.bundle`, defaulting user apps/games to `Enlarged 5.5"`). |
| 8 | **Settings (`Preferences.app`) instant crash on launch** | `hookPreferencesIconCache()` called `hookPathForResource()` a second time without an idempotency guard, overwriting `originalPathForResource` with itself (infinite recursion). | Added idempotency guards to `hookPathForResource()` & `hookImageFileScale()` and pinned `Preferences.app` to native `Full 5.5"` (`360x640 @3x`). |
| 9 | **Black screen after installing AppSync Unified & Veteris `Depends:` failure** | Third-party `AppSyncUnified-FrontBoard.dylib` conflicts with iOS 6 `SpringBoard`/`installd`; Veteris requires `net.angelxwind.appsyncunified` in `dpkg/status`, and stock `a5s_install.c` rejected unsigned IPAs. | Upgraded `/usr/lib/libA5sInstall.dylib` to **Native AppSync v2** (`installd`-only, interposes `MISValidateSignature` & `MISValidateSignatureAndCopyInfo` for signed + unsigned/Veteris IPAs), registered virtual `net.angelxwind.appsyncunified (116.0)` in `dpkg/status` (`_rootfs_helper_n56.py` & `./ios6-6plus.sh install-appsync`), and added `./ios6-6plus.sh rescue --fix` (filtering `dpkg/status` safely on the Linux host via Python instead of missing Ramdisk `awk`). |
| 10 | **SpringBoard freezes when tapping `X` to delete apps (icons keep jiggling)** | `SpringBoard` blocks its main thread on a semaphore inside `LBGetApplicationDocumentUsageInformation` waiting for iCloud `ubd`, which never replies on no-SEP XNU 10.2.1. | Embedded `n56_uninstall_fix.c` inside `SkeuseFullScreen.dylib` to patch SpringBoard's `_LBGetApplicationDocumentUsageInformation`, `_LBApplicationInfoHasLocalChanges`, and `_LBApplicationInfoHasUbiquitousItems` import pointers so the delete dialog opens in `0 ms`. |
| 11 | **Camera video recording saves `50 KB` audio-only `.MOV` (black video playback)** | `MediaToolbox.framework/N56/AVCaptureSession.plist` retained `hdrSupported=True`, `stabilizationSupported=True`, and `SupportedStabilizationMethod=2` (H4ISP Gyro/EIS), dropping all video frames before `H264H2.videoencoder` (`frames=0`). | Stripped `hdrSupported`, `stabilizationSupported`, and all `SupportedStabilizationMethod` keys in `scripts/_rootfs_helper_n56.py` and added `./ios6-6plus.sh fix-video` for instant on-device patching. |
| 12 | **Native Linux cross-linking & reproducibility gaps** | Needed `MH_BUNDLE` linking for Settings bundles on Linux, `pylzss`/`Pillow`/`zstandard` in `.venv`, real `dyld_shared_cache` dylib resolution, and 1-command IPSW/IM4M/tool setup without macOS. | Added `MH_BUNDLE` support to `scripts/_macho32_ld.py`, pure-Python SHA1+SHA256 ad-hoc signing fallback, real DSC indexing (`573` armv7s + `1,203` arm64) in `07_verify_rootfs.py`, plus `./ios6-6plus.sh download-ipsw`, `fetch-im4m`, and automatic `Legacy-iOS-Kit` binary discovery. |
| 13 | **WinterBoard / Activator / RocketBootstrap `SIGBUS` crash & boot hang (`lsd` / `SpringBoard`)** | DoubleSix's 16 KB `skeuse_tweaks.dylib` aligned `_poke()` to `~0x3fffUL` (16 KB). On N56AP's true 4 KB kernel, 75% of ASLR slides placed `_poke` (`+0x3910`) and `_skeuse_tramp_pool` (`+0x4000`) inside the same 16 KB block, causing `_poke()` to strip `VM_PROT_EXECUTE` from its own code page at `svc #0x80` on the very first `MSHookFunction()` call. | Rebuilt TRUE 4 KB `skeuse_tweaks.dylib` (`scripts/_build_n56_bins.py`): `_poke()` uses exact 4 KB `~0xfffUL` pages (`bfc #0,#0xc`), `_skeuse_tramp_pool` is expanded to 32 KB (1,024 hook slots) and isolated on dedicated 4 KB pages (`0x5000..0xd000`), and `SkeuseFullScreen` is protected in `leave_out()`. Verified live on hardware with WinterBoard, Activator, RocketBootstrap, Flipswitch, Cylinder & KillBackground all running together. |
| 14 | **Cydia APT stalls, modern TLS 1.2 HTTPS repos & `SIGKILL` (signal 9) on self-signed executables** | Stock `apt7-lib` defaulted to HTTP pipelining without hard timeouts, iOS 6 `CFNetwork` only supports TLS 1.0, and pure-Python `adhoc_sign_macho()` had `cd_hdr_sz = 44` instead of `48` (shifting CodeDirectory `hashOffset` by 4 bytes → `SIGKILL` on `execve`). | Fixed `cd_hdr_sz = 48` + enforced per-page SHA1/SHA256 hash verification in `verify_binary()` (`0` bad hashes), built native 32-bit `armv7s` BearSSL TLS 1.2 `n56_apt_http` (`scripts/_n56_apt_http.c`, 6/6 Linux protocol + TLS 1.2 + timeout unit tests passed) for `/usr/lib/apt/methods/https` while preserving stock `/usr/lib/apt/methods/http` + `/etc/apt/apt.conf.d/90n56-apt` (`Timeout 15`, `Pipeline-Depth 0`), and added `./ios6-6plus.sh fix-cydia` (`--dfu`/`--inspect`/`--revert`). |
| 15 | **Live iOS 6 OpenSSH 6.7p1 accepts TCP port 22 then disconnects/errors immediately** | OpenSSH 6.7p1 defaults to `UsePrivilegeSeparation sandbox`, which fails on iOS 6 / XNU 10.2.1 (`chroot`/`sandbox_init`) unless explicitly disabled (as in Saurik's stock `sshd_config`), and lacked an `Ed25519` host key for modern Linux OpenSSH 9.x clients. | Added `UsePrivilegeSeparation no`, `StrictModes no`, `HostKey /etc/ssh/ssh_host_ed25519_key` (+ PEM RSA & ECDSA), and `/var/empty` + `/var/log` creation to `_rootfs_helper_n56.py` and `scripts/14_fix_ssh_n56.sh` (`./ios6-6plus.sh fix-ssh [--dfu]` + `./ios6-6plus.sh ssh`), verified live with instant passwordless ED25519 root shell (`-sh-4.0#`). |
| 16 | **DarkSix (and other iOS 6 themes/tweaks) show blurry app icons & oversized giant Settings icons on 5.5" `@3x`** | Two 3x bugs: (1) iOS 6 UIKit's `-[UIImage initWithContentsOfFile:]` only auto-upgrades `foo.png → foo@2x.png` when `screen.scale == 2.0`, so `DarkSix.dylib` loading `/usr/share/DarkSix/icons/<bundleID>.png` received blurry `57×57` (`1x`) icons instead of crisp `114×114` (`@2x.png`); (2) `skeuse_setup_layout.m`'s `cgImageImage()` used `(caller < 0x10000000u)`, accidentally clamping `DarkSix.dylib`'s native `@3x` (`87×87` px, `scale=3.0`) Settings icons down to `scale=2.0` (`43.5×43.5 pt` giant instead of `29×29 pt`). | Upgraded `SkeuseFullScreen.dylib` to **v3.5** (`scripts/_build_n56_bins.py`): restricted `cgImageImage()` scale clamping to `Preferences.app`'s exact `__TEXT` range `[prefsExeLo, prefsExeHi)`, added universal `@3x`/`@2x~iphone`/`@2x` auto-upgrade + exact scale tagging in `-[UIImage initWithContentsOfFile:]`, and cleared `com.apple.IconsCache` in `11_deploy_ui_fix_n56.sh` (`./ios6-6plus.sh ui-fix`). |
| 17 | **Settings → Brightness & Wallpaper preview squished (even on stock iOS 6), pitch-black clock / darkened mini icons & overly bold `UIActionSheet` ("Set Lock / Home / Both") text under DarkSix** | Three independent bugs found via binary disassembly: (1) `PhotoLibrary.framework`'s `PLIsTallScreen()` checks exact `currentMode.size == (640, 1136)`, returning `FALSE` on `1080×1920`, so `WallpaperPreviewCell` loads 3:2 iPhone 4S overlays (`226×328`) instead of 16:9 `-568h` overlays (`226×385`), vertically squishing both previews and mini Home Screen icons; (2) `DarkSix.dylib` darkens `WallpaperPreviewCell`'s 5 `UIImageView`s via BOTH `UIImageView` hooks AND `-[UITableViewCell layoutSubviews]`'s recursive subview walker (`0x14838 → 0x2c39c → 0x2c0d0 → [v setImage:]` at `0x2c8b8`, which bypasses `skipView()` and re-renders images ≤ 360k px at 1x while darkening/inverting pixels — turning white clock text pitch-black and mini app icons blurry/dark); (3) `DarkSix.dylib`'s `-[UILabel setShadowColor:]` does not exempt `UIActionSheet`/`UIAlertButton` and rewrites the stock white `(0,+1)` button highlight shadow into solid near-black (`white=0.15, alpha=1.0`), doubling every black letter stroke. | Upgraded `SkeuseFullScreen.dylib` to **v3.7** (`n56_wallpaper_darksix_fix.m` in `scripts/_build_n56_bins.py`): hooks `+[UIImage imageNamed:inBundle:]` to map `Wallpaper.bundle` overlays to 16:9 `_2only_-568h` at exact `scale=2.0f` (`113×192.5 pt`) with clean aspect-fit mini icons, promotes `WallpaperPreviewCell`'s 5 preview `UIImageView`s to `UIAlertSafePreviewImageView` (both exempted by DarkSix's `skipView` AND overriding `setImage:`/`setHighlightedImage:`/`setBackgroundColor:` to reject any caller inside `DarkSix.dylib`'s `__TEXT` range `[gDarkSixLo, gDarkSixHi)`), and strips DarkSix's corrupted near-black shadow from dark-text labels inside `UIActionSheet`/`UIAlertButton`. Deploy live via `./ios6-6plus.sh ui-fix`. |
| 18 | **Cannot verify / install TLS root certificates or profiles from `tlsroot.litten.ca` in Safari / Settings** | Two root causes: (1) `/private/var/Keychains/TrustStore.sqlite3` was installed owned by `root:wheel` (`0:0`, `0644`) instead of stock `_securityd:wheel` (`64:0`), blocking `securityd` (`UserName=_securityd`) from writing new certificates/journals into `/private/var/Keychains`; (2) `TrustStore.sqlite3` only shipped 5 root CAs, missing 117+ modern Mozilla Root CAs (`GTS Root R1/R3/R4`, `ISRG Root X2`, `DigiCert G3–G5`, `Sectigo/USERTrust`, `GlobalSign`, `Amazon`, `Microsoft`, `SSL.com`). | Built pure-Python iOS 6 `TrustStore.sqlite3` generator (`scripts/_truststore_n56.py`, verified byte-for-byte against iOS 6 `securityd`'s normalized ASN.1 DER Subject format) merging all **122+ modern Mozilla + Apple Root CAs** while preserving existing user certs, fixed `/private/var/Keychains` (`64:0`) & `/private/var/mobile/Library/ConfigurationProfiles` (`501:501`) ownership in `_rootfs_helper_n56.py`, `07_verify_rootfs.py`, and `./ios6-6plus.sh fix-certs` (`scripts/15_fix_certs_n56.sh`, Live/Ramdisk/`--dfu`/`--inspect` — verified live on hardware with `122` trusted roots). |

---

## Troubleshooting

- **Do NOT install AppSync / AppSync Unified from Cydia (black screen after reboot):**
  * This port **already integrates Native AppSync v2** directly into `installd` (`/usr/lib/libA5sInstall.dylib`, interposing `MISValidateSignature` & `MISValidateSignatureAndCopyInfo` for both signed and unsigned/Veteris 32-bit IPAs) plus registers a virtual `net.angelxwind.appsyncunified (116.0)` package in `dpkg/status` so Cydia packages like **Veteris** install cleanly without pulling conflicting SpringBoard/FrontBoard dylibs.
  * If upgrading an older flash, boot SSH Ramdisk and run `./ios6-6plus.sh install-appsync`.
  * **15-second rescue without reflashing** (if third-party AppSync Unified was installed by mistake): Boot SSH Ramdisk (`./ios6-6plus.sh ramdisk` + Tabs 2 & 3), run `./ios6-6plus.sh rescue --fix`, then re-enter DFU and `./ios6-6plus.sh boot`.
- **`apple_mfi_fastcharge` USB conflict on Linux:** Run `sudo modprobe -r apple_mfi_fastcharge` before running `gaster` or `irecovery`.
- **`iproxy` disconnects immediately (`Connection reset by peer`):**
  1. Ensure `usbmuxd` is running with `--no-preflight` (Tab 2) and restart `iproxy 2222 22` (Tab 3) after switching between Ramdisk and live iOS 6.
  2. OpenSSH 6.7p1 rejects newer OpenSSH private key format — if host keys were generated without `-m PEM`, boot SSH Ramdisk and run `./ios6-6plus.sh ui-fix --ramdisk` to install PEM host keys and `/var/empty`.
- **`mount_hfs: Invalid argument` on Ramdisk after a hard reboot:** Hard-resetting out of iOS 6 leaves non-journaled HFS+ marked dirty. `./ios6-6plus.sh ui-fix --ramdisk` automatically runs `/sbin/fsck_hfs -fy` before mounting.
- **Why Pass 2 repacks RootFS on internal NAND:** Linux `mkfs.hfsplus` writes 512-byte-sector HFS+ headers, whereas Apple's A8 NAND exposes 4096-byte logical blocks (`Invalid B-tree node size` in Apple `fsck_hfs`). `08_flash_n56.sh` solves this automatically by tar-repacking onto an Apple-native `newfs_hfs -s -v System` volume on-device and verifying clean `fsck_hfs -n`.
- **5.5" UI tweaks, per-app game scaling & instant app-uninstall:** `SkeuseFullScreen.dylib` v3 swizzles `-[UIScreen bounds]`, `-[UIScreen _applicationFrameForInterfaceOrientation:]` (preventing modal sheets like Settings Wi-Fi password from shrinking the window), `-[UIApplication _setIsClassic:]`, `SBApplication` launch splash scaling, global `@2x` resource/scale fixes across all 3x apps, 4-slot 60 FPS `CAEAGLLayer` queues, and patches SpringBoard's `LBGetApplicationDocumentUsageInformation` import so tapping the `X` delete badge opens the uninstall alert immediately. Fixed 4" system apps (`Calculator`, `MobileNotes`, `Compass`, `Weather`) and all 3rd-party user apps/games default to **`Enlarged 5.5"`** (`320x568` / `320x480` zoomed cleanly to fill `360x640` in both Portrait and Landscape), while `Cydia` and `Veteris` default to **`Full 5.5"`** — customizable per app anytime in **`Settings → N56AP Display`**.

---

## Repository Structure

```text
ios6-6plus/
├── ios6-6plus.sh                     # Unified CLI & interactive menu (20 workflows + gui)
├── ios6-6plus-gui.sh                 # Native GTK3 + VTE Desktop GUI launcher
├── iOS6-6Plus-Toolkit.desktop        # Double-click folder launcher (no terminal needed; XFCE/Cinnamon/GNOME)
├── gui/                              # Minimalist Light-only, Bilingual (EN default / VI) GTK3 + 3-tab VTE Desktop App
│   ├── app.py                        # Main Gtk.ApplicationWindow, HeaderBar (Guide + EN/VI toggle) & compact sidebar
│   ├── icon.png                      # Iconic iOS 6 logo application icon (256x256 RGBA)
│   ├── icon.svg                      # Fallback vector icon
│   ├── i18n.py                       # Complete English (default) and Vietnamese UI localization
│   ├── guide_dialog.py               # Interactive 9-stage step-by-step Beginner Guide window
│   ├── guide_content.py              # Bilingual zero-to-SpringBoard walkthrough (expected outputs, pitfalls & actions)
│   ├── pages.py                      # 7 pages: Overview, Boot & SSH, Setup, Build, Flash, Repair, Credits
│   ├── terminal_dock.py              # 3-tab embedded light interactive VTE terminals (Console, usbmuxd, iproxy)
│   ├── backend.py                    # Read-only workspace, IPSW, keys, artifacts & USB daemon scanner
│   └── theme.py                      # Clean minimalist Light-only GTK3 CSS stylesheet
├── README.md                         # Full technical & step-by-step installation guide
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
    ├── 11_deploy_ui_fix_n56.sh       # Live / Ramdisk deployer for 5.5" UI v3.7, N56Display & SSH PEM keys
    ├── 12_rescue_cydia_n56.sh        # Non-destructive Cydia tweak / AppSync rescuer & video/appsync fixer
    ├── 13_fix_cydia_n56.sh           # Live / Ramdisk / --dfu deployer for 4 KB skeuse_tweaks + BearSSL HTTPS + APT tuning
    ├── 14_fix_ssh_n56.sh             # Live / Ramdisk / --dfu OpenSSH 6.7p1 repair (UsePrivilegeSeparation no + Ed25519/PEM keys)
    ├── 15_fix_certs_n56.sh           # Live / Ramdisk / --dfu 122+ modern Root CA TrustStore + Keychains (64:0) & profiled fix
    ├── _truststore_n56.py            # Pure-Python iOS 6 securityd TrustStore.sqlite3 generator & DER Subject normalizer
    ├── _n56_apt_http.c               # Native 32-bit armv7s BearSSL TLS 1.2 HTTP/HTTPS APT acquisition method
    ├── _macho32_ld.py                # Pure-Python armv7s Mach-O 32-bit linker (DYLIB/EXECUTE/BUNDLE)
    ├── _build_n56_bins.py            # Native Linux cross-compiler & CS verifier for 10 N56AP Mach-O binaries
    ├── _ramdisk_helper_n56.py        # SSH Ramdisk Mach-O compatibility & libiconv helper
    └── _rootfs_helper_n56.py         # Selective A8 overlay + pure N56AP firmware + 5.5" UI assembler
```

---

## Author, Credits & Acknowledgments

- **Project Owner & Maintainer:** **`akhoa1410`** ([`github.com/akhoa1410/ios6-6plus`](https://github.com/akhoa1410/ios6-6plus)) — real-hardware testing, bring-up, debugging, and packaging on iPhone 6 Plus (`N56AP`) + Linux Mint x86_64.
- **AI Engineering Assistance:** Built with heavy engineering assistance from **Antigravity** (Google DeepMind) — honestly, being broke and not owning a Mac/Xcode made relying on it essential to port, debug, and audit everything natively on Linux.

This port builds directly upon the foundational research and open-source work of:
- **[Skeuse](https://github.com/KiwiOnGit/Skeuse)** (KiwiOnGit) — iOS 6.1.4 on XNU 10.2.1 architecture, `skeuse_mtlcd`, `skeuse_tlsd`, `@3x` artwork/layout fixes, `hfsx`, `skeuse_gpt.py`.
- **[DoubleSix](https://github.com/Edqsws/DoubleSix)** (calvinkNT & Edqsws Linux port) — Apple A8 (`T7000`) PowerVR GX6450 graphics stack, `IMX237` Athena camera plugin, FFmpeg H.264 decoder, and modal/splash/keyboard/app layout tweaks.
- **[n0ir](https://github.com/Dani-error/n0ir)** (Dani-error) — Apple A8 (`n102ap`) kernel & firmware reference, Darwin SDK headers, and no-SEP tooling.
- **[ios6-iphone5s](https://github.com/RosemGuy/ios6-iphone5s)** (RosemGuy) — Native Linux workflow, `cache_4k_5s.py` 4 KB page-size restoration, `libA5sLockbot`, `libA5sInstall`, and `a5s_wifi_link`.
- **[Legacy-iOS-Kit](https://github.com/LukeZGD/Legacy-iOS-Kit)** (LukeZGD) — Prebuilt Linux x86_64 DFU/IMG4/iBoot/TSS binaries and `sshtars`.
- **Core Tooling & Libraries:** `checkm8` (axi0mX), `gaster` (0x7ff), `libirecovery` / `libimobiledevice` / `usbmuxd`, `img4lib` (xerub), `img4tool` (tihmstar), `ldid` (saurik / ProcursusTeam), `KPlooshFinder` (plooshi), **BearSSL** (Thomas Pornin), Cydia & Cydia Substrate (saurik), OpenSSH, LLVM `clang`/`ld64.lld`, `pyimg4`, `Capstone`, `LIEF`, `Keystone`, `GTK3`/`VTE`.

---

## License

Licensed under the **GNU General Public License v2.0 or later** (`GPL-2.0-or-later`). See [LICENSE](LICENSE) for full details.
