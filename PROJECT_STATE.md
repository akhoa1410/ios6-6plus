# PROJECT_STATE — iOS 6.1.4 on iPhone 6 Plus (`iPhone7,1` / `N56AP`)

## Current Status: COMPLETE & VERIFIED ON REAL HARDWARE (Public Release Ready)
Last updated: 2027-01-02 01:23 (+07:00)

---

### 1. Completed Milestones (0 Audit Errors)

- **Phase 0 & Phase 1 (Bootchain & SSH Ramdisk — PASS on hardware):**
  * Extracted strict `N56AP`-only components from `iPhone_5.5_10.2.1_14D27_Restore.ipsw` (`0` `n66`/`n66m` contamination).
  * Built & signed `iBSS.n56.img4`, `DeviceTree.n56ap.img4` (with `camera-panorama = 1`), `iBEC.n56.ramdisk.img4`, `iBEC.n56.ios6.img4` (LwVM `rd=disk0s1s1`), `iBEC.n56.ios6_gpt.img4` (Clean GPT `rd=disk0s2`), and `ramdisk.n56.img4`.
- **Phase 2 (XNU 10.2.1 Kernel Port — PASS, `0 errors`):**
  * True **4 KB Hardware Page Size** (`-use_hwpagesize`, `page_shift = 12`); zero A9 16 KB workarounds, zero `iomfb_pa` hacks.
  * Pure-Python no-SEP (`AppleKeyStore` stub + `IOAESAccelerator` 32-bit/`0x835`/`0xbb8` FairPlay) + selective A8 `DoubleSix` improvements (`grade_binary_prefer32`, `taskname_for_pid_euid`, `ioaes_bb8_fairplay`, `iosurf_planes64`).
  * Audited with `scripts/05_audit_kernel_n56.py`:
    - `minimal` (`38` patch groups, `462` words, `104/104` branches, byte-exact IMG4 round-trip) → **`0 errors`**.
    - `full` (`46` patch groups, `845` words, `209/209` branches, byte-exact IMG4 round-trip) → **`0 errors`**.
- **Phase 3 (Hybrid iOS 6.1.4 + Pure `N56AP` RootFS — PASS, `0 errors`):**
  * Built `out/rootfs_n56.dmg` (`3,072 MiB` HFSX case-sensitive, SHA256 `fc3316b376b7bdfb7d00389147d523b130a031bd1d0f6f35b8d823afb4cf8a26`).
  * Verified via `scripts/07_verify_rootfs.py`: `0` forbidden `N66`/`N61`/`A9` files, `20/20` critical Mach-Os valid, `11/11` 4 KB `dyld_shared_cache_armv7s` sites restored, board ID `N56\0` verified (`CoreLocation`, `CoreMotion`, `locationd`, `VirtualAudio`), `100%` dylib dependencies resolved (`573` armv7s + `1,203` arm64 DSC), `208/208` plists parsed cleanly → **`0 errors`**.
- **Phase 4 (Flash, Tethered Boot & Live Hardware Verification — PASS):**
  * Flashed to a physical **iPhone 6 Plus (`N56AP`, 16 GB)** via Clean GPT (`disk0s2` = 3.2 GB Apple-native `newfs_hfs` System, `disk0s1` = 12.6 GB Data, `fsck_hfs -n` OK).
  * Booted `minimal` and `full` profiles cleanly to iOS 6.1.4 SpringBoard: Touch (incl. sleep/wake), Wi-Fi (`BCM4345 Barbera`), Bluetooth (`BCM4345B0 Barbera`), Front & Rear Cameras (`IMX237`/`IMX190` Athena ISP), GPU PowerVR GX6450, Cydia, and OpenSSH all verified working.
  * Upgraded `SkeuseFullScreen.dylib` to **v2** (`58,192 B` after `ldid -S`, `360x640pt @3x` modal `_applicationFrameForInterfaceOrientation:` fix, launch splash scaling, `@3x` keyboard & app layouts, `@3x` artwork/Photos hooks, and SpringBoard `LBGetApplicationDocumentUsageInformation` instant app-uninstall fix — verified instant delete popup on real hardware) and deployed via `scripts/11_deploy_ui_fix_n56.sh --ramdisk` alongside PEM OpenSSH host keys.
