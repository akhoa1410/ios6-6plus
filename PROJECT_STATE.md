# PROJECT_STATE — iOS 6.1.4 on iPhone 6 Plus (`iPhone7,1` / `N56AP`)

## Current Status: COMPLETE & VERIFIED ON REAL HARDWARE (All Subsystems + Fresh Installer Unified)
Last updated: 2027-01-02 21:35 (+07:00)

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
- **Phase 4 (Flash, Tethered Boot & Live Hardware Bring-up — ALL VERIFIED):**
  * Flashed to a physical **iPhone 6 Plus (`N56AP`, 16 GB)** via Clean GPT (`disk0s2` = 3.2 GB Apple-native `newfs_hfs` System, `disk0s1` = 12.6 GB Data, `fsck_hfs -n` OK).
  * Verified live on hardware: PowerVR GX6450 GPU, 5.5" `1080x1920` (`360x640pt @3x`) UI, Touch (incl. sleep/wake), Wi-Fi (`BCM4345 Barbera`), Bluetooth (`BCM4345B0 Barbera`), Front & Rear Cameras (`IMX237`/`IMX190` Athena ISP + flash), H.264 Video Recording & Playback, Cydia, Veteris, 3rd-party Retina HD games at 60 FPS, instant `X` app deletion, and OpenSSH.
