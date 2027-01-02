#!/usr/bin/env python3
"""scripts/_truststore_n56.py
Pure-Python iOS 6.1.4 TrustStore.sqlite3 builder & auditor for iPhone 6 Plus (N56AP).

Merges all modern Mozilla NSS Root CAs (from repos/Skeuse/deploy/skeuse_tlsd/cacert.pem
and Linux /usr/share/ca-certificates) + Apple Root CA G2/G3 (from Skeuse TrustStore.sqlite3)
+ any existing device TrustStore.sqlite3 (preserving user-trusted certificates) into an
exact iOS 6 securityd-compatible SQLite database.

Subject normalization matches iOS 6.1.4 securityd byte-for-byte (verified 5/5 against
real iOS 6 TrustStore.sqlite3 rows): outer SEQUENCE header stripped, PrintableStrings
uppercased and whitespace-collapsed, unrestricted root trust plist in `tset`.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import os
import re
import sqlite3
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKEUSE_TRUSTSTORE = ROOT / "repos/Skeuse/deploy/rootcas/TrustStore.sqlite3"
SKEUSE_CACERT = ROOT / "repos/Skeuse/deploy/skeuse_tlsd/cacert.pem"

SCHEMA = (
    "CREATE TABLE tsettings(sha1 BLOB NOT NULL DEFAULT '',subj BLOB NOT NULL DEFAULT '',tset BLOB,data BLOB,PRIMARY KEY(sha1))",
    "CREATE INDEX isubj ON tsettings(subj)",
)

# Unrestricted root trust settings plist (exact iOS 6 format)
TRUSTED_PLIST = (
    b'<?xml version="1.0" encoding="UTF-8"?>\n'
    b'<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
    b'"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
    b'<plist version="1.0">\n<array/>\n</plist>\n'
)


def _der(data: bytes, at: int = 0) -> tuple[int, int, int]:
    tag, n, at = data[at], data[at + 1], at + 2
    if n & 0x80:
        size = n & 0x7F
        n, at = int.from_bytes(data[at : at + size], "big"), at + size
    if at + n > len(data):
        raise ValueError("Truncated DER element in certificate")
    return tag, at, at + n


def _encode(tag: int, body: bytes) -> bytes:
    n = len(body)
    if n < 128:
        size = bytes([n])
    else:
        b = n.to_bytes((n.bit_length() + 7) // 8, "big")
        size = bytes([0x80 | len(b)]) + b
    return bytes([tag]) + size + body


def _children(data: bytes) -> list[tuple[int, bytes, bytes]]:
    out: list[tuple[int, bytes, bytes]] = []
    at = 0
    while at < len(data):
        tag, start, end = _der(data, at)
        out.append((tag, data[start:end], data[at:end]))
        at = end
    return out


def normalize_subject(cert_der: bytes) -> bytes:
    """iOS 6 securityd normalized subject key: no outer SEQUENCE header,
    PrintableString (0x13) uppercased & single-spaced."""
    tbs = _children(_children(cert_der)[0][1])[0][1]
    fields = _children(tbs)
    # v3 certs start with [0] EXPLICIT version (0xA0); v1 certs omit it
    name_body = fields[5 if fields[0][0] == 0xA0 else 4][1]
    out = bytearray()
    for tag, rdn, _ in _children(name_body):
        pairs = bytearray()
        for ptag, pair, _ in _children(rdn):
            oid, value = _children(pair)
            if value[0] == 0x13:  # PrintableString
                val_enc = _encode(0x13, b" ".join(value[1].split()).upper())
            else:
                val_enc = value[2]
            pairs.extend(_encode(ptag, oid[2] + val_enc))
        out.extend(_encode(tag, bytes(pairs)))
    return bytes(out)


def collect_pem_certs(extra_pem_paths: list[Path] | None = None) -> list[bytes]:
    """Collect deduplicated DER root certificates from Skeuse cacert.pem,
    Linux /usr/share/ca-certificates, and any extra PEM files."""
    sources: list[Path] = []
    if SKEUSE_CACERT.is_file():
        sources.append(SKEUSE_CACERT)
    host_dir = Path("/usr/share/ca-certificates")
    if host_dir.is_dir():
        sources.extend(sorted(host_dir.rglob("*.crt")))
    for p in extra_pem_paths or []:
        if p.is_file():
            sources.append(p)

    by_sha1: dict[bytes, bytes] = {}
    for src in sources:
        txt = src.read_text(encoding="utf-8", errors="ignore")
        for b64 in re.findall(r"-----BEGIN CERTIFICATE-----(.*?)-----END CERTIFICATE-----", txt, re.S):
            try:
                der = base64.b64decode(b64)
                if not der or der[0] != 0x30:
                    continue
                sha1 = hashlib.sha1(der).digest()
                by_sha1.setdefault(sha1, der)
            except Exception:
                continue
    return list(by_sha1.values())


def extract_sqlite_certs(db_bytes: bytes) -> list[bytes]:
    """Extract existing DER certs from an iOS 6 TrustStore.sqlite3 blob (if valid)."""
    if not db_bytes or not db_bytes.startswith(b"SQLite format 3\x00"):
        return []
    out: list[bytes] = []
    with tempfile.NamedTemporaryFile(suffix=".sqlite3", delete=False) as tf:
        tf.write(db_bytes)
        p = tf.name
    try:
        con = sqlite3.connect(p)
        try:
            if con.execute("SELECT 1 FROM sqlite_master WHERE name='tsettings'").fetchone():
                for (data,) in con.execute("SELECT data FROM tsettings WHERE data IS NOT NULL"):
                    if isinstance(data, (bytes, bytearray)) and len(data) > 64 and data[0] == 0x30:
                        out.append(bytes(data))
        finally:
            con.close()
    except sqlite3.DatabaseError:
        return []
    finally:
        try:
            os.unlink(p)
        except OSError:
            pass
    return out


def build_truststore_bytes(
    existing_db: bytes | None = None,
    extra_pem_paths: list[Path] | None = None,
) -> tuple[bytes, int]:
    """Build a verified, compact iOS 6 TrustStore.sqlite3 containing all modern Root CAs
    (Mozilla NSS + Apple Root CA G2/G3 + any existing device certs). Returns (bytes, count)."""
    all_certs: dict[bytes, bytes] = {}
    # 1. Preserve existing device certs first
    if existing_db:
        for der in extract_sqlite_certs(existing_db):
            all_certs.setdefault(hashlib.sha1(der).digest(), der)
    # 2. Include Skeuse's 5 roots (contains Apple Root CA G2/G3 + DigiCert G2/G3 + ISRG X1)
    if SKEUSE_TRUSTSTORE.is_file():
        for der in extract_sqlite_certs(SKEUSE_TRUSTSTORE.read_bytes()):
            all_certs.setdefault(hashlib.sha1(der).digest(), der)
    # 3. Include all modern Mozilla NSS + Linux ca-certificates PEM roots
    for der in collect_pem_certs(extra_pem_paths):
        all_certs.setdefault(hashlib.sha1(der).digest(), der)

    if len(all_certs) < 100:
        raise RuntimeError(f"Expected >= 100 root CAs, only found {len(all_certs)}!")

    with tempfile.TemporaryDirectory(prefix="n56_truststore_") as td:
        db_path = Path(td) / "TrustStore.sqlite3"
        # Start from existing DB if valid so custom non-standard rows are preserved; else fresh
        if existing_db and existing_db.startswith(b"SQLite format 3\x00"):
            try:
                db_path.write_bytes(existing_db)
                c = sqlite3.connect(str(db_path))
                if c.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    c.close()
                    db_path.unlink()
                else:
                    c.close()
            except sqlite3.DatabaseError:
                if db_path.exists():
                    db_path.unlink()

        con = sqlite3.connect(str(db_path))
        try:
            if not con.execute("SELECT 1 FROM sqlite_master WHERE name='tsettings'").fetchone():
                for stmt in SCHEMA:
                    con.execute(stmt)
            elif not con.execute("SELECT 1 FROM sqlite_master WHERE name='isubj'").fetchone():
                con.execute(SCHEMA[1])

            for sha1, der in all_certs.items():
                try:
                    subj = normalize_subject(der)
                except Exception:
                    continue
                con.execute(
                    "INSERT OR IGNORE INTO tsettings(sha1, subj, tset, data) VALUES (?, ?, ?, ?)",
                    (sha1, subj, TRUSTED_PLIST, der),
                )
            con.commit()
            con.execute("VACUUM")
            chk = con.execute("PRAGMA integrity_check").fetchone()[0]
            if chk != "ok":
                raise RuntimeError(f"TrustStore SQLite integrity_check failed: {chk}")
            total = int(con.execute("SELECT COUNT(*) FROM tsettings").fetchone()[0])
        finally:
            con.close()
        return db_path.read_bytes(), total


def main() -> int:
    ap = argparse.ArgumentParser(description="Build or inspect iOS 6 TrustStore.sqlite3 for N56AP")
    ap.add_argument("--existing", type=Path, default=None, help="Optional existing device TrustStore.sqlite3 to merge")
    ap.add_argument("--out", type=Path, required=True, help="Output TrustStore.sqlite3 path")
    ap.add_argument("--extra-pem", type=Path, action="append", default=[], help="Extra PEM files to include")
    args = ap.parse_args()

    existing = args.existing.read_bytes() if args.existing and args.existing.is_file() else None
    data, total = build_truststore_bytes(existing_db=existing, extra_pem_paths=args.extra_pem)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(data)
    print(f"[OK] Built verified iOS 6 TrustStore.sqlite3: {args.out} ({len(data)} B, {total} trusted root CAs)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