- **Packaging & Public GitHub Release — COMPLETE:**
  * Unified all setup, build, flash, boot, UI hotfix, and debugging workflows into `./ios6-6plus.sh` (including automated 4-IPSW downloader `download-ipsw`, automatic `N56AP` IM4M generator `fetch-im4m`, and automatic `Legacy-iOS-Kit` Linux x86_64 tool discovery).
  * Fixed camera video recording black-screen/audio-only issue by stripping `hdrSupported`, `stabilizationSupported`, and all `SupportedStabilizationMethod=2` (H4ISP Gyro/EIS) keys from `MediaToolbox.framework/N56/AVCaptureSession.plist` in both `scripts/_rootfs_helper_n56.py` and `./ios6-6plus.sh fix-video` — verified working with full H.264 video + audio recording and playback on real hardware.
  * Integrated **Native AppSync v2** directly into `installd` (`work/n56_bins/libA5sInstall.dylib`, interposing `MISValidateSignature` & `MISValidateSignatureAndCopyInfo` for both signed and unsigned/Veteris 32-bit IPAs) + virtual `net.angelxwind.appsyncunified (116.0)` Cydia shim in both `scripts/_rootfs_helper_n56.py` and `./ios6-6plus.sh install-appsync`.
  * Added non-destructive SSH Ramdisk Cydia rescue tool (`scripts/12_rescue_cydia_n56.sh` / `./ios6-6plus.sh rescue`) and verified it on real hardware recovering cleanly from an AppSync Unified black screen without reflashing.
  * Published clean English public repository at `https://github.com/akhoa1410/ios6-6plus` (`GPL-2.0-or-later`, zero Apple blobs/keys/personal paths).

---

### 2. Verified Artifacts & SHA256 Checksums

| File | Size | SHA256 | Role |
|---|---:|---|---|
| `out/rootfs_n56.dmg` | `3,072 MiB` | `fc3316b376b7bdfb7d00389147d523b130a031bd1d0f6f35b8d823afb4cf8a26` | Hybrid iOS 6.1.4 + N56AP RootFS (Audit `0 errors`) |
| `out/boot/iBSS.n56.img4` | `177,901 B` | `19fbd316ad0f624ecd4b2962b2d5ac3d3565944c089bafd35b523340fac0bb52` | Stage-1 bootloader (`n56`) |
| `out/boot/iBEC.n56.ios6.img4` | `636,653 B` | `8fe72ed1cbd4a9b5931716573de3ab74a48eb6879a19fc133118e061e3bb63e0` | iOS 6 bootloader — LwVM (`rd=disk0s1s1`, `-use_hwpagesize`) |
| `out/boot/iBEC.n56.ios6_gpt.img4` | `636,653 B` | `ac61f4ff695459f93c12df847e8dcb3c22475302b42fede63de3de9deeb538db` | iOS 6 bootloader — Clean GPT (`rd=disk0s2`, `-use_hwpagesize`) |
| `out/boot/DeviceTree.n56ap.img4` | `124,551 B` | `1b0bf355d0fe89e96eef06cb5a81fb1012644ffcdd5b06e117005b4627f3b1ad` | Pure `n56ap` DeviceTree (`camera-panorama=1`) |
| `out/boot/ramdisk.n56.img4` | `100,669,168 B` | `8b996f27dbc698df86e101ca7753cccc4c20b7ef3bee97392dc8d395ff1a86c0` | Apple A8 `n56ap` SSH Ramdisk |
| `out/boot/kernelcache.n56.minimal.img4` | `12,373,148 B` | `e80507fb6c8c1348f5118ef7e05e090fcf840b8b9bd7973e11303156524011eb` | Minimal iOS 6 kernel (`38` patches, `0 errors`) |
| `out/boot/kernelcache.n56.full.img4` | `12,374,120 B` | `7ef4d3144271295efaf9806e047ebbafb47515ec7061a3bddd3f365ee741ec9e` | Full iOS 6 kernel (`46` patches, `0 errors`) |
| `work/n56_bins/SkeuseFullScreen.dylib` | `58,192 B` | `0904eaf66517e3f7b7cac16d1b7ad609b485764bf219f484006bac29d66c7c58` | 5.5" `360x640pt @3x` UI tweak v2 + instant `X` app-uninstall fix |
| `work/n56_bins/libA5sInstall.dylib` | `15,248 B` | `05b3ff8fea1debf57b7c8ebecec1a877690400889d9c3e5bbdbcea20d75f5bd6` | Native AppSync v2 (`installd`-only, signed & unsigned/Veteris IPAs) |