- **Post-Bring-up Hardware Bug Fixes Confirmed on Device:**
  1. **Native AppSync v2 + Veteris Cydia Shim:** Upgraded `/usr/lib/libA5sInstall.dylib` (`installd`-only, signed + unsigned/Veteris IPAs) + virtual `net.angelxwind.appsyncunified (116.0)` dpkg entry + non-destructive Ramdisk rescuer (`scripts/12_rescue_cydia_n56.sh` / `./ios6-6plus.sh rescue` & `install-appsync`).
  2. **Instant `X` App-Uninstall Fix (`0 ms`):** Patched SpringBoard's `LBGetApplicationDocumentUsageInformation`, `LBApplicationInfoHasLocalChanges`, and `LBApplicationInfoHasUbiquitousItems` imports inside `SkeuseFullScreen.dylib` to eliminate the `ubd` semaphore freeze while icons jiggled.
  3. **Camera H.264 Video Recording Fix:** Stripped `hdrSupported`, `stabilizationSupported`, and all `SupportedStabilizationMethod=2` (H4ISP Gyro/EIS) keys from `MediaToolbox.framework/N56/AVCaptureSession.plist` in both `_rootfs_helper_n56.py` and `./ios6-6plus.sh fix-video` (fixing `frames=0` / audio-only `50 KB` `.MOV`).
  4. **Full 5.5" Display, Game Sharpness, 16:9 Wallpaper Preview & DarkSix Compatibility (`SkeuseFullScreen.dylib` v3.7 + `N56Display.bundle`):**
     - Added caller-aware `smart_scale` (`2.0f` only for main game/app binaries in `W==320` `Enlarged 5.5"` mode while `UIKit`/`QuartzCore` and `Full 5.5"` apps stay native `3.0f` — crisp Retina HD games with full edge-to-edge 1080x1920 scaling and zero black borders).
     - Fixed screen-space Portrait/Landscape `zoomed_layer()` matrix, extended `@2x`-first `pathForResource:ofType:` + universal `@3x`/`@2x` auto-upgrade & exact scale tagging in `initWithContentsOfFile:` (fixes blurry `57x57` DarkSix/tweak app icons on 3x panels), restricted `Preferences` `cgImageImage()` scale clamping to `Preferences.app`'s exact `__TEXT` range (fixes oversized `43.5pt` DarkSix `@3x` Settings row icons → crisp `29x29pt`), added `n56_wallpaper_darksix_fix.m` (maps `Wallpaper.bundle` overlays to 16:9 `_2only_-568h` at exact `scale=2.0f` to fix stock & DarkSix squished Settings → Brightness & Wallpaper previews, protects `WallpaperPreviewCell`'s 5 `UIImageView`s via `UIAlertSafePreviewImageView` blocking BOTH DarkSix's `UIImageView` hook AND `UITableViewCell` recursive darkener `0x2c39c -> 0x2c8b8` via exact `DarkSix.dylib __TEXT` caller guard, and strips DarkSix's corrupted near-black shadow from dark-text `UIActionSheet`/`UIAlertButton` labels so "Set Lock Screen / Home Screen / Both" renders crisp stock weight), added 4-slot 60 FPS `CAEAGLLayer` queue (`skeuse_eagl_queue`), `panorama`, `googlemaps`, `savefield`, and compiled **`Settings → N56AP Display`** (`N56Display.bundle`, `MH_BUNDLE` via `scripts/_macho32_ld.py`) with `Enlarged 5.5"` set as default for all 3rd-party games/apps.
  5. **Cydia Anti-Hang, Modern TLS 1.2 HTTPS Method, Ad-Hoc Signer Fix & TRUE 4 KB `skeuse_tweaks.dylib` (`n56_apt_http` + `skeuse_tweaks.dylib` + `scripts/13_fix_cydia_n56.sh` — VERIFIED ON DEVICE):**
     - **Root-caused `MSHookFunction` `SIGBUS` crash (WinterBoard / Activator / RocketBootstrap / Flipswitch):** DoubleSix's 16 KB `skeuse_tweaks.dylib` used `~0x3fffUL` (16 KB) in `_poke()`. On N56AP's true 4 KB kernel, 75% of ASLR slides placed `_poke` (`+0x3910`) and `_skeuse_tramp_pool` (`+0x4000`) inside the same 16 KB window, causing `_poke()` to strip `VM_PROT_EXECUTE` from its own code page at `svc #0x80` and immediately die with `SIGBUS` at `+0x3914`.
     - Rebuilt `work/n56_bins/skeuse_tweaks.dylib` (`61,440 B`, TRUE 4 KB `bfc #0,#0xc` in `_poke()`, 32 KB = 1,024-slot `_skeuse_tramp_pool` isolated at `0x5000..0xd000`, `SkeuseFullScreen` protected in `leave_out()`).
     - Fixed pure-Python `adhoc_sign_macho()` CodeDirectory header size bug (`cd_hdr_sz` `44 → 48` bytes matching `>IIIIIIIIIBBBBII`) and added strict per-page SHA1/SHA256 hash verification in `verify_binary()` (`0` bad hashes across all 10 rebuilt N56AP binaries).
     - Built native **32-bit `armv7s`** `/usr/lib/dyld` BearSSL TLS 1.2 HTTPS APT method (`scripts/_n56_apt_http.c` → `work/n56_bins/n56_apt_http`, `362,576 B`, `0` audit errors, passed 6/6 Linux protocol + TLS 1.2 + chunked + redirect + 304 + 3s stall-timeout tests) deployed to `/usr/lib/apt/methods/https` while preserving stock `/usr/lib/apt/methods/http` + `/etc/apt/apt.conf.d/90n56-apt` (`Timeout 15`, `Pipeline-Depth 0`, `Retries 1`).
     - Integrated both into `scripts/_rootfs_helper_n56.py` + `./ios6-6plus.sh fix-cydia` (`scripts/13_fix_cydia_n56.sh`, supports Live iOS 6, active Ramdisk, `--dfu`, `--inspect`, `--revert`).
  6. **Live iOS 6 OpenSSH 6.7p1 Permanent Fix (`scripts/14_fix_ssh_n56.sh` + `./ios6-6plus.sh fix-ssh` & `ssh` — VERIFIED ON DEVICE):**
     - Added `UsePrivilegeSeparation no` (prevents OpenSSH 6.7p1 `sandbox`/`chroot` immediate disconnect on XNU 10.2.1), `StrictModes no`, `HostKey /etc/ssh/ssh_host_ed25519_key` (+ PEM RSA & ECDSA), duplicate `/Library/LaunchDaemons/com.openssh.sshd.plist` cleanup, `/var/empty` + `/var/log` setup, and automatic `~/.ssh/id_*.pub` installation into `/var/root/.ssh/authorized_keys`.
     - Verified live on hardware: instant passwordless ED25519 root shell (`-sh-4.0#`) via `./ios6-6plus.sh ssh`.
  7. **Modern 122+ Root CA TrustStore & Safari/Profile Certificate Install Fix (`scripts/_truststore_n56.py` + `scripts/15_fix_certs_n56.sh` + `./ios6-6plus.sh fix-certs` — VERIFIED ON DEVICE):**
     - Root-caused `tlsroot.litten.ca` "Unable to Verify / Cannot Install": `/private/var/Keychains/TrustStore.sqlite3` was previously owned by `root:wheel (0:0)` (unwritable by `_securityd` UID `64`, whereas `keychain-2.db` and `caissuercache.sqlite3` are `_securityd:wheel 64:0`) and shipped only 5 Root CAs (missing 117+ modern Mozilla roots).
     - Built pure-Python iOS 6 `TrustStore.sqlite3` generator (`scripts/_truststore_n56.py`, verified 5/5 byte-for-byte against iOS 6 `securityd` normalized DER Subject + unrestricted `tset` plist) merging all **122+ modern Mozilla + Apple Root CAs** (`ISRG X1/X2`, `DigiCert G2–G5`, `GTS Root R1/R3/R4`, `Apple Root CA G2/G3`, `Sectigo/USERTrust`, `GlobalSign`, `Amazon`, `Microsoft`, `SSL.com`) while preserving user certs, fixed `/private/var/Keychains` (`64:0`) & `/private/var/mobile/Library/ConfigurationProfiles` (`501:501`) ownership in `_rootfs_helper_n56.py`, `07_verify_rootfs.py`, and `./ios6-6plus.sh fix-certs` (Live / Ramdisk / `--dfu` / `--inspect`, verified live on hardware).
