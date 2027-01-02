#!/usr/bin/env python3
"""
scripts/_build_n56_bins.py
Bien dich toan bo binary/dylib dac thu cho iPhone 6 Plus (iPhone7,1 / N56AP) tren Linux Mint x86_64:
- Khong dung bat ky lenh doc quyen macOS nao (xcrun, codesign, plutil, otool).
- Dung /usr/bin/clang + scripts/_macho32_ld.py (armv7s iOS 6.0) + ld64.lld (arm64 iOS 10.0) + ldid -S.
- Xac minh moi binary xuat ra bang `lief` (magic, arch, LC_ID_DYLIB / LC_LOAD_DYLINKER, code signature).

San pham tai work/n56_bins/:
  1. SkeuseFullScreen.dylib       (armv7s, 5.5" 360x640pt @3x cho N56AP + 6 module layout .m)
  2. SkeuseN56Enhancements.dylib  (armv7s, sbfix/enhancements/maps/music/eagl_queue/panorama)
  3. SkeuseTorchFix.dylib         (armv7s, fix den flash khi quay video tren mediaserverd)
  4. libA5sLockbot.dylib          (armv7s, on dinh USB/lockdownd da dich vu)
  5. libA5sInstall.dylib          (armv7s, cai .ipa 32-bit tu ky qua USB)
  6. a5s_wifi_link                (armv7s, kiem tra lien ket en0 cho a5s_wifi_dhcp.sh)
  7. skeuse_tlsd                  (arm64 /usr/lib/dyld64, BearSSL modern TLS 1.2 daemon)
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import lief  # type: ignore
from _macho32_ld import link_macho32, write_sdk_overlay

CLANG = str(ROOT / "work/tools_bin/clang") if (ROOT / "work/tools_bin/clang").exists() else "clang"
LD64_LLD = str(ROOT / "work/tools_bin/ld64.lld") if (ROOT / "work/tools_bin/ld64.lld").exists() else "ld64.lld"
def _find_ldid() -> str | None:
    for cand in (ROOT / "work/tools_bin/ldid", Path("/usr/bin/ldid"), Path("/usr/local/bin/ldid")):
        if cand.exists() and os.access(cand, os.X_OK):
            return str(cand)
    p = shutil.which("ldid")
    return p if p and os.access(p, os.X_OK) else None


LDID = _find_ldid()


def adhoc_sign_macho(path: Path, identifier: str | None = None, entitlements: bytes | None = None) -> None:
    """Ky ad-hoc Mach-O (32-bit hoac 64-bit) bang ldid neu co, nguoc lai tao SuperBlob LC_CODE_SIGNATURE chuan SHA1+SHA256."""
    if LDID:
        if entitlements:
            with tempfile.NamedTemporaryFile(delete=False) as tf:
                tf.write(entitlements)
                ent_path = tf.name
            try:
                run([LDID, f"-S{ent_path}", str(path)])
            finally:
                os.unlink(ent_path)
        else:
            run([LDID, "-S", str(path)])
        return

    # Pure-Python Apple ad-hoc signer (CSMAGIC_EMBEDDED_SIGNATURE + SHA1 & SHA256 CodeDirectory)
    b = bytearray(path.read_bytes())
    magic = struct.unpack_from("<I", b, 0)[0]
    if magic == 0xFEEDFACE:
        is64, hdr_sz, seg_cmd = False, 28, 0x1
    elif magic == 0xFEEDFACF:
        is64, hdr_sz, seg_cmd = True, 32, 0x19
    else:
        raise RuntimeError(f"adhoc_sign_macho: unsupported magic 0x{magic:08x}")

    ncmds, sizeofcmds = struct.unpack_from("<II", b, 16)
    off = hdr_sz
    linkedit_off = None
    cs_cmd_off = None
    min_sect_off = len(b)
    for _ in range(ncmds):
        cmd, sz = struct.unpack_from("<II", b, off)
        if cmd == seg_cmd:
            segname = bytes(b[off + 8 : off + 24]).split(b"\0", 1)[0]
            if segname == b"__LINKEDIT":
                linkedit_off = off
            else:
                nsects = struct.unpack_from("<I", b, off + (64 if is64 else 48))[0]
                s_off = off + (72 if is64 else 56)
                s_sz = 80 if is64 else 68
                for _i in range(nsects):
                    fo = struct.unpack_from("<I", b, s_off + (48 if is64 else 40))[0]
                    if fo > 0:
                        min_sect_off = min(min_sect_off, fo)
                    s_off += s_sz
        elif cmd == 0x1D:  # LC_CODE_SIGNATURE
            cs_cmd_off = off
        off += sz

    assert linkedit_off is not None, f"{path}: missing __LINKEDIT"
    if cs_cmd_off is not None:
        old_dataoff = struct.unpack_from("<I", b, cs_cmd_off + 8)[0]
        del b[old_dataoff:]
    code_limit = (len(b) + 15) & ~15
    if len(b) < code_limit:
        b.extend(b"\0" * (code_limit - len(b)))

    ident = (identifier or path.name).encode("utf-8") + b"\0"
    page_shift = 12
    page_size = 1 << page_shift
    n_code_slots = (code_limit + page_size - 1) // page_size

    def make_cd(hash_type: int, hash_len: int, hash_fn, ent_hash: bytes | None) -> bytes:
        n_special = 5 if ent_hash else 0
        cd_fmt = ">IIIIIIIIIBBBBII"
        cd_hdr_sz = struct.calcsize(cd_fmt)  # 48 bytes (version 0x20001 w/ scatterOffset)
        ident_off = cd_hdr_sz
        hash_off = ident_off + len(ident) + n_special * hash_len
        hashes = bytearray()
        if n_special:
            # slots -5 (entitlements), -4, -3, -2, -1
            hashes.extend(ent_hash)
            hashes.extend(b"\0" * (4 * hash_len))
        for i in range(n_code_slots):
            chunk = bytes(b[i * page_size : min((i + 1) * page_size, code_limit)])
            hashes.extend(hash_fn(chunk).digest())
        cd_len = cd_hdr_sz + len(ident) + len(hashes)
        hdr = struct.pack(
            cd_fmt,
            0xFADE0C02,  # CSMAGIC_CODEDIRECTORY
            cd_len,
            0x00020001,  # version
            0x00000002,  # CS_ADHOC
            hash_off,
            ident_off,
            n_special,
            n_code_slots,
            code_limit,
            hash_len,
            hash_type,
            0,           # platform
            page_shift,
            0,           # spare2
            0,           # scatterOffset
        )
        return hdr + ident + bytes(hashes)

    ent_blob = None
    ent_sha1 = ent_sha256 = None
    if entitlements:
        ent_blob = struct.pack(">II", 0xFADE7171, 8 + len(entitlements)) + entitlements
        ent_sha1 = hashlib.sha1(ent_blob).digest()
        ent_sha256 = hashlib.sha256(ent_blob).digest()

    cd1 = make_cd(1, 20, hashlib.sha1, ent_sha1)
    cd2 = make_cd(2, 32, hashlib.sha256, ent_sha256)
    blobs = [(0, cd1), (0x1000, cd2)]
    if ent_blob:
        blobs.append((5, ent_blob))

    sb_hdr_sz = 12 + 8 * len(blobs)
    sb_len = sb_hdr_sz + sum(len(x) for _, x in blobs)
    sb = bytearray(struct.pack(">III", 0xFADE0CC0, sb_len, len(blobs)))
    cur = sb_hdr_sz
    for slot_type, data in blobs:
        sb.extend(struct.pack(">II", slot_type, cur))
        cur += len(data)
    for _, data in blobs:
        sb.extend(data)
    if len(sb) % 16:
        sb.extend(b"\0" * (16 - len(sb) % 16))

    # Update or append LC_CODE_SIGNATURE
    if cs_cmd_off is None:
        if hdr_sz + sizeofcmds + 16 > min_sect_off:
            raise RuntimeError(f"{path}: no header padding for LC_CODE_SIGNATURE")
        cs_cmd_off = hdr_sz + sizeofcmds
        struct.pack_into("<IIII", b, cs_cmd_off, 0x1D, 16, code_limit, len(sb))
        struct.pack_into("<II", b, 16, ncmds + 1, sizeofcmds + 16)
    else:
        struct.pack_into("<II", b, cs_cmd_off + 8, code_limit, len(sb))

    # Update __LINKEDIT filesize & vmsize
    if is64:
        le_fileoff = struct.unpack_from("<Q", b, linkedit_off + 40)[0]
        new_fsz = (code_limit + len(sb)) - le_fileoff
        new_vsz = (new_fsz + 0x3FFF) & ~0x3FFF
        struct.pack_into("<Q", b, linkedit_off + 32, new_vsz)
        struct.pack_into("<Q", b, linkedit_off + 48, new_fsz)
    else:
        le_fileoff = struct.unpack_from("<I", b, linkedit_off + 32)[0]
        new_fsz = (code_limit + len(sb)) - le_fileoff
        new_vsz = (new_fsz + 0xFFF) & ~0xFFF
        struct.pack_into("<I", b, linkedit_off + 28, new_vsz)
        struct.pack_into("<I", b, linkedit_off + 36, new_fsz)

    # Re-compute CD hashes now that Mach-O header & __LINKEDIT are finalized
    cd1 = make_cd(1, 20, hashlib.sha1, ent_sha1)
    cd2 = make_cd(2, 32, hashlib.sha256, ent_sha256)
    blobs = [(0, cd1), (0x1000, cd2)]
    if ent_blob:
        blobs.append((5, ent_blob))
    sb = bytearray(struct.pack(">III", 0xFADE0CC0, sb_len, len(blobs)))
    cur = sb_hdr_sz
    for slot_type, data in blobs:
        sb.extend(struct.pack(">II", slot_type, cur))
        cur += len(data)
    for _, data in blobs:
        sb.extend(data)
    if len(sb) % 16:
        sb.extend(b"\0" * (16 - len(sb) % 16))

    b.extend(sb)
    path.write_bytes(b)

SKEUSE_TOOLS = ROOT / "repos/Skeuse/tools"
SKEUSE_ONDEV = SKEUSE_TOOLS / "ondevice"
SKEUSE_TBD = SKEUSE_TOOLS / "compat_tbd"
DS_TWEAK = ROOT / "repos/DoubleSix/tweak"
A5S_DEV = ROOT / "repos/ios6-iphone5s/device"
OUT_DIR = ROOT / "work/n56_bins"


def run(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(
            f"Command failed ({r.returncode}): {' '.join(cmd)}\n"
            f"STDOUT:\n{r.stdout}\nSTDERR:\n{r.stderr}"
        )
    return r


def clang_resource_inc() -> str:
    r = run([CLANG, "-print-resource-dir"])
    return str(Path(r.stdout.strip()) / "include")


def compile_arm32(
    src: Path,
    obj: Path,
    sdk_dir: Path,
    compat_h: Path,
    extra_flags: list[str] | None = None,
) -> None:
    cmd = [
        CLANG,
        "-target", "armv7s-apple-ios6.0",
        "-marm",
        "-O1",
        "-fno-stack-protector",
        "-fno-builtin",
        "-D_FORTIFY_SOURCE=0",
        "-nostdinc",
        "-isystem", str(sdk_dir),
        "-isystem", str(ROOT / "repos/n0ir/tools/sdk"),
        "-isystem", clang_resource_inc(),
        "-include", str(compat_h),
        "-Wno-everything",
    ]
    if src.suffix == ".m":
        cmd += ["-fobjc-runtime=ios-6.0.0", "-fno-objc-arc"]
    if extra_flags:
        cmd += extra_flags
    cmd += ["-c", str(src), "-o", str(obj)]
    run(cmd)


def patch_dyld64(path: Path) -> None:
    b = bytearray(path.read_bytes())
    assert struct.unpack_from("<I", b, 0)[0] == 0xFEEDFACF, f"{path}: not arm64 Mach-O"
    ncmds = struct.unpack_from("<I", b, 16)[0]
    off = 32
    found = 0
    for _ in range(ncmds):
        cmd, sz = struct.unpack_from("<II", b, off)
        if cmd == 0xE:  # LC_LOAD_DYLINKER
            no = struct.unpack_from("<I", b, off + 8)[0]
            cur = bytes(b[off + no : off + no + 14])
            if cur == b"/usr/lib/dyld\0":
                b[off + no : off + sz] = b"/usr/lib/dyld64\0".ljust(sz - no, b"\0")
                found += 1
            elif bytes(b[off + no : off + no + 16]) == b"/usr/lib/dyld64\0":
                found += 1
        off += sz
    if found != 1:
        raise RuntimeError(f"{path}: LC_LOAD_DYLINKER patch failed (found={found})")
    path.write_bytes(b)


def ensure_extra_headers(sdk_dir: Path) -> None:
    """Bo sung cac header toi thieu cho Objective-C layout (.m) va a5s_wifi_link/skeuse_tlsd."""
    inc = sdk_dir

    # Foundation/Foundation.h + UIKit/UIKit.h + CoreGraphics/CoreGraphics.h stubs (cho .m)
    for sub in ("Foundation", "UIKit", "CoreGraphics", "QuartzCore", "objc", "sys", "net", "arpa", "netinet"):
        (inc / sub).mkdir(parents=True, exist_ok=True)

    # Bo sung sys/sysctl.h & sys/ioctl.h & net/if.h & sys/un.h & poll.h & netdb.h & arpa/inet.h & netinet/in.h
    if not (inc / "sys/event.h").exists():
        (inc / "sys/event.h").write_text(
            "#pragma once\n#include <stdint.h>\n#include <stddef.h>\n"
            "struct kevent { uintptr_t ident; int16_t filter; uint16_t flags; uint32_t fflags; intptr_t data; void *udata; };\n"
            "#define EV_ADD 0x0001\n#define EV_CLEAR 0x0020\n"
            "#define EV_SET(kevp, a, b, c, d, e, f) do { struct kevent *_k = (kevp); _k->ident = (a); _k->filter = (b); _k->flags = (c); _k->fflags = (d); _k->data = (e); _k->udata = (f); } while (0)\n"
            "int kqueue(void);\n"
            "int kevent(int, const struct kevent *, int, struct kevent *, int, const struct timespec *);\n",
            encoding="utf-8",
        )
    if not (inc / "math.h").exists():
        (inc / "math.h").write_text(
            "#pragma once\nfloat rintf(float);\nfloat floorf(float);\nfloat ceilf(float);\nfloat roundf(float);\n",
            encoding="utf-8",
        )
    if not (inc / "glob.h").exists():
        (inc / "glob.h").write_text(
            "#pragma once\n#include <stddef.h>\n"
            "typedef struct { size_t gl_pathc; int gl_matchc; size_t gl_offs; int gl_flags; char **gl_pathv; "
            "int (*gl_errfunc)(const char *, int); void (*gl_closedir)(void *); struct dirent *(*gl_readdir)(void *); "
            "void *(*gl_opendir)(const char *); int (*gl_lstat)(const char *, void *); int (*gl_stat)(const char *, void *); } glob_t;\n"
            "#define GLOB_NOSORT 0x0020\n#define GLOB_NOCHECK 0x0010\n#define GLOB_ERR 0x0001\n#define GLOB_BRACE 0x0080\n#define GLOB_NOMATCH (-3)\n"
            "int glob(const char *, int, int (*)(const char *, int), glob_t *);\n"
            "void globfree(glob_t *);\n",
            encoding="utf-8",
        )
    if not (inc / "sys/sysctl.h").exists():
        (inc / "sys/sysctl.h").write_text(
            "#pragma once\n#include <stddef.h>\n"
            "int sysctlbyname(const char *, void *, size_t *, void *, size_t);\n",
            encoding="utf-8",
        )
    if not (inc / "sys/ioctl.h").exists():
        (inc / "sys/ioctl.h").write_text(
            "#pragma once\n"
            "#define IOCPARM_MASK 0x1fff\n"
            "#define IOC_OUT 0x40000000UL\n"
            "#define IOC_IN  0x80000000UL\n"
            "#define IOC_INOUT (IOC_IN|IOC_OUT)\n"
            "#define _IOC(inout,group,num,len) ((unsigned long)((inout) | (((len) & IOCPARM_MASK) << 16) | ((group) << 8) | (num)))\n"
            "#define _IOWR(g,n,t) _IOC(IOC_INOUT, (g), (n), sizeof(t))\n"
            "#define _IOR(g,n,t)  _IOC(IOC_OUT, (g), (n), sizeof(t))\n"
            "#define _IOW(g,n,t)  _IOC(IOC_IN, (g), (n), sizeof(t))\n"
            "int ioctl(int, unsigned long, ...);\n",
            encoding="utf-8",
        )
    if not (inc / "net/if.h").exists():
        (inc / "net/if.h").write_text("#pragma once\n#define IFNAMSIZ 16\n", encoding="utf-8")
    for hdr_rel in ("sys/un.h", "netinet/in.h", "arpa/inet.h", "netdb.h", "strings.h", "limits.h", "inttypes.h"):
        hp = inc / hdr_rel
        if not hp.exists():
            hp.write_text("#pragma once\n#include <darwin.h>\n", encoding="utf-8")
    # Ensure sockaddr_in / netdb / poll / signal / limits macros if darwin.h omits any
    (inc / "limits.h").write_text(
        "#pragma once\n#include <darwin.h>\n"
        "#ifndef CHAR_BIT\n#define CHAR_BIT 8\n#endif\n"
        "#ifndef INT_MAX\n#define INT_MAX 2147483647\n#define INT_MIN (-2147483647 - 1)\n#define UINT_MAX 4294967295U\n#endif\n"
        "#ifndef PATH_MAX\n#define PATH_MAX 1024\n#endif\n",
        encoding="utf-8",
    )
    (inc / "inttypes.h").write_text(
        "#pragma once\n#include <stdint.h>\n"
        "#define PRIu64 \"llu\"\n#define PRIx64 \"llx\"\n#define PRId64 \"lld\"\n",
        encoding="utf-8",
    )
    if not (inc / "objc/runtime.h").exists():
        (inc / "objc/runtime.h").write_text(
            "#pragma once\n#include <stddef.h>\n#include <stdint.h>\n"
            "typedef struct objc_class *Class;\n"
            "typedef struct objc_object *id;\n"
            "typedef struct objc_selector *SEL;\n"
            "typedef struct objc_method *Method;\n"
            "typedef struct objc_ivar *Ivar;\n"
            "typedef id (*IMP)(id, SEL, ...);\n"
            "typedef signed char BOOL;\n"
            "#ifndef YES\n#define YES ((BOOL)1)\n#define NO ((BOOL)0)\n#endif\n"
            "#ifndef nil\n#define nil ((id)0)\n#endif\n"
            "#ifndef Nil\n#define Nil ((Class)0)\n#endif\n"
            "Class objc_getClass(const char *name);\n"
            "Class object_getClass(id obj);\n"
            "const char *class_getName(Class cls);\n"
            "const char *object_getClassName(id obj);\n"
            "SEL sel_registerName(const char *str);\n"
            "const char *sel_getName(SEL sel);\n"
            "Method class_getInstanceMethod(Class cls, SEL name);\n"
            "Method class_getClassMethod(Class cls, SEL name);\n"
            "IMP method_getImplementation(Method m);\n"
            "IMP method_setImplementation(Method m, IMP imp);\n"
            "void method_exchangeImplementations(Method m1, Method m2);\n"
            "const char *method_getTypeEncoding(Method m);\n"
            "BOOL class_addMethod(Class cls, SEL name, IMP imp, const char *types);\n"
            "IMP class_replaceMethod(Class cls, SEL name, IMP imp, const char *types);\n"
            "Ivar class_getInstanceVariable(Class cls, const char *name);\n"
            "Ivar object_getInstanceVariable(id obj, const char *name, void **outValue);\n"
            "ptrdiff_t ivar_getOffset(Ivar v);\n"
            "id objc_getAssociatedObject(id object, const void *key);\n"
            "void objc_setAssociatedObject(id object, const void *key, id value, uintptr_t policy);\n"
            "enum { OBJC_ASSOCIATION_ASSIGN = 0, OBJC_ASSOCIATION_RETAIN_NONATOMIC = 1, OBJC_ASSOCIATION_COPY_NONATOMIC = 3, OBJC_ASSOCIATION_RETAIN = 01401, OBJC_ASSOCIATION_COPY = 01403 };\n",
            encoding="utf-8",
        )
    if not (inc / "objc/message.h").exists():
        (inc / "objc/message.h").write_text(
            "#pragma once\n#include <objc/runtime.h>\n"
            "id objc_msgSend(id self, SEL op, ...);\n"
            "void objc_msgSend_stret(void *stretAddr, id self, SEL op, ...);\n"
            "struct objc_super { id receiver; Class super_class; };\n"
            "id objc_msgSendSuper(struct objc_super *super, SEL op, ...);\n",
            encoding="utf-8",
        )
    if not (inc / "CoreGraphics/CoreGraphics.h").exists():
        (inc / "CoreGraphics/CoreGraphics.h").write_text(
            "#pragma once\n#include <stddef.h>\n#include <stdint.h>\n"
            "typedef float CGFloat;\n"
            "typedef struct CGPoint { CGFloat x; CGFloat y; } CGPoint;\n"
            "typedef struct CGSize { CGFloat width; CGFloat height; } CGSize;\n"
            "typedef struct CGRect { CGPoint origin; CGSize size; } CGRect;\n"
            "typedef struct CGAffineTransform { CGFloat a, b, c, d, tx, ty; } CGAffineTransform;\n"
            "typedef struct CGImage *CGImageRef;\n"
            "typedef struct CGContext *CGContextRef;\n"
            "typedef struct CGColorSpace *CGColorSpaceRef;\n"
            "typedef struct CGDataProvider *CGDataProviderRef;\n"
            "static inline CGRect CGRectMake(CGFloat x, CGFloat y, CGFloat w, CGFloat h) { CGRect r = {{x, y}, {w, h}}; return r; }\n"
            "static inline CGPoint CGPointMake(CGFloat x, CGFloat y) { CGPoint p = {x, y}; return p; }\n"
            "static inline CGSize CGSizeMake(CGFloat w, CGFloat h) { CGSize s = {w, h}; return s; }\n"
            "extern const CGRect CGRectZero;\n"
            "extern const CGAffineTransform CGAffineTransformIdentity;\n"
            "CGAffineTransform CGAffineTransformMakeScale(CGFloat sx, CGFloat sy);\n"
            "CGAffineTransform CGAffineTransformMakeTranslation(CGFloat tx, CGFloat ty);\n"
            "CGAffineTransform CGAffineTransformConcat(CGAffineTransform t1, CGAffineTransform t2);\n"
            "size_t CGImageGetWidth(CGImageRef);\n"
            "size_t CGImageGetHeight(CGImageRef);\n"
            "size_t CGImageGetBytesPerRow(CGImageRef);\n"
            "CGImageRef CGImageCreate(size_t, size_t, size_t, size_t, size_t, CGColorSpaceRef, uint32_t, CGDataProviderRef, const CGFloat *, _Bool, int);\n"
            "void CGImageRelease(CGImageRef);\n"
            "CGImageRef CGImageRetain(CGImageRef);\n",
            encoding="utf-8",
        )
    if not (inc / "Foundation/Foundation.h").exists():
        (inc / "Foundation/Foundation.h").write_text(
            "#pragma once\n#include <objc/runtime.h>\n#include <objc/message.h>\n#include <CoreFoundation/CoreFoundation.h>\n#include <CoreGraphics/CoreGraphics.h>\n"
            "typedef int NSInteger;\ntypedef unsigned int NSUInteger;\ntypedef double NSTimeInterval;\n"
            "typedef struct _NSRange { NSUInteger location; NSUInteger length; } NSRange;\n"
            "@interface NSObject\n"
            "+ (id)alloc;\n+ (Class)class;\n- (id)init;\n- (id)retain;\n- (oneway void)release;\n- (id)autorelease;\n"
            "- (BOOL)isKindOfClass:(Class)aClass;\n- (BOOL)respondsToSelector:(SEL)aSelector;\n"
            "- (id)performSelector:(SEL)aSelector;\n- (id)performSelector:(SEL)aSelector withObject:(id)obj;\n"
            "- (id)valueForKey:(id)key;\n- (void)setValue:(id)val forKey:(id)key;\n"
            "@end\n"
            "@interface NSString : NSObject\n"
            "+ (id)stringWithUTF8String:(const char *)s;\n"
            "+ (id)stringWithFormat:(NSString *)fmt, ...;\n"
            "- (const char *)UTF8String;\n"
            "- (NSUInteger)length;\n"
            "- (BOOL)isEqualToString:(NSString *)s;\n"
            "- (BOOL)hasPrefix:(NSString *)s;\n"
            "- (BOOL)hasSuffix:(NSString *)s;\n"
            "- (NSRange)rangeOfString:(NSString *)s;\n"
            "- (NSString *)stringByAppendingString:(NSString *)s;\n"
            "- (NSString *)stringByAppendingPathComponent:(NSString *)s;\n"
            "- (NSString *)stringByDeletingPathExtension;\n"
            "- (NSString *)lastPathComponent;\n"
            "- (NSString *)pathExtension;\n"
            "- (NSString *)stringByReplacingOccurrencesOfString:(NSString *)a withString:(NSString *)b;\n"
            "@end\n"
            "@interface NSArray : NSObject\n- (NSUInteger)count;\n- (id)objectAtIndex:(NSUInteger)i;\n@end\n"
            "@interface NSMutableArray : NSArray\n+ (id)array;\n- (void)addObject:(id)obj;\n@end\n"
            "@interface NSDictionary : NSObject\n- (id)objectForKey:(id)k;\n- (NSUInteger)count;\n@end\n"
            "@interface NSMutableDictionary : NSDictionary\n+ (id)dictionary;\n- (void)setObject:(id)v forKey:(id)k;\n@end\n"
            "@interface NSNumber : NSObject\n+ (id)numberWithInt:(int)v;\n+ (id)numberWithFloat:(float)v;\n+ (id)numberWithBool:(BOOL)v;\n- (int)intValue;\n- (float)floatValue;\n- (BOOL)boolValue;\n@end\n"
            "@interface NSData : NSObject\n+ (id)dataWithContentsOfFile:(NSString *)p;\n- (const void *)bytes;\n- (NSUInteger)length;\n@end\n"
            "@interface NSBundle : NSObject\n+ (id)mainBundle;\n+ (id)bundleForClass:(Class)c;\n- (NSString *)bundleIdentifier;\n- (NSString *)bundlePath;\n- (NSString *)pathForResource:(NSString *)n ofType:(NSString *)t;\n@end\n"
            "@interface NSFileManager : NSObject\n+ (id)defaultManager;\n- (BOOL)fileExistsAtPath:(NSString *)p;\n@end\n"
            "@interface NSNotificationCenter : NSObject\n+ (id)defaultCenter;\n- (void)addObserver:(id)o selector:(SEL)s name:(NSString *)n object:(id)obj;\n@end\n"
            "@interface NSNotification : NSObject\n- (id)object;\n- (NSDictionary *)userInfo;\n@end\n"
            "@interface NSUserDefaults : NSObject\n+ (id)standardUserDefaults;\n- (id)objectForKey:(NSString *)k;\n- (BOOL)boolForKey:(NSString *)k;\n@end\n"
            "@interface NSTimer : NSObject\n+ (id)scheduledTimerWithTimeInterval:(NSTimeInterval)ti target:(id)t selector:(SEL)s userInfo:(id)u repeats:(BOOL)r;\n- (void)invalidate;\n@end\n"
            "enum { NSNotFound = 0x7fffffff };\n",
            encoding="utf-8",
        )
    if not (inc / "UIKit/UIKit.h").exists():
        (inc / "UIKit/UIKit.h").write_text(
            "#pragma once\n#include <Foundation/Foundation.h>\n"
            "typedef struct UIEdgeInsets { CGFloat top, left, bottom, right; } UIEdgeInsets;\n"
            "@interface UIView : NSObject\n"
            "- (CGRect)frame;\n- (void)setFrame:(CGRect)r;\n"
            "- (CGRect)bounds;\n- (void)setBounds:(CGRect)r;\n"
            "- (CGPoint)center;\n- (void)setCenter:(CGPoint)c;\n"
            "- (CGAffineTransform)transform;\n- (void)setTransform:(CGAffineTransform)t;\n"
            "- (UIView *)superview;\n- (NSArray *)subviews;\n- (id)window;\n- (id)layer;\n"
            "- (void)setNeedsLayout;\n- (void)layoutIfNeeded;\n- (void)setNeedsDisplay;\n"
            "- (NSInteger)tag;\n- (void)setTag:(NSInteger)t;\n"
            "- (BOOL)isHidden;\n- (void)setHidden:(BOOL)h;\n"
            "- (NSUInteger)autoresizingMask;\n- (void)setAutoresizingMask:(NSUInteger)m;\n"
            "- (int)contentMode;\n- (void)setContentMode:(int)m;\n"
            "@end\n"
            "@interface UIWindow : UIView\n@end\n"
            "@interface UIImage : NSObject\n"
            "+ (UIImage *)imageNamed:(NSString *)name;\n"
            "+ (UIImage *)imageWithCGImage:(CGImageRef)cg scale:(CGFloat)sc orientation:(NSInteger)o;\n"
            "- (CGSize)size;\n- (CGFloat)scale;\n- (CGImageRef)CGImage;\n- (NSInteger)imageOrientation;\n"
            "- (void)drawInRect:(CGRect)r;\n"
            "@end\n"
            "@interface UIImageView : UIView\n- (UIImage *)image;\n- (void)setImage:(UIImage *)img;\n@end\n"
            "@interface UIScreen : NSObject\n+ (UIScreen *)mainScreen;\n- (CGRect)bounds;\n- (CGRect)applicationFrame;\n- (CGFloat)scale;\n@end\n"
            "@interface UIAlertView : UIView\n"
            "- (id)initWithTitle:(NSString *)t message:(NSString *)m delegate:(id)d cancelButtonTitle:(NSString *)c otherButtonTitles:(NSString *)o, ...;\n"
            "- (void)show;\n"
            "@end\n"
            "void UIGraphicsBeginImageContextWithOptions(CGSize size, BOOL opaque, CGFloat scale);\n"
            "UIImage *UIGraphicsGetImageFromCurrentImageContext(void);\n"
            "void UIGraphicsEndImageContext(void);\n",
            encoding="utf-8",
        )


def build_skeuse_fullscreen(tmp: Path, sdk_dir: Path, compat_h: Path) -> Path:
    """Bien dich SkeuseFullScreen.dylib v3.7 cho N56AP (5.5" 360x640pt @3x):
    Toi uu toan dien giao dien 5.5" + Game/App ben thu 3:
      - Per-app display sizing (sizes.m + N56Display Settings bundle): chon Enlarged / Full 5.5" / iPhone 5.
      - Retina @2x scale lock (2.0f) cho che do Enlarged & iPhone 5 -> game khong bi roi ve 1x mo/vo hat hay lech goc!
      - Ma tran zoomed_layer chuan screen-space cho ca Portrait & Landscape (game xoay ngang khong lech).
      - Mo rong @2x pathForResource + initWithContentsOfFile scale fix cho TOAN BO UIKit apps tren man 3x.
      - Tich hop skeuse_eagl_queue (60 FPS OpenGL ES), panorama, googlemaps, savefield, va xoa app tuc thi (0 ms).
    """
    print("[1/8] Building SkeuseFullScreen.dylib v3.7 (5.5\" @3x + per-app sizing + @2x Retina + 16:9 Wallpaper & DarkSix fixes + 60fps GL)...")
    src_dir = tmp / "fs_src"
    src_dir.mkdir(parents=True, exist_ok=True)

    # 1. Port DoubleSix.c -> n56_screen.c (360x640pt @3x, default Enlarged 5.5" for 3rd-party games/apps, proper landscape matrix)
    ds_c = (DS_TWEAK / "DoubleSix.c").read_text(encoding="utf-8")
    for a, b in (
        ("float doublesix_w = 375, doublesix_h = 667;", "float doublesix_w = 360, doublesix_h = 640;"),
        ("*w = 375; *h = 667;", "*w = 360; *h = 640;"),
        ("*w = size == 2 ? 375 : 320; *h = tall ? (size == 2 ? 667 : 568) : 480 * *w / 320;",
         "*w = size == 2 ? 360 : 320; *h = tall ? (size == 2 ? 640 : 568) : 480 * *w / 320;"),
        ('    while (!yes && (n = readdir(d))) yes = strstr(n->d_name, "-568h@2x") != 0;\n    closedir(d); return yes;',
         '    while (!yes && (n = readdir(d))) yes = (strstr(n->d_name, "568h") != 0 || strcmp(n->d_name, "Assets.car") == 0);\n'
         '    closedir(d);\n'
         '    if (!yes) {\n'
         '        char ip[1050];\n'
         '        if (snprintf(ip, sizeof ip, "%s/Info.plist", dir) < (int)sizeof ip) {\n'
         '            int fd = open(ip, O_RDONLY);\n'
         '            if (fd >= 0) {\n'
         '                static char ib[32768]; ssize_t r = read(fd, ib, sizeof ib - 1); close(fd);\n'
         '                if (r > 0) {\n'
         '                    for (ssize_t k = 0; k + 3 < r; k++) {\n'
         '                        if (ib[k] == \'5\' && ib[k+1] == \'6\' && ib[k+2] == \'8\' && ib[k+3] == \'h\') { yes = 1; break; }\n'
         '                    }\n'
         '                }\n'
         '            }\n'
         '        }\n'
         '    }\n'
         '    return yes;'),
        ('return strstr(exe, "/Calculator.app") || strstr(exe, "/MobileNotes.app") || strstr(exe, "/Compass.app") || strstr(exe, "/Weather.app") ? 2 : 0;',
         'if (strstr(exe, "/Calculator.app") || strstr(exe, "/MobileNotes.app") || strstr(exe, "/Compass.app") || strstr(exe, "/Weather.app")) return 2;\n'
         '    if (strstr(exe, "/Cydia.app") || strstr(exe, "/Veteris.app") || strstr(exe, "/Preferences.app")) return 3;\n'
         '    /* Default all 3rd-party user apps & games (/var/mobile/Applications/...) to Enlarged 5.5" (2) */\n'
         '    if (strstr(exe, "/var/mobile/Applications/")) return 2;\n'
         '    return 0;'),
        ('int size = doublesix_app_size(CFBundleGetIdentifier(CFBundleGetMainBundle()));\n    int edef = default_size(exe); if (!size) size = edef;',
         'int size = doublesix_app_size(CFBundleGetIdentifier(CFBundleGetMainBundle()));\n'
         '    int edef = default_size(exe); if (!size) size = edef;\n'
         '    if (strstr(exe, "/Preferences.app")) size = 3;'),
        ("float x = 375 / W, y = H == 568 ? 667 / H : x;\n    t.a *= x; t.b *= x; t.c *= y; t.d *= y;",
         "float sx = 360.0f / W, sy = (H == 568.0f) ? (640.0f / H) : sx;\n    t.a *= sx; t.c *= sx; t.b *= sy; t.d *= sy;"),
        ("if (W == 375 && H == 667 &&", "if (W == 360 && H == 640 &&"),
        ("static float no_offset(void *self, void *cmd) { (void)self; (void)cmd; return 0; }",
         "static float no_offset(void *self, void *cmd) { (void)self; (void)cmd; return 0; }\n"
         "/* Caller-aware UIScreen.scale: return 2.0f ONLY when called directly from the app/game main binary\n"
         " * so iOS 6 games checking (scale == 2.0) enable crisp Retina @2x textures & GL framebuffers instead\n"
         " * of falling back to blurry 1x — while UIKit/QuartzCore (dyld_shared_cache) still sees 3.0f so\n"
         " * UIWindow & zoomed_layer fill the full 1080x1920 5.5\" screen without 2/3 black borders! */\n"
         "#include <mach-o/loader.h>\n"
         "extern const struct mach_header *_dyld_get_image_header(uint32_t);\n"
         "extern intptr_t _dyld_get_image_vmaddr_slide(uint32_t);\n"
         "typedef float (*ScaleIMP)(void *, void *);\n"
         "static ScaleIMP real_scale;\n"
         "static uintptr_t g_exe_lo, g_exe_hi;\n"
         "static void init_exe_range(void) {\n"
         "    const struct mach_header *mh = _dyld_get_image_header(0);\n"
         "    if (!mh || mh->magic != MH_MAGIC) return;\n"
         "    intptr_t slide = _dyld_get_image_vmaddr_slide(0);\n"
         "    const uint8_t *p = (const uint8_t *)(mh + 1);\n"
         "    for (uint32_t i = 0; i < mh->ncmds; i++) {\n"
         "        const struct load_command *lc = (const struct load_command *)p;\n"
         "        if (lc->cmd == LC_SEGMENT) {\n"
         "            const struct segment_command *sg = (const struct segment_command *)lc;\n"
         "            if (!strcmp(sg->segname, \"__TEXT\")) {\n"
         "                g_exe_lo = (uintptr_t)(slide + (intptr_t)sg->vmaddr);\n"
         "                g_exe_hi = g_exe_lo + sg->vmsize;\n"
         "                return;\n"
         "            }\n"
         "        }\n"
         "        p += lc->cmdsize;\n"
         "    }\n"
         "}\n"
         "static float smart_scale(void *self, void *cmd) {\n"
         "    uintptr_t lr = (uintptr_t)__builtin_return_address(0);\n"
         "    if (lr >= g_exe_lo && lr < g_exe_hi) return 2.0f;\n"
         "    return real_scale ? real_scale(self, cmd) : 3.0f;\n"
         "}"),
        ("real_bounds = (RectIMP)set(mb, (void *)bounds); real_frame = (FrameIMP)set(mf, (void *)frame);",
         "real_bounds = (RectIMP)set(mb, (void *)bounds); real_frame = (FrameIMP)set(mf, (void *)frame);\n"
         "    /* Only apply caller-aware 2.0f Retina scale in W==320 (Enlarged/iPhone 5) apps/games;\n"
         "     * Full 5.5\" (W==360) apps like Settings, Cydia, Veteris must keep native 3.0f scale! */\n"
         "    if (W == 320) {\n"
         "        init_exe_range();\n"
         "        if (g_exe_hi > g_exe_lo && (mb = meth(c, sel(\"scale\")))) real_scale = (ScaleIMP)set(mb, (void *)smart_scale);\n"
         "    }"),
        ("static void *(*send)(void *, void *);", "static void *(*n56_msgsend)(void *, void *);"),
        ("((void (*)(void *, void *, Affine))send)", "((void (*)(void *, void *, Affine))n56_msgsend)"),
        ("send = (void *(*)(void *, void *))dlsym", "n56_msgsend = (void *(*)(void *, void *))dlsym"),
        ("if (send && send_stret && get_ivar)", "if (n56_msgsend && send_stret && get_ivar)"),
    ):
        assert ds_c.count(a) == 1, f"DoubleSix.c anchor missing: {a[:60]}"
        ds_c = ds_c.replace(a, b)
    ds_c += (
        "\nfloat skeuse_panel_width(void) { return 360.0f; }\n"
        "float skeuse_panel_height(void) { return 640.0f; }\n"
        "void skeuse_logf(const char *msg) { (void)msg; }\n"
    )
    (src_dir / "n56_screen.c").write_text(ds_c, encoding="utf-8")

    # 2. Port keyboard.c -> n56_keyboard.c (360x640 @3x pixel snapping)
    kb_c = (
        "typedef unsigned long pthread_key_t;\n"
        "int pthread_key_create(pthread_key_t *, void (*)(void *));\n"
        "void *pthread_getspecific(pthread_key_t);\n"
        "int pthread_setspecific(pthread_key_t, const void *);\n"
    ) + (DS_TWEAK / "keyboard.c").read_text(encoding="utf-8")
    for a, b in (
        ("float a = rintf(r->x * z * 2) / 2, b = rintf((r->x + r->w) * z * 2) / 2;",
         "float a = rintf(r->x * z * 3) / 3, b = rintf((r->x + r->w) * z * 3) / 3;"),
        ("static float to_uikit(float w) { return w == doublesix_w ? 320 : w == doublesix_h ? 667 : w; }",
         "static float to_uikit(float w) { return w == doublesix_w ? 320 : w == doublesix_h ? 640 : w; }"),
    ):
        assert kb_c.count(a) == 1, f"keyboard.c anchor missing: {a}"
        kb_c = kb_c.replace(a, b)
    (src_dir / "n56_keyboard.c").write_text(kb_c, encoding="utf-8")

    # 3. Port layout.m -> n56_layout.m (360x640 @3x, -640h, N56AP Display icon)
    lay_m = (DS_TWEAK / "layout.m").read_text(encoding="utf-8")
    for a, b in (
        ("#define W 375.0f\n#define H 667.0f", "#define W 360.0f\n#define H 640.0f"),
        ("UIGraphicsBeginImageContextWithOptions(canvas, opaque, 2.0f);",
         "UIGraphicsBeginImageContextWithOptions(canvas, opaque, 3.0f);"),
        ('strstr([p UTF8String], "-667h")', 'strstr([p UTF8String], "-640h")'),
        ('@"-667h"', '@"-640h"'),
        ("r.origin.x = (int)(r.origin.x * 2 + .5f) / 2.0f; r.size.width = (int)(r.size.width * 2 + .5f) / 2.0f;",
         "r.origin.x = (int)(r.origin.x * 3 + .5f) / 3.0f; r.size.width = (int)(r.size.width * 3 + .5f) / 3.0f;"),
        ('if ([[s name] isEqualToString:@"DoubleSix"])', 'if ([[s name] isEqualToString:@"N56AP Display"])'),
        ("if (on || !set) {", "if (on && set) {"),
        ('real_named = hook("UIImage", @selector(_deviceSpecificImageNamed:), 1, (void *)named); real_named_in = hook("UIImage", @selector(_deviceSpecificImageNamed:inBundle:), 1, (void *)named_in);',
         'if (strcmp(n, "Setup")) { real_named = hook("UIImage", @selector(_deviceSpecificImageNamed:), 1, (void *)named); real_named_in = hook("UIImage", @selector(_deviceSpecificImageNamed:inBundle:), 1, (void *)named_in); }'),
        ("extern unsigned long long dispatch_time(unsigned long long, long long); extern const char _dispatch_main_q; extern void dispatch_after_f(unsigned long long, const void *queue, void *, void (*)(void *));",
         "/* dispatch_time/_dispatch_main_q/dispatch_after_f provided by compat_darwin.h */"),
        ("extern const char _dispatch_source_type_read, _dispatch_main_q;",
         "extern const char _dispatch_source_type_read;"),
    ):
        assert lay_m.count(a) >= 1, f"layout.m anchor missing: {a}"
        lay_m = lay_m.replace(a, b)
    (src_dir / "n56_layout.m").write_text(lay_m, encoding="utf-8")

    # 4. Port sizes.m -> n56_sizes.m (default Enlarged 5.5" for all 3rd-party apps without nag popup + drop Push iTunes nag)
    sizes_m = (DS_TWEAK / "sizes.m").read_text(encoding="utf-8")
    for a, b in (
        ('static int asks(id bundle) { return [bundle isKindOfClass:CLS("NSString")] && ![bundle hasPrefix:@"com.apple."]; }',
         '/* Default all 3rd-party apps/games straight to Enlarged 5.5" without blocking launch popup; users can still customize per-app in Settings > N56AP Display. */\n'
         'static int asks(id bundle) { (void)bundle; return 0; }'),
        ('extern unsigned long long dispatch_time(unsigned long long, long long); extern const char _dispatch_main_q; extern void dispatch_after_f(unsigned long long, const void *queue, void *, void (*)(void *));',
         '/* dispatch helpers in compat_darwin.h */'),
        ('if (!CFPreferencesGetAppBooleanValue(@"welcomed", PREFS, 0)) dispatch_after_f(dispatch_time(0, 5000000000LL), &_dispatch_main_q, 0, welcome);      /* once SpringBoard is up */',
         '/* welcome popup intentionally disabled on N56AP */ (void)welcome;'),
    ):
        assert sizes_m.count(a) == 1, f"sizes.m anchor missing: {a[:60]}"
        sizes_m = sizes_m.replace(a, b)
    (src_dir / "n56_sizes.m").write_text(sizes_m, encoding="utf-8")

    # 5. Patch skeuse_setup_layout.m -> N56 support + exact Preferences __TEXT clamp (fixes DarkSix @3x
    # Settings icons!) + universal @3x/@2x Retina auto-upgrade in initWithContentsOfFile: (fixes blurry
    # DarkSix 57x57 icons and all 3rd-party iOS 6 tweaks/apps on 3x panels!)
    setup_m = (SKEUSE_TOOLS / "skeuse_setup_layout.m").read_text(encoding="utf-8")
    for a, b in (
        ('#include <dlfcn.h>',
         '#include <dlfcn.h>\nextern int access(const char *, int);'),
        ('- (const char *)UTF8String;',
         '- (const char *)UTF8String;\n+ (id)stringWithUTF8String:(const char *)s;\n- (void)release;'),
        ('(strncmp(model, "N66", 3) && strncmp(model, "N71", 3))',
         '(strncmp(model, "N56", 3) && strncmp(model, "N66", 3) && strncmp(model, "N71", 3))'),
        ('static id (*originalCGImageImage)(id, SEL, void *, float, int);\n'
         'static id cgImageImage(id self, SEL cmd, void *cgImage, float scale, int orientation) {\n'
         '    // Preferences\' icon-cache block runs in the main executable; UIKit\'s own\n'
         '    // callers (UISwitch artwork and the like) live in the shared cache. Only\n'
         '    // clamp the former: clamping UISwitch\'s images drew its knob and OFF text\n'
         '    // 1.5x too large.\n'
         '    void *caller = __builtin_return_address(0);\n'
         '    if (scale > 2.0f && (uintptr_t)caller < 0x10000000u) {\n'
         '        char b[128];\n'
         '        snprintf(b, sizeof b, "prefs image scale clamp %.1f caller=0x%lx", scale, (unsigned long)caller);\n'
         '        skeuse_logf(b);\n'
         '        scale = 2.0f;\n'
         '    }\n'
         '    return originalCGImageImage(self, cmd, cgImage, scale, orientation);\n'
         '}',
         'static uintptr_t prefsExeLo, prefsExeHi;\n'
         'static id (*originalCGImageImage)(id, SEL, void *, float, int);\n'
         'static id cgImageImage(id self, SEL cmd, void *cgImage, float scale, int orientation) {\n'
         '    /* Clamp ONLY Preferences.app\'s own main executable __TEXT range (iconCache@2x.artwork).\n'
         '     * Using (caller < 0x10000000u) accidentally matched MobileSubstrate tweaks like DarkSix.dylib,\n'
         '     * clamping DarkSix\'s native 87x87 @3x Settings icons from 3.0 -> 2.0 (giant 43.5x43.5 pt)! */\n'
         '    uintptr_t caddr = (uintptr_t)__builtin_return_address(0);\n'
         '    if (scale > 2.0f && prefsExeHi > prefsExeLo && caddr >= prefsExeLo && caddr < prefsExeHi) {\n'
         '        char b[128];\n'
         '        snprintf(b, sizeof b, "prefs image scale clamp %.1f caller=0x%lx", scale, (unsigned long)caddr);\n'
         '        skeuse_logf(b);\n'
         '        scale = 2.0f;\n'
         '    }\n'
         '    return originalCGImageImage(self, cmd, cgImage, scale, orientation);\n'
         '}'),
        ('static void hookPreferencesIconCache(void) {\n'
         '    Class cls = objc_getClass("UIImage");',
         'static void findPrefsExeRange(void) {\n'
         '    const struct mach_header *mh = _dyld_get_image_header(0);\n'
         '    if (!mh || mh->magic != MH_MAGIC) return;\n'
         '    long slide = _dyld_get_image_vmaddr_slide(0);\n'
         '    const struct load_command *cmd = (const struct load_command *)(mh + 1);\n'
         '    for (uint32_t i = 0; i < mh->ncmds; i++) {\n'
         '        if (cmd->cmd == LC_SEGMENT) {\n'
         '            const struct segment_command *seg = (const struct segment_command *)cmd;\n'
         '            if (!strcmp(seg->segname, "__TEXT")) {\n'
         '                prefsExeLo = (uintptr_t)(slide + (intptr_t)seg->vmaddr);\n'
         '                prefsExeHi = prefsExeLo + (uintptr_t)seg->vmsize;\n'
         '                return;\n'
         '            }\n'
         '        }\n'
         '        cmd = (const struct load_command *)((const char *)cmd + cmd->cmdsize);\n'
         '    }\n'
         '}\n\n'
         'static void hookPreferencesIconCache(void) {\n'
         '    findPrefsExeRange();\n'
         '    Class cls = objc_getClass("UIImage");'),
        ('static id pathForResource(id self, SEL cmd, id name, id ofType) {\n'
         '    id result = originalPathForResource(self, cmd, name, ofType);\n'
         '    if (!result && name) {\n'
         '        id alt = 0;\n'
         '        if ([name hasSuffix:@"-640h-360w"])\n'
         '            alt = [name stringByAppendingString:@"@2x"];\n'
         '        else if ([name isEqualToString:@"iconCache"] && ofType && [ofType isEqualToString:@"artwork"])\n'
         '            alt = @"iconCache@2x";\n'
         '        if (alt) {\n'
         '            result = originalPathForResource(self, cmd, alt, ofType);\n'
         '            if (result) {\n'
         '                const char *p = [alt UTF8String];\n'
         '                char b[200];\n'
         '                snprintf(b, sizeof b, "pathForResource @2x: %s", p ? p : "?");\n'
         '                skeuse_logf(b);\n'
         '            }\n'
         '        }\n'
         '    }\n'
         '    return result;\n'
         '}',
         'static id pathForResource(id self, SEL cmd, id name, id ofType) {\n'
         '    /* On 3x screens, iOS 6 UIKit (+[UIImage imageNamed:]) checks (scale == 2.0) and falls back\n'
         '     * to loading blurry 1x PNGs even when @2x.png exists! When called from shared-cache UIKit\n'
         '     * (caller >= 0x20000000), prefer @2x~iphone / @2x FIRST before falling back to 1x. */\n'
         '    uintptr_t caller = (uintptr_t)__builtin_return_address(0);\n'
         '    if (name && caller >= 0x20000000u && ofType &&\n'
         '        ([ofType isEqualToString:@"png"] || [ofType isEqualToString:@"PNG"]) &&\n'
         '        ![name hasSuffix:@"@2x"] && ![name hasSuffix:@"@2x~iphone"]) {\n'
         '        id hi = originalPathForResource(self, cmd, [name stringByAppendingString:@"@2x~iphone"], ofType);\n'
         '        if (hi) return hi;\n'
         '        hi = originalPathForResource(self, cmd, [name stringByAppendingString:@"@2x"], ofType);\n'
         '        if (hi) return hi;\n'
         '    }\n'
         '    id result = originalPathForResource(self, cmd, name, ofType);\n'
         '    if (!result && name) {\n'
         '        id alt = 0;\n'
         '        if ([name hasSuffix:@"-640h-360w"])\n'
         '            alt = [name stringByAppendingString:@"@2x"];\n'
         '        else if ([name isEqualToString:@"iconCache"] && ofType && [ofType isEqualToString:@"artwork"])\n'
         '            alt = @"iconCache@2x";\n'
         '        else if (ofType && ([ofType isEqualToString:@"png"] || [ofType isEqualToString:@"PNG"]) && ![name hasSuffix:@"@2x"] && ![name hasSuffix:@"@2x~iphone"]) {\n'
         '            id alt1 = [name stringByAppendingString:@"@2x~iphone"];\n'
         '            result = originalPathForResource(self, cmd, alt1, ofType);\n'
         '            if (result) return result;\n'
         '            alt = [name stringByAppendingString:@"@2x"];\n'
         '        }\n'
         '        if (alt) {\n'
         '            result = originalPathForResource(self, cmd, alt, ofType);\n'
         '        }\n'
         '    }\n'
         '    return result;\n'
         '}'),
        ('static id initWithContentsOfFile(id self, SEL cmd, id path) {\n'
         '    id img = originalInitWithContentsOfFile(self, cmd, path);\n'
         '    if (img && path && [path hasSuffix:@"@2x.png"]) {\n'
         '        float scale = [img scale];\n'
         '        if (scale != 2.0f) {\n'
         '            const char *p = [path UTF8String];\n'
         '            char b[220];\n'
         '            snprintf(b, sizeof b, "initWithContentsOfFile scale %.1f -> 2.0: %s", scale, p ? p : "?");\n'
         '            skeuse_logf(b);\n'
         '            id fixed = [[objc_getClass("UIImage") alloc] initWithCGImage:[img CGImage] scale:2.0f orientation:0];\n'
         '            if (fixed) return fixed;\n'
         '        }\n'
         '    }\n'
         '    return img;\n'
         '}',
         'static id initWithContentsOfFile(id self, SEL cmd, id path) {\n'
         '    /* On 3x panels, iOS 6 UIKit checks (screen.scale == 2.0) inside initWithContentsOfFile: and:\n'
         '     *   1) fails to auto-upgrade foo.png -> foo@2x.png (causing DarkSix & other tweaks to load\n'
         '     *      blurry 57x57 1x icons instead of 114x114 @2x.png!),\n'
         '     *   2) does not recognize @3x.png suffixes (tagging them 1.0x -> 3x giant!) or tags @2x as 1x/3x.\n'
         '     * Upgrade plain .png lookups to @3x / @2x~iphone / @2x when present and enforce exact scale. */\n'
         '    id loadPath = path;\n'
         '    float wantScale = 0.0f;\n'
         '    if (path) {\n'
         '        const char *cp = [path UTF8String];\n'
         '        if (cp) {\n'
         '            size_t len = strlen(cp);\n'
         '            if (len > 4 && (strcmp(cp + len - 4, ".png") == 0 || strcmp(cp + len - 4, ".PNG") == 0)) {\n'
         '                int has3x = (len > 7 && strcmp(cp + len - 7, "@3x.png") == 0) ||\n'
         '                            (len > 14 && strcmp(cp + len - 14, "@3x~iphone.png") == 0);\n'
         '                int has2x = (len > 7 && strcmp(cp + len - 7, "@2x.png") == 0) ||\n'
         '                            (len > 14 && strcmp(cp + len - 14, "@2x~iphone.png") == 0);\n'
         '                if (has3x) {\n'
         '                    wantScale = 3.0f;\n'
         '                } else if (has2x) {\n'
         '                    wantScale = 2.0f;\n'
         '                } else if (len < 960) {\n'
         '                    char cand[1024];\n'
         '                    size_t stem = len - 4;\n'
         '                    const char *ext = cp + stem;\n'
         '                    static const char *const sufs[3] = { "@3x", "@2x~iphone", "@2x" };\n'
         '                    static const float scales[3] = { 3.0f, 2.0f, 2.0f };\n'
         '                    for (int i = 0; i < 3; i++) {\n'
         '                        size_t sl = strlen(sufs[i]);\n'
         '                        if (stem + sl + 5 < sizeof(cand)) {\n'
         '                            memcpy(cand, cp, stem);\n'
         '                            memcpy(cand + stem, sufs[i], sl);\n'
         '                            memcpy(cand + stem + sl, ext, 5);\n'
         '                            if (access(cand, 4) == 0) { /* R_OK = 4 on Darwin */\n'
         '                                id ns = [objc_getClass("NSString") stringWithUTF8String:cand];\n'
         '                                if (ns) {\n'
         '                                    loadPath = ns;\n'
         '                                    wantScale = scales[i];\n'
         '                                }\n'
         '                                break;\n'
         '                            }\n'
         '                        }\n'
         '                    }\n'
         '                }\n'
         '            }\n'
         '        }\n'
         '    }\n'
         '    id img = originalInitWithContentsOfFile(self, cmd, loadPath);\n'
         '    if (img && wantScale > 0.0f) {\n'
         '        float scale = [img scale];\n'
         '        if (scale != wantScale) {\n'
         '            void *cg = [img CGImage];\n'
         '            if (cg) {\n'
         '                id fixed = [[objc_getClass("UIImage") alloc] initWithCGImage:cg scale:wantScale orientation:0];\n'
         '                if (fixed) {\n'
         '                    [img release];\n'
         '                    return fixed;\n'
         '                }\n'
         '            }\n'
         '        }\n'
         '    }\n'
         '    return img;\n'
         '}'),
        ('    hookSharedArtwork();   // every UIKit process on the 6s family (N71/N66)\n    hookIndexSheetFormat();  // Photos camera roll thumbnail format\n    hookAlbumGrid();       // Photos camera roll / Settings wallpaper picker\n    _dyld_register_func_for_add_image(albumImageAdded);   // PhotoLibrary may load later (Preferences bundles)',
         '    hookSharedArtwork();   // every UIKit process on N56/N66/N71\n'
         '    hookPathForResource(); // fallback missing 1x PNG/artwork lookups to @2x on 3x panel\n'
         '    hookImageFileScale();  // auto-upgrade plain .png -> @3x/@2x and enforce exact Retina scale\n'
         '    hookIndexSheetFormat();  // Photos camera roll thumbnail format\n'
         '    hookAlbumGrid();       // Photos camera roll / Settings wallpaper picker\n'
         '    _dyld_register_func_for_add_image(albumImageAdded);   // PhotoLibrary may load later (Preferences bundles)'),
        ('static void hookPathForResource(void) {\n'
         '    Class cls = objc_getClass("NSBundle");\n'
         '    if (!cls) return;\n'
         '    void *method = class_getInstanceMethod(cls, @selector(pathForResource:ofType:));\n'
         '    if (!method) return;\n'
         '    originalPathForResource = (id (*)(id, SEL, id, id))method_setImplementation(method, (void *)pathForResource);\n'
         '}',
         'static void hookPathForResource(void) {\n'
         '    if (originalPathForResource) return; /* guard: hookPreferencesIconCache() also calls this! */\n'
         '    Class cls = objc_getClass("NSBundle");\n'
         '    if (!cls) return;\n'
         '    void *method = class_getInstanceMethod(cls, @selector(pathForResource:ofType:));\n'
         '    if (!method) return;\n'
         '    originalPathForResource = (id (*)(id, SEL, id, id))method_setImplementation(method, (void *)pathForResource);\n'
         '}'),
        ('static void hookImageFileScale(void) {\n'
         '    Class cls = objc_getClass("UIImage");\n'
         '    if (!cls) return;\n'
         '    void *method = class_getInstanceMethod(cls, @selector(initWithContentsOfFile:));\n'
         '    if (!method) return;\n'
         '    originalInitWithContentsOfFile = (id (*)(id, SEL, id))method_setImplementation(method, (void *)initWithContentsOfFile);\n'
         '}',
         'static void hookImageFileScale(void) {\n'
         '    if (originalInitWithContentsOfFile) return;\n'
         '    Class cls = objc_getClass("UIImage");\n'
         '    if (!cls) return;\n'
         '    void *method = class_getInstanceMethod(cls, @selector(initWithContentsOfFile:));\n'
         '    if (!method) return;\n'
         '    originalInitWithContentsOfFile = (id (*)(id, SEL, id))method_setImplementation(method, (void *)initWithContentsOfFile);\n'
         '}'),
        ('        hookPathForResource();\n        hookImageFileScale();',
         '        /* already hooked globally above */'),
    ):
        assert setup_m.count(a) == 1, f"skeuse_setup_layout.m anchor missing: {a[:60]}"
        setup_m = setup_m.replace(a, b)
    (src_dir / "skeuse_setup_layout.m").write_text(setup_m, encoding="utf-8")

    # 6. Copy wallpaper_heal, respring, 60fps OpenGL ES queue fix, panorama, googlemaps, savefield
    for nm in ("skeuse_wallpaper_heal.m", "skeuse_respring.m"):
        shutil.copy2(SKEUSE_TOOLS / nm, src_dir / nm)
    shutil.copy2(DS_TWEAK / "skeuse/skeuse_eagl_queue.c", src_dir / "skeuse_eagl_queue.c")
    for nm in ("panorama.c", "googlemaps.c", "savefield.c"):
        shutil.copy2(DS_TWEAK / nm, src_dir / nm)

    # 7. SpringBoard instant app-uninstall fix (adapted from Skeuse skeuse_sbfix.c):
    # Tapping the 'X' delete badge calls LBGetApplicationDocumentUsageInformation() in
    # Librarian.framework and blocks SpringBoard's main thread on a semaphore waiting for ubd
    # (which never replies on no-SEP iOS 10 XNU, freezing SpringBoard while icons keep jiggling).
    # Patch SpringBoard's lazy/non-lazy import pointers so the completion block fires immediately.
    (src_dir / "n56_uninstall_fix.c").write_text(
        """#include <stdint.h>
#include <string.h>
#include <dlfcn.h>
#include <mach-o/dyld.h>
#include <mach-o/loader.h>
#include <mach-o/nlist.h>

extern const char *getprogname(void);

struct n56_lb_block {
    void *isa;
    int flags;
    int reserved;
    void (*invoke)(void *, void *, void *);
};

static void n56_LBGetApplicationDocumentUsageInformation(void *app, void *queue, void *block) {
    (void)app;
    (void)queue;
    if (block) {
        struct n56_lb_block *b = (struct n56_lb_block *)block;
        if (b->invoke) b->invoke(block, (void *)0, (void *)0);
    }
}

static int n56_LBAppInfoFalse(void *info) {
    (void)info;
    return 0;
}

__attribute__((constructor))
static void n56_install_uninstall_fix(void) {
    const char *proc = getprogname();
    if (!proc || strcmp(proc, "SpringBoard") != 0) return;

    const struct mach_header *(*fn_hdr)(uint32_t) =
        (const struct mach_header *(*)(uint32_t))dlsym(RTLD_DEFAULT, "_dyld_get_image_header");
    intptr_t (*fn_slide)(uint32_t) =
        (intptr_t (*)(uint32_t))dlsym(RTLD_DEFAULT, "_dyld_get_image_vmaddr_slide");
    if (!fn_hdr || !fn_slide) return;

    const struct mach_header *mh = fn_hdr(0);
    intptr_t slide = fn_slide(0);
    if (!mh || mh->magic != MH_MAGIC) return;

    const struct segment_command *linkedit = (const struct segment_command *)0;
    const struct segment_command *data_seg = (const struct segment_command *)0;
    const struct symtab_command *symtab = (const struct symtab_command *)0;
    const struct dysymtab_command *dysymtab = (const struct dysymtab_command *)0;

    const uint8_t *p = (const uint8_t *)(mh + 1);
    for (uint32_t i = 0; i < mh->ncmds; i++) {
        const struct load_command *lc = (const struct load_command *)p;
        if (lc->cmd == LC_SEGMENT) {
            const struct segment_command *sg = (const struct segment_command *)lc;
            if (!strcmp(sg->segname, SEG_LINKEDIT)) linkedit = sg;
            else if (!strcmp(sg->segname, SEG_DATA)) data_seg = sg;
        } else if (lc->cmd == LC_SYMTAB) {
            symtab = (const struct symtab_command *)lc;
        } else if (lc->cmd == LC_DYSYMTAB) {
            dysymtab = (const struct dysymtab_command *)lc;
        }
        p += lc->cmdsize;
    }
    if (!linkedit || !data_seg || !symtab || !dysymtab) return;

    uintptr_t le_base = (uintptr_t)slide + linkedit->vmaddr - linkedit->fileoff;
    const struct nlist *syms = (const struct nlist *)(le_base + symtab->symoff);
    const char *strs = (const char *)(le_base + symtab->stroff);
    const uint32_t *ind = (const uint32_t *)(le_base + dysymtab->indirectsymoff);

    const struct section *sects = (const struct section *)(data_seg + 1);
    for (uint32_t i = 0; i < data_seg->nsects; i++) {
        uint32_t t = sects[i].flags & SECTION_TYPE;
        if (t != S_LAZY_SYMBOL_POINTERS && t != S_NON_LAZY_SYMBOL_POINTERS) continue;
        void **ptrs = (void **)((uintptr_t)slide + sects[i].addr);
        uint32_t cnt = sects[i].size / sizeof(void *);
        uint32_t base = sects[i].reserved1;
        for (uint32_t j = 0; j < cnt; j++) {
            uint32_t idx = ind[base + j];
            if (idx == INDIRECT_SYMBOL_ABS || idx == INDIRECT_SYMBOL_LOCAL || idx >= symtab->nsyms) continue;
            const char *name = strs + syms[idx].n_un.n_strx;
            if (!strcmp(name, "_LBGetApplicationDocumentUsageInformation")) {
                ptrs[j] = (void *)n56_LBGetApplicationDocumentUsageInformation;
            } else if (!strcmp(name, "_LBApplicationInfoHasLocalChanges") ||
                       !strcmp(name, "_LBApplicationInfoHasUbiquitousItems")) {
                ptrs[j] = (void *)n56_LBAppInfoFalse;
            }
        }
    }
}
""",
        encoding="utf-8",
    )

    # 8. Wallpaper Preview (16:9 -568h) + DarkSix Compatibility Fix (v3.7):
    #   (a) Stock iOS 6 PLIsTallScreen() checks exact currentMode.size == (640, 1136), which
    #       returns FALSE on 1080x1920 (N56AP), causing Settings -> Brightness & Wallpaper to
    #       load the 3:2 iPhone 4S overlays (226x328) and vertically squish both Lock/Home
    #       Screen previews & miniature Home Screen app icons. Redirect the overlay lookups
    #       to the 16:9 _2only_-568h@2x assets (226x385 = 113x192.5pt) at exact scale 2.0f.
    #   (b) DarkSix.dylib darkens/inverts WallpaperPreviewCell's 5 UIImageViews via TWO paths:
    #       (1) -[UIImageView setImage:] / didMoveToSuperview (exempts "UIAlert..." prefix), AND
    #       (2) -[UITableViewCell layoutSubviews] (0x14838 -> recursive walker 0x2c39c -> 0x2c0d0
    #           -> [subview setImage:darkened] at 0x2c8b8), which NEVER calls skipView() and
    #           re-renders images up to 360,000 px at 1x while darkening/inverting pixels
    #           (turning white 9:41 Lock Screen clock text pitch-black and making mini app icons
    #           blurry/dark).
    #       Promote WallpaperPreviewCell's 5 preview UIImageViews to a 0-ivar subclass
    #       "UIAlertSafePreviewImageView" that BOTH triggers DarkSix's skipView AND overrides
    #       setImage:/setHighlightedImage:/setBackgroundColor: to reject ANY call whose return
    #       address falls inside DarkSix.dylib's __TEXT segment [gDarkSixLo, gDarkSixHi).
    #   (c) DarkSix's -[UILabel setShadowColor:] (and CGContextSetShadowWithColor) does not
    #       exempt UIActionSheet/UIAlertButton and rewrites the light/white (0,+1) button
    #       highlight shadow to solid near-black (white=0.15, alpha=1.0), doubling every
    #       black glyph stroke on "Set Lock Screen / Set Home Screen / Set Both". Strip the
    #       corrupted shadow inside UIActionSheet/UIAlertButton when DarkSix is loaded.
    (src_dir / "n56_wallpaper_darksix_fix.m").write_text(
        r'''#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/sysctl.h>
#include <mach-o/dyld.h>
#include <mach-o/loader.h>

extern Class objc_getClass(const char *name);
extern const char *object_getClassName(id obj);
extern Class object_getClass(id obj);
extern Class object_setClass(id obj, Class cls);
extern Class objc_allocateClassPair(Class superclass, const char *name, size_t extraBytes);
extern void objc_registerClassPair(Class cls);
extern signed char class_addMethod(Class cls, SEL name, void *imp, const char *types);
extern void *class_getInstanceMethod(Class cls, SEL name);
extern void *class_getClassMethod(Class cls, SEL name);
extern void *method_getImplementation(void *m);
extern void *method_setImplementation(void *m, void *imp);
extern void *class_getInstanceVariable(Class cls, const char *name);
extern long ivar_getOffset(void *ivar);
extern size_t CGColorGetNumberOfComponents(void *color);
extern const float *CGColorGetComponents(void *color);

@interface NSObject
- (signed char)isKindOfClass:(Class)cls;
- (signed char)isEqualToString:(id)s;
- (id)pathForResource:(id)name ofType:(id)ofType;
+ (id)imageNamed:(id)name inBundle:(id)bundle;
+ (id)imageWithContentsOfFile:(id)path;
+ (id)imageWithCGImage:(void *)cg scale:(float)scale orientation:(int)orientation;
- (float)scale;
- (void *)CGImage;
- (void)setContentMode:(int)mode;
- (void)setClipsToBounds:(signed char)clip;
- (id)superview;
- (id)subviews;
- (unsigned)count;
- (id)objectAtIndex:(unsigned)idx;
- (id)textColor;
- (id)shadowColor;
- (void)setShadowColor:(id)color;
- (void)setTitleShadowColor:(id)color forState:(unsigned)state;
- (id)titleLabel;
- (void)setNeedsDisplay;
- (void *)CGColor;
@end

static int gDarkSixChecked;
static int gDarkSixPresent;
static uintptr_t gDarkSixLo;
static uintptr_t gDarkSixHi;
static Class gSafePreviewImgCls;
static int gWallPreviewHooked;
static void (*origUIImgViewSetImage)(id, SEL, id);
static void (*origUIImgViewSetHlImage)(id, SEL, id);
static void (*origUIViewSetBgColor)(id, SEL, id);

static int n56HasDarkSix(void) {
    if (gDarkSixChecked && gDarkSixPresent) return 1;
    uint32_t cnt = _dyld_image_count();
    for (uint32_t i = 0; i < cnt; i++) {
        const char *nm = _dyld_get_image_name(i);
        if (nm && strstr(nm, "DarkSix")) {
            gDarkSixPresent = 1;
            gDarkSixChecked = 1;
            const struct mach_header *mh = _dyld_get_image_header(i);
            intptr_t slide = _dyld_get_image_vmaddr_slide(i);
            if (mh && mh->magic == MH_MAGIC) {
                const uint8_t *p = (const uint8_t *)(mh + 1);
                for (uint32_t k = 0; k < mh->ncmds; k++) {
                    const struct load_command *lc = (const struct load_command *)p;
                    if (lc->cmd == LC_SEGMENT) {
                        const struct segment_command *sg = (const struct segment_command *)lc;
                        if (!strcmp(sg->segname, "__TEXT")) {
                            gDarkSixLo = (uintptr_t)(slide + (intptr_t)sg->vmaddr);
                            gDarkSixHi = gDarkSixLo + (uintptr_t)sg->vmsize;
                            break;
                        }
                    }
                    p += lc->cmdsize;
                }
            }
            return 1;
        }
    }
    gDarkSixChecked = 1;
    return 0;
}

static void n56SafePreviewSetImage(id self, SEL cmd, id img) {
    uintptr_t caller = (uintptr_t)__builtin_return_address(0);
    if (gDarkSixHi > gDarkSixLo && caller >= gDarkSixLo && caller < gDarkSixHi)
        return;
    if (origUIImgViewSetImage)
        origUIImgViewSetImage(self, cmd, img);
}

static void n56SafePreviewSetHlImage(id self, SEL cmd, id img) {
    uintptr_t caller = (uintptr_t)__builtin_return_address(0);
    if (gDarkSixHi > gDarkSixLo && caller >= gDarkSixLo && caller < gDarkSixHi)
        return;
    if (origUIImgViewSetHlImage)
        origUIImgViewSetHlImage(self, cmd, img);
}

static void n56SafePreviewSetBgColor(id self, SEL cmd, id color) {
    uintptr_t caller = (uintptr_t)__builtin_return_address(0);
    if (gDarkSixHi > gDarkSixLo && caller >= gDarkSixLo && caller < gDarkSixHi)
        return;
    if (origUIViewSetBgColor)
        origUIViewSetBgColor(self, cmd, color);
}

static float n56ColorLuma(id uiColor, float *outAlpha) {
    if (outAlpha) *outAlpha = 0.0f;
    if (!uiColor) return -1.0f;
    void *cg = [uiColor CGColor];
    if (!cg) return -1.0f;
    size_t n = CGColorGetNumberOfComponents(cg);
    const float *c = CGColorGetComponents(cg);
    if (!c) return -1.0f;
    if (n == 2) {
        if (outAlpha) *outAlpha = c[1];
        return c[0];
    }
    if (n == 4) {
        if (outAlpha) *outAlpha = c[3];
        return 0.299f * c[0] + 0.587f * c[1] + 0.114f * c[2];
    }
    return -1.0f;
}

/* --- Fix #1: 16:9 -568h Wallpaper.bundle overlays at exact scale 2.0f --- */
static id (*origImageNamedInBundle)(id, SEL, id, id);
static id n56ImageNamedInBundle(id self, SEL cmd, id name, id bundle) {
    int isWallOverlay = 0;
    id mapped = name;
    if (name && [name isKindOfClass:objc_getClass("NSString")]) {
        if ([name isEqualToString:@"homeScreenFrameOverlay"]) {
            mapped = @"homeScreenFrameOverlay_2only_-568h";
            isWallOverlay = 1;
        } else if ([name isEqualToString:@"lockScreenOverlay"]) {
            mapped = @"lockScreenOverlay_2only_-568h";
            isWallOverlay = 1;
        } else if ([name isEqualToString:@"lockScreenOverlayiPod"]) {
            mapped = @"lockScreenOverlayiPod_2only_-568h";
            isWallOverlay = 1;
        } else if ([name isEqualToString:@"homeScreenFrameOverlay_2only_-568h"] ||
                   [name isEqualToString:@"lockScreenOverlay_2only_-568h"] ||
                   [name isEqualToString:@"lockScreenOverlayiPod_2only_-568h"]) {
            isWallOverlay = 1;
        }
    }
    id img = origImageNamedInBundle(self, cmd, mapped, bundle);
    if (isWallOverlay) {
        if (!img && bundle) {
            id p = [bundle pathForResource:mapped ofType:@"png"];
            if (p) img = [self imageWithContentsOfFile:p];
        }
        if (img && [img scale] != 2.0f) {
            void *cg = [img CGImage];
            if (cg) {
                id fixed = [self imageWithCGImage:cg scale:2.0f orientation:0];
                if (fixed) img = fixed;
            }
        }
    }
    return img;
}

/* --- Fix #2: Protect WallpaperPreviewCell subviews from DarkSix darkening --- */
static void (*origWallCreateViews)(id, SEL);
static void (*origWallLayoutSubviews)(id, SEL);

static void n56EnsureSafePreviewClass(Class uiImgCls) {
    if (gSafePreviewImgCls || !uiImgCls) return;
    void *mSet = class_getInstanceMethod(uiImgCls, @selector(setImage:));
    if (mSet) origUIImgViewSetImage = (void (*)(id, SEL, id))method_getImplementation(mSet);
    void *mHl = class_getInstanceMethod(uiImgCls, @selector(setHighlightedImage:));
    if (mHl) origUIImgViewSetHlImage = (void (*)(id, SEL, id))method_getImplementation(mHl);
    Class uiViewCls = objc_getClass("UIView");
    if (uiViewCls) {
        void *mBg = class_getInstanceMethod(uiViewCls, @selector(setBackgroundColor:));
        if (mBg) origUIViewSetBgColor = (void (*)(id, SEL, id))method_getImplementation(mBg);
    }
    Class existing = objc_getClass("UIAlertSafePreviewImageView");
    if (existing) {
        gSafePreviewImgCls = existing;
        return;
    }
    Class pair = objc_allocateClassPair(uiImgCls, "UIAlertSafePreviewImageView", 0);
    if (pair) {
        class_addMethod(pair, @selector(setImage:), (void *)n56SafePreviewSetImage, "v@:@");
        class_addMethod(pair, @selector(setHighlightedImage:), (void *)n56SafePreviewSetHlImage, "v@:@");
        class_addMethod(pair, @selector(setBackgroundColor:), (void *)n56SafePreviewSetBgColor, "v@:@");
        objc_registerClassPair(pair);
        gSafePreviewImgCls = pair;
    }
}

static void n56ProtectWallpaperPreviewCell(id cell) {
    if (!cell) return;
    Class cls = object_getClass(cell);
    Class uiImgCls = objc_getClass("UIImageView");
    if (!cls || !uiImgCls) return;
    int darkSix = n56HasDarkSix();
    if (darkSix) n56EnsureSafePreviewClass(uiImgCls);
    static const char *const kIvars[5] = {
        "_lockScreenOverlayView",
        "_homeScreenFrameOverlayView",
        "_homeScreenIconsView",
        "_lockScreenWallpaperThumbnailView",
        "_homeScreenWallpaperThumbnailView",
    };
    for (int i = 0; i < 5; i++) {
        void *iv = class_getInstanceVariable(cls, kIvars[i]);
        if (!iv) continue;
        id v = *(id *)((char *)cell + ivar_getOffset(iv));
        if (!v) continue;
        if (darkSix && gSafePreviewImgCls && object_getClass(v) == uiImgCls) {
            object_setClass(v, gSafePreviewImgCls);
        }
        if (i == 2) {
            [v setContentMode:1];  /* ScaleAspectFit: keep mini icons crisp & un-squished */
            [v setClipsToBounds:1];
        } else if (i >= 3) {
            [v setContentMode:2];  /* ScaleAspectFill: fill 16:9 thumbnail cleanly */
            [v setClipsToBounds:1];
        }
    }
}

static void n56WallCreateViews(id self, SEL cmd) {
    origWallCreateViews(self, cmd);
    n56ProtectWallpaperPreviewCell(self);
}

static void n56WallLayoutSubviews(id self, SEL cmd) {
    n56ProtectWallpaperPreviewCell(self);
    origWallLayoutSubviews(self, cmd);
    n56ProtectWallpaperPreviewCell(self);
}

static void n56HookWallpaperPreviewCell(void) {
    if (gWallPreviewHooked) return;
    Class cls = objc_getClass("WallpaperPreviewCell");
    if (!cls) return;
    void *mCreate = class_getInstanceMethod(cls, @selector(_createViews));
    void *mLayout = class_getInstanceMethod(cls, @selector(layoutSubviews));
    if (mCreate)
        origWallCreateViews = (void (*)(id, SEL))method_setImplementation(mCreate, (void *)n56WallCreateViews);
    if (mLayout)
        origWallLayoutSubviews = (void (*)(id, SEL))method_setImplementation(mLayout, (void *)n56WallLayoutSubviews);
    if (mCreate || mLayout)
        gWallPreviewHooked = 1;
}

static void n56OnImageAdded(const struct mach_header *mh, intptr_t slide) {
    (void)mh;
    (void)slide;
    n56HookWallpaperPreviewCell();
}

/* --- Fix #3: Strip DarkSix's corrupted near-black shadow on UIActionSheet buttons --- */
static int n56IsInsideActionSheetOrAlert(id view) {
    id v = view;
    for (int depth = 0; v && depth < 8; depth++) {
        const char *cn = object_getClassName(v);
        if (cn && (strncmp(cn, "UIActionSheet", 13) == 0 ||
                   strncmp(cn, "UIAlertButton", 13) == 0 ||
                   strncmp(cn, "UIThreePartButton", 17) == 0 ||
                   strncmp(cn, "UIAlertView", 11) == 0 ||
                   strncmp(cn, "_UIAlert", 8) == 0)) {
            return 1;
        }
        v = [v superview];
    }
    return 0;
}

static void (*origLabelSetShadowColor)(id, SEL, id);
static void n56LabelSetShadowColor(id self, SEL cmd, id color) {
    if (color && n56HasDarkSix() && n56IsInsideActionSheetOrAlert(self)) {
        float a = 0.0f;
        float lum = n56ColorLuma(color, &a);
        if (a > 0.05f && lum > 0.55f) {
            color = 0;
        }
    }
    origLabelSetShadowColor(self, cmd, color);
}

static void n56CleanActionSheetLabels(id view, int depth) {
    if (!view || depth > 6) return;
    Class lblCls = objc_getClass("UILabel");
    Class btnCls = objc_getClass("UIButton");
    if (lblCls && [view isKindOfClass:lblCls]) {
        id tc = [view textColor];
        id sc = [view shadowColor];
        if (tc && sc) {
            float ta = 0.0f;
            float tl = n56ColorLuma(tc, &ta);
            if (ta > 0.05f && tl >= 0.0f && tl < 0.45f) {
                [view setShadowColor:0];
                [view setNeedsDisplay];
            }
        }
    } else if (btnCls && [view isKindOfClass:btnCls]) {
        id tlView = [view titleLabel];
        if (tlView) {
            id tc = [tlView textColor];
            float ta = 0.0f;
            float tl = tc ? n56ColorLuma(tc, &ta) : -1.0f;
            if (ta > 0.05f && tl >= 0.0f && tl < 0.45f) {
                [view setTitleShadowColor:0 forState:0];
                [view setTitleShadowColor:0 forState:1];
            }
        }
    }
    id subs = [view subviews];
    if (subs) {
        unsigned cnt = [subs count];
        for (unsigned i = 0; i < cnt; i++) {
            n56CleanActionSheetLabels([subs objectAtIndex:i], depth + 1);
        }
    }
}

static void (*origActionSheetLayout)(id, SEL);
static void n56ActionSheetLayout(id self, SEL cmd) {
    origActionSheetLayout(self, cmd);
    if (n56HasDarkSix()) {
        n56CleanActionSheetLabels(self, 0);
    }
}

@interface N56WallpaperDarkSixFix : NSObject
@end
@implementation N56WallpaperDarkSixFix
+ (void)load {
    char model[32] = {0};
    size_t sz = sizeof(model);
    if (sysctlbyname("hw.model", model, &sz, 0, 0) ||
        (strncmp(model, "N56", 3) && strncmp(model, "N66", 3) && strncmp(model, "N71", 3)))
        return;

    Class uiImage = objc_getClass("UIImage");
    if (!uiImage) return;

    void *mNamedInBundle = class_getClassMethod(uiImage, @selector(imageNamed:inBundle:));
    if (mNamedInBundle)
        origImageNamedInBundle = (id (*)(id, SEL, id, id))method_setImplementation(mNamedInBundle, (void *)n56ImageNamedInBundle);

    n56HookWallpaperPreviewCell();
    _dyld_register_func_for_add_image(n56OnImageAdded);

    if (n56HasDarkSix()) {
        Class uiLabel = objc_getClass("UILabel");
        if (uiLabel) {
            void *mShadow = class_getInstanceMethod(uiLabel, @selector(setShadowColor:));
            if (mShadow)
                origLabelSetShadowColor = (void (*)(id, SEL, id))method_setImplementation(mShadow, (void *)n56LabelSetShadowColor);
        }
        Class uiSheet = objc_getClass("UIActionSheet");
        if (uiSheet) {
            void *mSheetLayout = class_getInstanceMethod(uiSheet, @selector(layoutSubviews));
            if (mSheetLayout)
                origActionSheetLayout = (void (*)(id, SEL))method_setImplementation(mSheetLayout, (void *)n56ActionSheetLayout);
        }
    }
}
@end
''',
        encoding="utf-8",
    )

    objs: list[Path] = []
    for nm in (
        "n56_screen.c",
        "n56_keyboard.c",
        "n56_layout.m",
        "n56_sizes.m",
        "skeuse_setup_layout.m",
        "skeuse_wallpaper_heal.m",
        "skeuse_respring.m",
        "skeuse_eagl_queue.c",
        "panorama.c",
        "googlemaps.c",
        "savefield.c",
        "n56_uninstall_fix.c",
        "n56_wallpaper_darksix_fix.m",
    ):
        s = src_dir / nm
        o = tmp / f"fs_{s.stem}.o"
        compile_arm32(s, o, sdk_dir, compat_h)
        objs.append(o)

    out = OUT_DIR / "SkeuseFullScreen.dylib"
    link_macho32(
        objs,
        out,
        is_dylib=True,
        install_name="/Library/MobileSubstrate/DynamicLibraries/SkeuseFullScreen.dylib",
        tbd_paths=sorted(SKEUSE_TBD.glob("*.tbd")),
        dynamic_lookup=True,
        ldid_bin=None,
    )
    adhoc_sign_macho(out, "SkeuseFullScreen.dylib")
    (OUT_DIR / "SkeuseFullScreen.plist").write_text(
        '{ Filter = { Bundles = ( "com.apple.UIKit" ); }; }\n', encoding="utf-8"
    )
    return out


def build_n56_display_bundle(tmp: Path, sdk_dir: Path, compat_h: Path) -> Path:
    """Bien dich PreferenceBundle Settings -> N56AP Display (chon co tung app/game, Larger Icons, Respring)."""
    print("[8/8] Building N56Display.bundle (Settings -> N56AP Display per-app size & game scaler)...")
    src_m = tmp / "n56_settings.m"
    st = (DS_TWEAK / "settings.m").read_text(encoding="utf-8")
    for a, b in (
        ("UIGraphicsBeginImageContextWithOptions(sz, 0, 2.0f);",
         "UIGraphicsBeginImageContextWithOptions(sz, 0, 3.0f);"),
        ('id titles = ask ? [NSArray arrayWithObjects:@"Ask", @"iPhone 5", @"Enlarged", @"iPhone 6", (id)0]\n                    : [NSArray arrayWithObjects:@"iPhone 5", @"Enlarged", @"iPhone 6", (id)0];',
         'id titles = ask ? [NSArray arrayWithObjects:@"Default (Enlarged)", @"iPhone 5", @"Enlarged 5.5\\"", @"Full 5.5\\"", (id)0]\n                    : [NSArray arrayWithObjects:@"iPhone 5", @"Enlarged 5.5\\"", @"Full 5.5\\"", (id)0];'),
        ('id out = [NSMutableArray array], names[] = { @"iPhone 5", @"Enlarged", @"iPhone 6" }, texts[] = { @"Apps show at their original size.", @"Uses the iPhone 5\'s sizing but enlarged to fill the screen.", @"Forced to the iPhone 6\'s sizing. Will break some apps\' UI." };',
         'id out = [NSMutableArray array], names[] = { @"iPhone 5", @"Enlarged 5.5\\"", @"Full 5.5\\"" }, texts[] = { @"Original iPhone 5 size centered on screen.", @"Default for games & user apps: renders at iPhone 5/4 layout then zooms smoothly to fill 5.5\\".", @"Full 360x640 @3x native layout. Best for UIKit apps (Settings, Safari, Cydia, Veteris)." };'),
        ('[out addObject:group(@"User Apps", 0)]; add_rows(out, user, self, 0 /* Ask */, 1);',
         '[out addObject:group(@"User Apps", 0)]; add_rows(out, user, self, 2 /* Enlarged 5.5" default */, 1);'),
        ('/Library/PreferenceBundles/DoubleSix.bundle/size-%d.png',
         '/Library/PreferenceBundles/N56Display.bundle/size-%d.png'),
        ('[large setProperty:[NSNumber numberWithInt:1] forKey:@"default"];',
         '[large setProperty:[NSNumber numberWithInt:0] forKey:@"default"];'),
        ('id end = group(0, @"Made with \\u2764\\ufe0f by calvinkNT");',
         'id end = group(0, @"iPhone 6 Plus (N56AP 5.5\\" @3x) — Per-App Display & Game Scaler");'),
    ):
        assert st.count(a) == 1, f"settings.m anchor missing: {a[:60]}"
        st = st.replace(a, b)
    # Add minimal spawn.h declaration if absent in sdk_overlay
    st = "typedef int pid_t;\nint posix_spawn(pid_t *, const char *, const void *, const void *, char *const[], char *const[]);\n" + st.replace("#include <spawn.h>", "")
    src_m.write_text(st, encoding="utf-8")

    o = tmp / "n56_settings.o"
    compile_arm32(src_m, o, sdk_dir, compat_h)
    bdir = OUT_DIR / "N56Display.bundle"
    bdir.mkdir(parents=True, exist_ok=True)
    out = bdir / "N56Display"
    link_macho32(
        [o],
        out,
        is_dylib=False,
        is_bundle=True,
        tbd_paths=sorted(SKEUSE_TBD.glob("*.tbd")),
        dynamic_lookup=True,
        ldid_bin=None,
    )
    adhoc_sign_macho(out, "N56Display")

    import plistlib
    info_pl = {
        "CFBundleIdentifier": "com.n56ap.displaysettings",
        "CFBundleExecutable": "N56Display",
        "CFBundleName": "N56AP Display",
        "CFBundlePackageType": "BNDL",
        "CFBundleVersion": "1",
        "NSPrincipalClass": "DoubleSixController",
    }
    (bdir / "Info.plist").write_bytes(plistlib.dumps(info_pl, fmt=plistlib.FMT_BINARY))

    entry_pl = {
        "entry": {
            "bundle": "N56Display",
            "cell": "PSLinkCell",
            "detail": "DoubleSixController",
            "isController": True,
            "label": "N56AP Display",
        }
    }
    (OUT_DIR / "N56Display.plist").write_bytes(plistlib.dumps(entry_pl, fmt=plistlib.FMT_BINARY))

    # Resize preview PNGs (size-1..3.png) cleanly via Pillow if available, else copy as-is
    for i in (1, 2, 3):
        sp = DS_TWEAK / f"size-{i}.png"
        if sp.is_file():
            dp = bdir / f"size-{i}.png"
            try:
                from PIL import Image
                im = Image.open(sp)
                im.thumbnail((384, 384))
                im.save(dp, format="PNG")
            except Exception:
                shutil.copy2(sp, dp)
    return out


def build_n56_enhancements(tmp: Path, sdk_dir: Path, compat_h: Path) -> Path:
    """Bien dich SkeuseN56Enhancements.dylib (sbfix + enhancements + eagl_queue + maps + music + panorama + googlemaps + savefield)."""
    print("[2/7] Building SkeuseN56Enhancements.dylib (A8/iOS6 tweaks without 4.7\" overrides)...")
    src_dir = tmp / "enh_src"
    src_dir.mkdir(parents=True, exist_ok=True)
    t_dir = DS_TWEAK / "skeuse"

    sbfix = (t_dir / "skeuse_sbfix.c").read_text(encoding="utf-8")
    for a, b in (
        ('"_MKBGetDeviceLockState"', '"_skeuse_unused"'),
        ("    hook_passcode_objc();\n}\n\n#if SKEUSE_SIGNIN_TRACE", "}\n\n#if SKEUSE_SIGNIN_TRACE"),
    ):
        assert sbfix.count(a) == 1, f"sbfix anchor missing: {a}"
        sbfix = sbfix.replace(a, b)
    (src_dir / "skeuse_sbfix.c").write_text(sbfix, encoding="utf-8")

    maps = (t_dir / "skeuse_maps.c").read_text(encoding="utf-8")
    a_maps = '    if (skeuse_enh_disabled("maps", OFF_PATH)) return;\n'
    assert maps.count(a_maps) == 1, "maps anchor missing"
    maps = maps.replace(
        a_maps,
        a_maps + '    extern int access(const char *, int); if (!access("/Library/MobileSubstrate/DynamicLibraries/MapsX.dylib", 0)) return;\n',
    )
    (src_dir / "skeuse_maps.c").write_text(maps, encoding="utf-8")

    objs: list[Path] = []
    # sbfix voi getprogname=doublesix_sb_only
    o_sb = tmp / "enh_sbfix.o"
    compile_arm32(src_dir / "skeuse_sbfix.c", o_sb, sdk_dir, compat_h, ["-fblocks", "-Dgetprogname=doublesix_sb_only"])
    objs.append(o_sb)

    plain_list = [
        src_dir / "skeuse_maps.c",
        t_dir / "skeuse_enhancements.c",
        t_dir / "skeuse_eagl_queue.c",
        t_dir / "skeuse_music.c",
        DS_TWEAK / "sb_only.c",
        DS_TWEAK / "googlemaps.c",
        DS_TWEAK / "panorama.c",
        DS_TWEAK / "savefield.c",
    ]
    for s in plain_list:
        o = tmp / f"enh_{s.stem}.o"
        compile_arm32(s, o, sdk_dir, compat_h, ["-fblocks"])
        objs.append(o)

    out = OUT_DIR / "SkeuseN56Enhancements.dylib"
    link_macho32(
        objs,
        out,
        is_dylib=True,
        install_name="/Library/MobileSubstrate/DynamicLibraries/SkeuseN56Enhancements.dylib",
        tbd_paths=[t_dir / "compat_tbd/CoreFoundation.tbd", t_dir / "compat_tbd/libSystem.tbd"],
        dynamic_lookup=True,
        ldid_bin=None,
    )
    adhoc_sign_macho(out, "SkeuseN56Enhancements.dylib")
    (OUT_DIR / "SkeuseN56Enhancements.plist").write_text(
        '{ Filter = { Bundles = ( "com.apple.UIKit" ); }; }\n', encoding="utf-8"
    )
    return out


def build_torchfix(tmp: Path, sdk_dir: Path, compat_h: Path) -> Path:
    print("[3/7] Building SkeuseTorchFix.dylib...")
    o = tmp / "torchfix.o"
    compile_arm32(SKEUSE_TOOLS / "skeuse_torchfix.c", o, sdk_dir, compat_h)
    out = OUT_DIR / "SkeuseTorchFix.dylib"
    link_macho32(
        [o],
        out,
        is_dylib=True,
        install_name="/Library/MobileSubstrate/DynamicLibraries/SkeuseTorchFix.dylib",
        tbd_paths=[SKEUSE_TBD / "libSystem.tbd"],
        dynamic_lookup=True,
        ldid_bin=None,
    )
    adhoc_sign_macho(out, "SkeuseTorchFix.dylib")
    (OUT_DIR / "SkeuseTorchFix.plist").write_text(
        '{ Filter = { Executables = ( "mediaserverd" ); }; }\n', encoding="utf-8"
    )
    return out


def build_a5s_lockbot(tmp: Path, sdk_dir: Path, compat_h: Path) -> Path:
    print("[4/7] Building libA5sLockbot.dylib...")
    o = tmp / "a5s_lockbot.o"
    compile_arm32(A5S_DEV / "a5s_lockbot.c", o, sdk_dir, compat_h)
    out = OUT_DIR / "libA5sLockbot.dylib"
    link_macho32(
        [o],
        out,
        is_dylib=True,
        install_name="/usr/lib/libA5sLockbot.dylib",
        tbd_paths=[SKEUSE_TBD / "libSystem.tbd"],
        dynamic_lookup=True,
        ldid_bin=None,
    )
    adhoc_sign_macho(out, "libA5sLockbot.dylib")
    return out


def build_a5s_install(tmp: Path, sdk_dir: Path, compat_h: Path) -> Path:
    print("[5/7] Building libA5sInstall.dylib (Native AppSync v2: signed + unsigned/Veteris IPAs)...")
    cert_der = tmp / "a5s_cert.der"
    run([
        "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
        "-keyout", "/dev/null",
        "-subj", "/CN=Installed from your computer (N56AP)",
        "-days", "9000",
        "-outform", "DER",
        "-out", str(cert_der),
    ])
    der = cert_der.read_bytes()
    arr = ", ".join(f"0x{b:02x}" for b in der)
    (tmp / "a5s_cert.h").write_text(f"static const unsigned char a5s_cert[] = {{ {arr} }};\n", encoding="utf-8")

    libmis_tbd = tmp / "libmis.tbd"
    libmis_tbd.write_text(
        "--- !tapi-tbd\n"
        "tbd-version: 4\n"
        "targets: [ armv7s-ios ]\n"
        "install-name: /usr/lib/libmis.dylib\n"
        "exports:\n"
        "  - targets: [ armv7s-ios ]\n"
        "    symbols: [ _MISValidateSignature, _MISValidateSignatureAndCopyInfo, "
        "_kMISValidationInfoEntitlements, _kMISValidationInfoSignerCertificate, "
        "_kMISValidationInfoSigningID ]\n"
        "...\n",
        encoding="utf-8",
    )

    # Extend a5s_install.c to also interpose MISValidateSignature and allow unsigned/cracked
    # 32-bit IPAs (e.g. from Veteris) safely inside installd only (never touches SpringBoard).
    src_text = (A5S_DEV / "a5s_install.c").read_text(encoding="utf-8")
    old_decl = "extern int MISValidateSignatureAndCopyInfo(CFStringRef path, CFDictionaryRef opts, CFDictionaryRef *info);"
    new_decl = (
        "extern int MISValidateSignature(CFStringRef path, CFDictionaryRef opts);\n"
        "extern int MISValidateSignatureAndCopyInfo(CFStringRef path, CFDictionaryRef opts, CFDictionaryRef *info);"
    )
    assert old_decl in src_text, "a5s_install.c declaration changed"
    src_text = src_text.replace(old_decl, new_decl, 1)

    old_tail = """    int s = path ? read_signature(path, id, sizeof id, &ent) : 0;
    say("%s: Apple's check says %#x; %s%s", p, r, s > 0 ? "installing with its own signature, id " : s < 0 ? "refused, App Store encryption is still on" : "refused, no 32-bit code signature (run ldid -S on it)", s > 0 ? id : "");
    if (s <= 0) { if (ent) CFRelease(ent); return r; }
    if (info) {
        if (*info) CFRelease(*info);
        CFMutableDictionaryRef d = CFDictionaryCreateMutable(NULL, 0, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks), e = ent ? CFDictionaryCreateMutableCopy(NULL, 0, ent) : CFDictionaryCreateMutable(NULL, 0, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
        CFStringRef i = CFStringCreateWithCString(NULL, id, kCFStringEncodingUTF8);
        if (!CFDictionaryContainsKey(e, CFSTR("application-identifier"))) CFDictionarySetValue(e, CFSTR("application-identifier"), i);
        CFDictionarySetValue(d, kMISValidationInfoEntitlements, e); CFDictionarySetValue(d, kMISValidationInfoSigningID, i); CFRelease(i); CFRelease(e);
        CFDataRef c = CFDataCreate(NULL, a5s_cert, sizeof a5s_cert); CFDictionarySetValue(d, kMISValidationInfoSignerCertificate, c); CFRelease(c);   /* DER bytes on iOS 6 */
        *info = d;
    }
    if (ent) CFRelease(ent);
    return 0;
}
__attribute__((used, section("__DATA,__interpose"))) static const struct { const void *new_, *old; } swap[] = {{(void *)validate, (void *)MISValidateSignatureAndCopyInfo}};"""

    new_tail = """    int s = path ? read_signature(path, id, sizeof id, &ent) : 0;
    if (s < 0) {
        say("%s: Apple's check says %#x; refused, App Store FairPlay encryption is still on", p, r);
        if (ent) CFRelease(ent);
        return r;
    }
    if (s == 0) {
        /* Unsigned / cracked 32-bit IPA (e.g. Veteris): extract bundle ID from Info.plist if available */
        if (path) {
            char bp[1024];
            if (CFStringGetFileSystemRepresentation(path, bp, sizeof bp)) {
                CFURLRef u = CFURLCreateFromFileSystemRepresentation(NULL, (const UInt8 *)bp, strlen(bp), true);
                CFBundleRef b = u ? CFBundleCreate(NULL, u) : NULL;
                CFStringRef bid = b ? CFBundleGetIdentifier(b) : NULL;
                if (bid) CFStringGetCString(bid, id, sizeof id, kCFStringEncodingUTF8);
                if (b) CFRelease(b);
                if (u) CFRelease(u);
            }
        }
        if (!id[0]) strncpy(id, "com.n56.appsync", sizeof id - 1);
        say("%s: Apple's check says %#x; installing unsigned IPA via Native AppSync, id %s", p, r, id);
    } else {
        say("%s: Apple's check says %#x; installing with its own signature, id %s", p, r, id);
    }
    if (info) {
        if (*info) CFRelease(*info);
        CFMutableDictionaryRef d = CFDictionaryCreateMutable(NULL, 0, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
        CFMutableDictionaryRef e = ent ? CFDictionaryCreateMutableCopy(NULL, 0, ent) : CFDictionaryCreateMutable(NULL, 0, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
        CFStringRef i = CFStringCreateWithCString(NULL, id, kCFStringEncodingUTF8);
        if (!CFDictionaryContainsKey(e, CFSTR("application-identifier"))) CFDictionarySetValue(e, CFSTR("application-identifier"), i);
        CFDictionarySetValue(d, kMISValidationInfoEntitlements, e);
        CFDictionarySetValue(d, kMISValidationInfoSigningID, i);
        CFDictionarySetValue(d, CFSTR("SignerIdentity"), CFSTR("Apple iPhone OS Application Signing"));
        CFRelease(i);
        CFRelease(e);
        CFDataRef c = CFDataCreate(NULL, a5s_cert, sizeof a5s_cert);
        CFDictionarySetValue(d, kMISValidationInfoSignerCertificate, c);
        CFRelease(c);
        *info = d;
    }
    if (ent) CFRelease(ent);
    return 0;
}
static int validate_only(CFStringRef path, CFDictionaryRef opts) {
    (void)path; (void)opts;
    return 0;
}
__attribute__((used, section("__DATA,__interpose"))) static const struct { const void *new_, *old; } swap[] = {
    {(void *)validate, (void *)MISValidateSignatureAndCopyInfo},
    {(void *)validate_only, (void *)MISValidateSignature},
};"""

    assert old_tail in src_text, "a5s_install.c validate() body changed"
    src_text = src_text.replace(old_tail, new_tail, 1)
    src_n56 = tmp / "a5s_install_n56.c"
    src_n56.write_text(src_text, encoding="utf-8")

    o = tmp / "a5s_install.o"
    compile_arm32(src_n56, o, sdk_dir, compat_h, ["-I", str(tmp)])
    out = OUT_DIR / "libA5sInstall.dylib"
    link_macho32(
        [o],
        out,
        is_dylib=True,
        install_name="/usr/lib/libA5sInstall.dylib",
        tbd_paths=[libmis_tbd, SKEUSE_TBD / "CoreFoundation.tbd", SKEUSE_TBD / "libSystem.tbd"],
        dynamic_lookup=True,
        ldid_bin=None,
    )
    adhoc_sign_macho(out, "libA5sInstall.dylib")
    return out


def build_a5s_wifi_link(tmp: Path, sdk_dir: Path, compat_h: Path) -> Path:
    print("[6/7] Building a5s_wifi_link...")
    o = tmp / "a5s_wifi_link.o"
    compile_arm32(A5S_DEV / "a5s_wifi_link.c", o, sdk_dir, compat_h)
    out = OUT_DIR / "a5s_wifi_link"
    link_macho32(
        [o],
        out,
        is_dylib=False,
        tbd_paths=[SKEUSE_TBD / "libSystem.tbd"],
        dynamic_lookup=True,
        ldid_bin=None,
    )
    adhoc_sign_macho(out, "a5s_wifi_link")
    return out


def build_skeuse_tlsd(tmp: Path, sdk_dir: Path, compat_h: Path) -> Path:
    """Bien dich skeuse_tlsd (arm64 BearSSL, /usr/lib/dyld64) bang clang + ld64.lld."""
    print("[7/7] Building skeuse_tlsd (arm64 BearSSL -> /usr/lib/dyld64)...")
    bear_src = SKEUSE_ONDEV / "bearssl/src"
    bear_inc = SKEUSE_ONDEV / "bearssl/inc"
    tlsd_dir = tmp / "tlsd_objs"
    tlsd_dir.mkdir(parents=True, exist_ok=True)

    # Bo sung mot so dinh nghia arm64 Darwin cho skeuse_tlsd.c
    tlsd_h = tmp / "tlsd_darwin64.h"
    tlsd_h.write_text(
        "#pragma once\n"
        f'#include "{compat_h}"\n'
        "#include <sys/socket.h>\n"
        "#include <sys/un.h>\n"
        "#include <netinet/in.h>\n"
        "#include <arpa/inet.h>\n"
        "#include <netdb.h>\n"
        "#include <poll.h>\n"
        "#include <strings.h>\n"
        "#include <limits.h>\n"
        "#include <signal.h>\n"
        "#ifndef SIGPIPE\n#define SIGPIPE 13\n#endif\n"
        "#ifndef SIG_IGN\n#define SIG_IGN ((void (*)(int))1)\n#endif\n"
        "void (*signal(int, void (*)(int)))(int);\n"
        "#ifndef SOL_SOCKET\n#define SOL_SOCKET 0xffff\n#endif\n"
        "#ifndef SO_REUSEADDR\n#define SO_REUSEADDR 0x0004\n#endif\n"
        "#ifndef SO_RCVTIMEO\n#define SO_RCVTIMEO 0x1006\n#endif\n"
        "#ifndef SO_SNDTIMEO\n#define SO_SNDTIMEO 0x1005\n#endif\n"
        "#ifndef SOCK_STREAM\n#define SOCK_STREAM 1\n#endif\n"
        "#ifndef MSG_NOSIGNAL\n#define MSG_NOSIGNAL 0\n#endif\n"
        "#ifndef EINTR\n#define EINTR 4\n#endif\n"
        "#ifndef EAGAIN\n#define EAGAIN 35\n#endif\n"
        "#ifndef ECONNREFUSED\n#define ECONNREFUSED 61\n#endif\n"
        "int setsockopt(int, int, int, const void *, socklen_t);\n"
        "int bind(int, const struct sockaddr *, socklen_t);\n"
        "int listen(int, int);\n"
        "int accept(int, struct sockaddr *, socklen_t *);\n"
        "int shutdown(int, int);\n"
        "long strtol(const char *, char **, int);\n"
        "unsigned long strtoul(const char *, char **, int);\n"
        "unsigned long long strtoull(const char *, char **, int);\n"
        "int atoi(const char *);\n"
        "int printf(const char *, ...);\n"
        "int fflush(FILE *);\n"
        "extern FILE *__stdinp;\n"
        "extern FILE *__stdoutp;\n"
        "#ifndef stdin\n#define stdin __stdinp\n#endif\n"
        "#ifndef stdout\n#define stdout __stdoutp\n#endif\n"
        "int isspace(int);\n"
        "int isdigit(int);\n"
        "int isxdigit(int);\n"
        "int tolower(int);\n"
        "char *strchr(const char *, int);\n"
        "char *strrchr(const char *, int);\n"
        "char *strstr(const char *, const char *);\n"
        "int chmod(const char *, mode_t);\n"
        "int unlink(const char *);\n"
        "void *realloc(void *, size_t);\n"
        "void *calloc(size_t, size_t);\n"
        "FILE *fopen(const char *, const char *);\n"
        "size_t fread(void *, size_t, size_t, FILE *);\n"
        "int fclose(FILE *);\n"
        "int fseek(FILE *, long, int);\n"
        "long ftell(FILE *);\n",
        encoding="utf-8",
    )

    c_files = sorted(bear_src.rglob("*.c"))
    objs: list[Path] = []
    base_cmd = [
        CLANG,
        "-target", "arm64-apple-ios10.0",
        "-fno-stack-protector",
        "-fno-builtin",
        "-D_FORTIFY_SOURCE=0",
        "-nostdinc",
        "-isystem", str(sdk_dir),
        "-isystem", str(ROOT / "repos/n0ir/tools/sdk"),
        "-isystem", clang_resource_inc(),
        "-include", str(tlsd_h),
        "-Wno-everything",
    ]
    from concurrent.futures import ThreadPoolExecutor

    def _compile_bear(f: Path) -> Path:
        rel = str(f.relative_to(bear_src)).replace("/", "_")
        o = tlsd_dir / f"{rel}.o"
        run(base_cmd + ["-O2", "-I", str(bear_src), "-I", str(bear_inc), "-c", str(f), "-o", str(o)])
        return o

    with ThreadPoolExecutor(max_workers=os.cpu_count() or 4) as ex:
        bear_objs = list(ex.map(_compile_bear, c_files))

    def _link_arm64_bear(c_src: Path, out_name: str) -> Path:
        o_main = tlsd_dir / f"{out_name}.o"
        run(base_cmd + ["-O1", "-I", str(bear_inc), "-c", str(c_src), "-o", str(o_main)])
        objs = bear_objs + [o_main]

        defined: set[str] = set()
        undef: set[str] = set()
        for o in objs:
            m = lief.MachO.parse(str(o))
            assert m is not None and len(m) > 0
            b = m.at(0)
            for s in b.symbols:
                rt = int(s.raw_type)
                if (rt & 0x0E) == 0x0E:  # N_SECT
                    defined.add(s.name)
                elif (rt & 0x0E) == 0 and (rt & 0x01):
                    if s.value > 0:
                        defined.add(s.name)
                    else:
                        undef.add(s.name)
        need_syms = sorted((undef - defined) | {"dyld_stub_binder"})

        tbd_path = tmp / f"libSystem64_{out_name}.tbd"
        tbd_path.write_text(
            "--- !tapi-tbd\n"
            "tbd-version: 4\n"
            "targets: [ arm64-ios ]\n"
            "install-name: /usr/lib/libSystem.B.dylib\n"
            "exports:\n"
            "  - targets: [ arm64-ios ]\n"
            "    symbols: [ " + ", ".join(need_syms) + " ]\n"
            "...\n",
            encoding="utf-8",
        )

        out = OUT_DIR / out_name
        run([
            LD64_LLD,
            "-arch", "arm64",
            "-platform_version", "ios", "10.0", "10.0",
            "-bind_at_load",
            "-e", "_main",
            "-o", str(out),
            *[str(o) for o in objs],
            str(tbd_path),
        ])
        patch_dyld64(out)
        adhoc_sign_macho(out, out_name)
        os.chmod(out, 0o755)
        return out

    out_tlsd = _link_arm64_bear(SKEUSE_ONDEV / "skeuse_tlsd.c", "skeuse_tlsd")
    return out_tlsd


def build_n56_apt_http_32(tmp: Path, sdk_dir: Path, compat_h: Path) -> Path:
    """Bien dich n56_apt_http (32-bit armv7s BearSSL HTTP/HTTPS APT method -> /usr/lib/dyld).

    Bat buoc la 32-bit armv7s giong Cydia/dpkg/apt7-lib vi tien trinh Cydia (uid 501 mobile, 32-bit)
    goi execv() truc tiep /usr/lib/apt/methods/http — binary arm64 (/usr/lib/dyld64) bi kernel
    SIGKILL (signal 9) khi fork/exec tu Cydia 32-bit!
    """
    print("[8/9] Building n56_apt_http (native 32-bit armv7s BearSSL HTTP/HTTPS APT method -> /usr/lib/dyld)...")
    bear_src = SKEUSE_ONDEV / "bearssl/src"
    bear_inc = SKEUSE_ONDEV / "bearssl/inc"
    obj_dir = tmp / "apt_http32_objs"
    obj_dir.mkdir(parents=True, exist_ok=True)

    apt32_h = tmp / "apt32_darwin.h"
    apt32_h.write_text(
        "#pragma once\n"
        f'#include "{compat_h}"\n'
        "#include <sys/socket.h>\n"
        "#include <netinet/in.h>\n"
        "#include <arpa/inet.h>\n"
        "#include <netdb.h>\n"
        "#include <poll.h>\n"
        "#include <strings.h>\n"
        "#include <limits.h>\n"
        "#include <signal.h>\n"
        "#ifndef SIGPIPE\n#define SIGPIPE 13\n#endif\n"
        "#ifndef SIG_IGN\n#define SIG_IGN ((void (*)(int))1)\n#endif\n"
        "void (*signal(int, void (*)(int)))(int);\n"
        "#ifndef SOL_SOCKET\n#define SOL_SOCKET 0xffff\n#endif\n"
        "#ifndef SO_NOSIGPIPE\n#define SO_NOSIGPIPE 0x1022\n#endif\n"
        "#ifndef SOCK_STREAM\n#define SOCK_STREAM 1\n#endif\n"
        "#ifndef EINTR\n#define EINTR 4\n#endif\n"
        "#ifndef EAGAIN\n#define EAGAIN 35\n#endif\n"
        "#ifndef ECONNREFUSED\n#define ECONNREFUSED 61\n#endif\n"
        "int setsockopt(int, int, int, const void *, socklen_t);\n"
        "int getsockopt(int, int, int, void *, socklen_t *);\n"
        "long strtol(const char *, char **, int);\n"
        "unsigned long strtoul(const char *, char **, int);\n"
        "unsigned long long strtoull(const char *, char **, int);\n"
        "int atoi(const char *);\n"
        "int printf(const char *, ...);\n"
        "int fflush(FILE *);\n"
        "extern FILE *__stdinp;\n"
        "extern FILE *__stdoutp;\n"
        "#ifndef stdin\n#define stdin __stdinp\n#endif\n"
        "#ifndef stdout\n#define stdout __stdoutp\n#endif\n"
        "char *strchr(const char *, int);\n"
        "char *strrchr(const char *, int);\n"
        "char *strstr(const char *, const char *);\n"
        "int unlink(const char *);\n"
        "void *realloc(void *, size_t);\n"
        "void *calloc(size_t, size_t);\n"
        "FILE *fopen(const char *, const char *);\n"
        "char *fgets(char *, int, FILE *);\n"
        "int fclose(FILE *);\n",
        encoding="utf-8",
    )

    from concurrent.futures import ThreadPoolExecutor

    c_files = sorted(bear_src.rglob("*.c"))

    def _comp_bear32(f: Path) -> Path:
        rel = str(f.relative_to(bear_src)).replace("/", "_")
        o = obj_dir / f"{rel}.o"
        compile_arm32(f, o, sdk_dir, apt32_h, extra_flags=["-O2", "-I", str(bear_src), "-I", str(bear_inc)])
        return o

    with ThreadPoolExecutor(max_workers=os.cpu_count() or 4) as ex:
        objs = list(ex.map(_comp_bear32, c_files))

    o_main = obj_dir / "n56_apt_http.o"
    compile_arm32(ROOT / "scripts/_n56_apt_http.c", o_main, sdk_dir, apt32_h, extra_flags=["-O1", "-I", str(bear_inc)])
    objs.append(o_main)

    out = OUT_DIR / "n56_apt_http"
    link_macho32(
        objs,
        out,
        is_dylib=False,
        tbd_paths=[SKEUSE_TBD / "libSystem.tbd"],
        dynamic_lookup=True,
        ldid_bin=None,
    )
    adhoc_sign_macho(out, "n56_apt_http")
    os.chmod(out, 0o755)
    return out


def build_skeuse_tweaks_n56(tmp: Path, sdk_dir: Path, compat_h: Path) -> Path:
    """Bien dich skeuse_tweaks.dylib chuan 4 KB hardware page size cho N56AP.

    Sua bug nghiem trong cua ban DoubleSix 16 KB: trong _poke(), DoubleSix dung
    mask ~0x3fffUL (16 KB). Tren kernel N56AP 4 KB that, dyld dat skeuse_tweaks.dylib
    o boi 4 KB (0x1000..0x3000 mod 16 KB -> 75% lan khoi chay!), khien _poke (0x3910)
    va _skeuse_tramp_pool (0x4000) nam CUNG khoi 16 KB -> ngay lenh MSHookFunction()
    dau tien (WinterBoard/Activator/RocketBootstrap), _poke() tu xoa quyen execute
    trang code cua chinh no va SIGBUS ngay tai svc+4!

    Ban N56AP 4 KB:
      - _poke() dung trang 4 KB (~0xfffUL) khop hardware page size 4 KB cua kernel.
      - _skeuse_tramp_pool 32 KB (1024 slot MSHookFunction) dat trong section rieng
        can le 4 KB ca dau va cuoi -> khong bao gio chung trang 4 KB voi _poke hay stub.
      - _ms_mmap() dung 0xfff (4 KB).
      - Bao ve SkeuseFullScreen trong leave_out().
    """
    print("[9/9] Building skeuse_tweaks.dylib (TRUE 4KB N56AP tweak loader & MSHookFunction)...")
    src_dir = tmp / "skeuse_tweaks_n56"
    src_dir.mkdir(parents=True, exist_ok=True)

    # 1. Apply DoubleSix patch_tweaks.py logic to Skeuse/tools/skeuse_tweaks.c
    tw_c = (SKEUSE_TOOLS / "skeuse_tweaks.c").read_text(encoding="utf-8")
    for a, b in (
        ('    if (!strcmp(name, "MobileSafety")) return 1;\n',
         '    if (!strcmp(name, "MobileSafety")) return 1;\n'
         '    if (skeuse_tweak_bad(name)) { tlog("leaving out %s: it crashed this app", name, ""); return 1; }\n'),
        ("        void *h = dlopen(lp, RTLD_NOW | RTLD_GLOBAL);\n",
         "        skeuse_loading = want[i]; void *h = dlopen(lp, RTLD_NOW | RTLD_GLOBAL); skeuse_loading = NULL;\n"),
        ('open("/private/var/tmp/skeuse_tweaks.log", O_WRONLY | O_CREAT | O_APPEND, 0666)', "skeuse_log_open()"),
        ("    return any ? hits > 0 : hits == kinds;\n", "    (void)any; return hits > 0;\n"),
        ("void skeuse_ms_patch_msh(void);",
         "void skeuse_ms_patch_msh(void); extern const char *skeuse_loading; int skeuse_tweak_bad(const char *), skeuse_log_open(void);"),
    ):
        assert tw_c.count(a) == 1, f"skeuse_tweaks.c anchor missing: {a[:60]}"
        tw_c = tw_c.replace(a, b)
    (src_dir / "skeuse_tweaks.c").write_text(tw_c, encoding="utf-8")

    # 2. Patch DoubleSix/src/tweaks_stub.c for TRUE 4KB page size + 32KB isolated trampoline pool
    shutil.copy2(ROOT / "repos/DoubleSix/src/copylen.h", src_dir / "copylen.h")
    stub_c = (ROOT / "repos/DoubleSix/src/tweaks_stub.c").read_text(encoding="utf-8")
    for a, b in (
        ('__asm__(".section __TEXT,__skeuse_tr,regular,pure_instructions\\n.p2align 14\\n.globl _skeuse_tramp_pool\\n_skeuse_tramp_pool:\\n.space 16384\\n.text\\n");\n'
         'extern unsigned char skeuse_tramp_pool[16384];',
         '__asm__(".section __TEXT,__skeuse_tr,regular,pure_instructions\\n.p2align 12\\n.globl _skeuse_tramp_pool\\n_skeuse_tramp_pool:\\n.space 32768\\n.p2align 12\\n.text\\n");\n'
         'extern unsigned char skeuse_tramp_pool[32768];'),
        ('unsigned long pg = (unsigned long)to & ~0x3fffUL, len = (((unsigned long)to + n + 0x3fff) & ~0x3fffUL) - pg;',
         'unsigned long pg = (unsigned long)to & ~0xfffUL, len = (((unsigned long)to + n + 0xfffUL) & ~0xfffUL) - pg;'),
        ('unsigned d = fd >= 0 && !(flags & MAP_FIXED) ? off & 0x3fff : 0;',
         'unsigned d = fd >= 0 && !(flags & MAP_FIXED) ? off & 0xfff : 0;'),
        ('if (!strcmp(bad, "DoubleSix")) return;',
         'if (!strcmp(bad, "DoubleSix") || !strcmp(bad, "SkeuseFullScreen")) return;'),
    ):
        assert stub_c.count(a) == 1, f"tweaks_stub.c anchor missing: {a[:60]}"
        stub_c = stub_c.replace(a, b)

    # Provide exact Darwin ARM32 Mach/ucontext/sigaction/host_info declarations needed by tweaks_stub.c
    stub_hdr = """
#include <stdint.h>
#include <stddef.h>
#ifndef SIGSEGV
#define SIGSEGV 11
#endif
#ifndef SIGBUS
#define SIGBUS 10
#endif
#ifndef SIGILL
#define SIGILL 4
#endif
#ifndef SIGTRAP
#define SIGTRAP 5
#endif
#ifndef SIGABRT
#define SIGABRT 6
#endif
#ifndef SIGFPE
#define SIGFPE 8
#endif
#ifndef SIGALRM
#define SIGALRM 14
#endif
#ifndef SIG_DFL
#define SIG_DFL ((void (*)(int))0)
#endif
#ifndef MAP_FIXED
#define MAP_FIXED 0x0010
#endif
#ifndef INDIRECT_SYMBOL_ABS
#define INDIRECT_SYMBOL_ABS 0x40000000u
#endif
#ifndef S_NON_LAZY_SYMBOL_POINTERS
#define S_NON_LAZY_SYMBOL_POINTERS 0x6
#endif
#ifndef SECTION_TYPE
#define SECTION_TYPE 0x000000ffu
#endif
#ifndef HOST_BASIC_INFO
#define HOST_BASIC_INFO 1
#endif
typedef unsigned int vm_size_t;
typedef unsigned int vm_address_t;
typedef unsigned int thread_t;
typedef unsigned int *thread_act_array_t;
typedef unsigned int *thread_state_t;
typedef unsigned int host_t;
typedef int host_flavor_t;
typedef int *host_info_t;
struct host_basic_info {
    int max_cpus, avail_cpus;
    unsigned int memory_size;
    int cpu_type, cpu_subtype;
};
typedef struct host_basic_info *host_basic_info_t;
struct __n56_mcontext32 {
    unsigned int __es[3];     /* offset 0x00: exception, fsr, far */
    unsigned int __ss[17];    /* offset 0x0c: r0..r12, sp, lr, pc, cpsr */
};
typedef struct {
    int uc_onstack;
    unsigned int uc_sigmask;
    unsigned int uc_stack[3];
    void *uc_link;
    unsigned int uc_mcsize;
    struct __n56_mcontext32 *uc_mcontext; /* offset 0x1c verified vs Apple ARM32 ABI */
} ucontext_t;
void (*signal(int, void (*)(int)))(int);
int ftruncate(int, long long);
char *strsep(char **, const char *);
int task_threads(unsigned int, thread_act_array_t *, unsigned int *);
int thread_suspend(thread_t);
int thread_resume(thread_t);
int thread_get_state(thread_t, int, thread_state_t, unsigned int *);
int vm_read_overwrite(unsigned int, vm_address_t, vm_size_t, vm_address_t, vm_size_t *);
int host_info(host_t, host_flavor_t, host_info_t, unsigned int *);
thread_t pthread_mach_thread_np(void *);
void *pthread_self(void);
"""
    (src_dir / "tweaks_stub.c").write_text(stub_hdr + "\n" + stub_c, encoding="utf-8")

    o1 = src_dir / "skeuse_tweaks.o"
    o2 = src_dir / "tweaks_stub.o"
    compile_arm32(src_dir / "skeuse_tweaks.c", o1, sdk_dir, compat_h, extra_flags=["-I", str(src_dir)])
    compile_arm32(src_dir / "tweaks_stub.c", o2, sdk_dir, compat_h, extra_flags=["-I", str(src_dir)])

    out = OUT_DIR / "skeuse_tweaks.dylib"
    link_macho32(
        [o1, o2],
        out,
        is_dylib=True,
        install_name="/usr/lib/skeuse_tweaks.dylib",
        tbd_paths=[SKEUSE_TBD / "libSystem.tbd"],
        dynamic_lookup=True,
        ldid_bin=None,
    )
    adhoc_sign_macho(out, "skeuse_tweaks.dylib")
    os.chmod(out, 0o755)

    # Hard verification: 4KB page isolation of __TEXT,__skeuse_tr from ALL code/stub sections!
    m = lief.MachO.parse(str(out))
    assert m is not None and len(m) > 0
    b = m.at(0)
    syms = {s.name: s.value for s in b.symbols if (int(s.raw_type) & 0x0E) == 0x0E}
    pool_va = syms.get("_skeuse_tramp_pool")
    assert pool_va is not None and (pool_va & 0xFFF) == 0, f"_skeuse_tramp_pool not 4KB-aligned: {pool_va}"
    pool_end = pool_va + 32768
    for seg in b.segments:
        if seg.name != "__TEXT":
            continue
        for sec in seg.sections:
            if sec.name == "__skeuse_tr":
                assert sec.virtual_address == pool_va and sec.size >= 32768
                continue
            s_lo = sec.virtual_address & ~0xFFF
            s_hi = (sec.virtual_address + sec.size + 0xFFF) & ~0xFFF
            assert s_hi <= pool_va or s_lo >= pool_end, (
                f"Section {sec.name} ({sec.virtual_address:#x}..{sec.virtual_address+sec.size:#x}) "
                f"shares a 4KB page with _skeuse_tramp_pool ({pool_va:#x}..{pool_end:#x})!"
            )
    print(f"  [OK] Verified 4KB page isolation: _skeuse_tramp_pool @ {pool_va:#x}..{pool_end:#x} "
          f"(32 KB = 1024 hook slots, zero overlap with __text/__picsymbolstub4)")
    return out


def verify_binary(path: Path, expect_arch: str, expect_type: str) -> dict:
    raw = path.read_bytes()
    magic = struct.unpack_from("<I", raw, 0)[0]
    want_magic = 0xFEEDFACE if expect_arch == "armv7s" else 0xFEEDFACF
    if magic != want_magic:
        raise RuntimeError(f"{path}: bad magic 0x{magic:08x}, want 0x{want_magic:08x}")
    m = lief.MachO.parse(str(path))
    if m is None or len(m) == 0:
        raise RuntimeError(f"{path}: lief failed to parse Mach-O")
    b = m.at(0)
    ft = b.header.file_type
    want_ft = {
        "DYLIB": lief.MachO.Header.FILE_TYPE.DYLIB,
        "BUNDLE": lief.MachO.Header.FILE_TYPE.BUNDLE,
        "EXECUTE": lief.MachO.Header.FILE_TYPE.EXECUTE,
    }[expect_type]
    if ft != want_ft:
        raise RuntimeError(f"{path}: expected {expect_type}, got {ft}")
    if not b.has_code_signature:
        raise RuntimeError(f"{path}: missing LC_CODE_SIGNATURE (ldid -S failed)")
    # Verify every single CodeDirectory page hash matches the file bytes!
    cs = b.code_signature
    sb = raw[cs.data_offset : cs.data_offset + cs.data_size]
    sb_magic, _sb_len, sb_cnt = struct.unpack_from(">III", sb, 0)
    if sb_magic != 0xFADE0CC0 or sb_cnt < 1:
        raise RuntimeError(f"{path}: invalid CodeSignature SuperBlob magic={sb_magic:#x}")
    for ci in range(sb_cnt):
        _bt, boff = struct.unpack_from(">II", sb, 12 + ci * 8)
        bm = struct.unpack_from(">I", sb, boff)[0]
        if bm == 0xFADE0C02:
            _ver, _fl, hoff, _ioff, _nspec, ncode, cl, hsz, htype, _plat, pshift = struct.unpack_from(
                ">IIIIIIIBBBB", sb, boff + 8
            )
            hfn = hashlib.sha1 if htype == 1 else hashlib.sha256
            ps = 1 << pshift
            for s in range(ncode):
                chunk = raw[s * ps : min((s + 1) * ps, cl)]
                want = sb[boff + hoff + s * hsz : boff + hoff + (s + 1) * hsz]
                if hfn(chunk).digest() != want:
                    raise RuntimeError(f"{path}: CodeDirectory[{ci}] hash mismatch at page {s}!")
    info = {
        "file": path.name,
        "arch": expect_arch,
        "type": expect_type,
        "size": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "has_code_signature": bool(b.has_code_signature),
        "dylinker": b.dylinker.name if b.has_dylinker else None,
        "dylib_id": b.dylib_id.name if hasattr(b, "dylib_id") and b.dylib_id else None,
        "libs": [lib.name for lib in b.libraries],
    }
    if expect_arch == "arm64" and expect_type == "EXECUTE":
        assert info["dylinker"] == "/usr/lib/dyld64", f"{path}: bad dylinker {info['dylinker']}"
    print(f"  [OK] {path.name:28s} {expect_arch:6s} {info['type']:7s} {len(raw):8d} B  signed=True")
    return info


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="n56_build_") as td:
        tmp = Path(td)
        sdk_dir, compat_h = write_sdk_overlay(tmp / "sdk_overlay")
        ensure_extra_headers(sdk_dir)
        with (sdk_dir / "CoreFoundation/CoreFoundation.h").open("a", encoding="utf-8") as fh:
            fh.write(
                "\ntypedef struct __CFNotificationCenter *CFNotificationCenterRef;\n"
                "typedef void (*CFNotificationCallback)(CFNotificationCenterRef, void *, CFStringRef, const void *, CFDictionaryRef);\n"
                "typedef CFIndex CFNotificationSuspensionBehavior;\n"
                "#define CFNotificationSuspensionBehaviorDeliverImmediately 4\n"
                "CFNotificationCenterRef CFNotificationCenterGetDarwinNotifyCenter(void);\n"
                "void CFNotificationCenterAddObserver(CFNotificationCenterRef, const void *, CFNotificationCallback, CFStringRef, const void *, CFNotificationSuspensionBehavior);\n"
            )

        out_tlsd = build_skeuse_tlsd(tmp, sdk_dir, compat_h)
        out_apt = build_n56_apt_http_32(tmp, sdk_dir, compat_h)
        built = [
            (build_skeuse_fullscreen(tmp, sdk_dir, compat_h), "armv7s", "DYLIB"),
            (build_n56_enhancements(tmp, sdk_dir, compat_h), "armv7s", "DYLIB"),
            (build_torchfix(tmp, sdk_dir, compat_h), "armv7s", "DYLIB"),
            (build_a5s_lockbot(tmp, sdk_dir, compat_h), "armv7s", "DYLIB"),
            (build_a5s_install(tmp, sdk_dir, compat_h), "armv7s", "DYLIB"),
            (build_a5s_wifi_link(tmp, sdk_dir, compat_h), "armv7s", "EXECUTE"),
            (out_tlsd, "arm64", "EXECUTE"),
            (out_apt, "armv7s", "EXECUTE"),
            (build_skeuse_tweaks_n56(tmp, sdk_dir, compat_h), "armv7s", "DYLIB"),
            (build_n56_display_bundle(tmp, sdk_dir, compat_h), "armv7s", "BUNDLE"),
        ]

        print("\n=== Verifying compiled Mach-O binaries with lief ===")
        manifest = [verify_binary(p, arch, ftype) for p, arch, ftype in built]
        (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        print(f"\nALL {len(manifest)} N56AP binaries compiled & verified -> {OUT_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