- **Packaging, Native GTK3 Desktop GUI & Public GitHub Release — COMPLETE:**
  * Unified all 21 workflows into `./ios6-6plus.sh` (`gui`, `setup`, `download-ipsw`, `fetch-im4m`, `build-boot`, `build-rootfs`, `ramdisk`, `flash`, `boot`, `boot-minimal`, `ui-fix`, `install-appsync`, `fix-video`, `fix-cydia`, `fix-ssh`, `fix-certs`, `ssh`, `rescue`, `logs`, `usb-help`, `status`).
  * Unified all live-verified hardware fixes directly into the fresh RootFS installer & auditor (`scripts/_rootfs_helper_n56.py`, `scripts/07_verify_rootfs.py`, `scripts/05_audit_kernel_n56.py`, `scripts/11_deploy_ui_fix_n56.sh`): mandatory TRUE 4 KB `skeuse_tweaks.dylib`, mandatory 32-bit `armv7s` BearSSL HTTPS (`n56_apt_http`) + `90n56-apt` + dead legacy repo filtering, duplicate `/Library/LaunchDaemons/com.openssh.sshd.plist` removal + `UsePrivilegeSeparation no` + Ed25519/PEM keys, standalone `05_audit_kernel_n56.py --profile all` and standalone `sudo ./.venv/bin/python3 scripts/07_verify_rootfs.py` read-only DMG verification.
  * Built minimalist Light-only, Bilingual (**English default** / live **EN | VI** switcher) native Linux GTK3 + VTE Desktop GUI with iconic iOS 6 logo (`gui/icon.png`), portable double-click folder launcher (`iOS6-6Plus-Toolkit.desktop`), ultra-compact sidebar tabs, interactive 9-stage **Beginner Guide** with 32 verified one-click Run-For-Me step actions (`gui/{app,i18n,guide_dialog,guide_content,pages,terminal_dock,backend,theme}.py`), 7 workflow pages (incl. *Credits*), `10s+10s` DFU timer, 3-tab light VTE terminal dock (`Console`, `usbmuxd`, `iproxy`), and trusted Desktop/Menu shortcut installer.
  * Note on local `out/rootfs_n56.dmg`: existing local DMG (`fc3316b3...`) predates the Jan 2 Cydia 4 KB + BearSSL HTTPS + OpenSSH `UsePrivilegeSeparation no` updates (already live-applied on device); run `./ios6-6plus.sh build-rootfs` anytime to regenerate a fresh DMG containing all Jan 2 fixes baked in.
  * Public English repository: `https://github.com/akhoa1410/ios6-6plus` (`GPL-2.0-or-later`, zero Apple blobs/keys/personal paths).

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
| `work/n56_bins/SkeuseFullScreen.dylib` | `72,560 B` | `6766a9cd7c4355cabb5b350f521d7bea0452979d969aeaf75fa0ea751f02bdbb` | 5.5" UI v3.7 (`@3x` + Retina `@2x` game scaler + DarkSix/tweak `@3x`/`@2x` icon fix + 16:9 Wallpaper Preview & full DarkSix `0x2c39c`/`UIActionSheet` guard + 60 FPS GL + instant `X` uninstall, `0` bad CS hashes) |
| `work/n56_bins/N56Display.bundle/N56Display` | `26,672 B` | `e9c98e4b914a478e59e53d8414e7bd7d5d34a619956a123254a99e3d5447e091` | `Settings → N56AP Display` PreferenceBundle (`MH_BUNDLE`, `0` bad CS hashes) |
| `work/n56_bins/libA5sInstall.dylib` | `15,248 B` | `3264879ff04d19ef97d2eda790c69b99a38f293690e784377f772bece45003a9` | Native AppSync v2 (`installd`-only, signed & unsigned/Veteris IPAs, `0` bad CS hashes) |
| `work/n56_bins/n56_apt_http` | `362,576 B` | `ad3d95f3c93bc17320c80804210cde96ffdd2a1054118c5bad8d60c30a85ca03` | Native 32-bit `armv7s` BearSSL HTTPS TLS 1.2 APT method (`0` bad CS hashes) |
| `work/n56_bins/skeuse_tweaks.dylib` | `61,440 B` | `85b3dd1694c601df65c644bd9b4e54ef6c2b678adac996031db791a4db7bbe92` | TRUE 4 KB N56AP tweak loader (`_poke` 4 KB + 32 KB isolated pool, `0` bad CS hashes) |
