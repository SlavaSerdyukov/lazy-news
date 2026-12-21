"""Optional local raster attachments for approved intake revisions."""
import argparse
import hashlib
import json
import os
import re
import sqlite3
import struct
import subprocess
import sys
import zlib
from datetime import timedelta
from pathlib import Path

from lazy_news import intake

LIMIT = 2 * 1024 * 1024
MAGIC = b"\x89PNG\r\n\x1a\n"


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def sanitize(raw):
    """Accept only single-frame, noninterlaced 8-bit RGB with optional plain text."""
    if len(raw) > LIMIT or not raw.startswith(MAGIC):
        raise ValueError("PNG required")
    offset = len(MAGIC)
    data = bytearray()
    for index in range(128):
        size, kind = struct.unpack_from(">I4s", raw, offset)
        part = raw[offset+8:offset+8+size]
        if len(part) != size or raw[offset:offset+size+12] != chunk(kind, part):
            raise ValueError("invalid chunk")
        offset += size + 12
        if index == 0:
            if kind != b"IHDR" or size != 13 or part[8:] != bytes([8, 2, 0, 0, 0]):
                raise ValueError("unsupported profile")
            header = part
            width, height = struct.unpack_from(">II", part)
            if not (1 <= width <= 2048 and 1 <= height <= 2048 and width * height <= 1_000_000):
                raise ValueError("dimensions")
        elif kind == b"IDAT" and size:
            data.extend(part)
        elif kind == b"tEXt" and not data and size <= 4096:
            continue
        elif kind == b"IEND" and not size and offset == len(raw) and data:
            break
        else:
            raise ValueError("unsupported chunk")
    else:
        raise ValueError("chunk limit")

    # Every byte value is valid for an RGB channel under each of the five
    # reversible filters. Preserve the filtered samples without resampling.
    stride = 1 + 3 * width
    expected = stride * height
    decoder = zlib.decompressobj()
    pixels = decoder.decompress(data, expected + 1)
    if (len(pixels) != expected or not decoder.eof or decoder.unused_data
            or decoder.unconsumed_tail or any(f > 4 for f in pixels[::stride])):
        raise ValueError("invalid scanlines")
    clean = MAGIC + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b"")
    if len(clean) > LIMIT:
        raise ValueError("output size")
    return clean


PNG_RIGHTS = "verified-private-display-lossless-recompression-strip-text"
JPEG_RIGHTS = {
    "verified-private-display-jpeg-to-png-strip-metadata": "full",
    "verified-private-display-jpeg-to-png-strip-metadata-half-size": "half",
}


def convert(raw, scale):
    if len(raw) > LIMIT or scale not in ("full", "half"):
        raise ValueError("JPEG input")
    from lazy_news import prerequisites
    prerequisites.jpeg()
    worker = Path(__file__).resolve().with_name("jpeg_worker.py")
    with os.fdopen(os.memfd_create("jpeg-rgb"), "w+b") as output:
        try:
            subprocess.run([sys.executable, "-I", "-B", str(worker), scale], input=raw,
                           stdout=output, stderr=subprocess.DEVNULL, cwd="/", close_fds=True,
                           env={"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"},
                           timeout=5, check=True)
        except subprocess.SubprocessError:
            raise ValueError("JPEG rejected") from None
        output.seek(0)
        header, rgb = output.read(8), output.read(3_000_001)
    if len(header) != 8:
        raise ValueError("short output")
    w, h = struct.unpack(">II", header)
    if not (0 < w <= 2048 and 0 < h <= 2048 and w*h <= 1_000_000 and len(rgb) == 3*w*h):
        raise ValueError("RGB bounds")
    rows = b"".join(b"\0" + rgb[i:i+3*w] for i in range(0, len(rgb), 3*w))
    return sanitize(MAGIC + chunk(b"IHDR", header + bytes([8, 2, 0, 0, 0]))
                    + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


FIELDS = set("original_sha256 article page creator credit policy license reviewed expires alt_ru alt_en "
             "rights people exceptions endorsement credit_links".split())


def review(raw, row):
    if row["provider"] not in ("fixture", "eso", "earth") or len(raw) > 4096:
        raise ValueError("metadata limit")
    m = json.loads(raw.decode(), object_pairs_hook=intake.unique)
    if (type(m) is not dict or m.keys() != FIELDS or any(
            type(v) is not str or not 1 <= len(v) <= 280 or not v.isprintable()
            or v != v.strip() or "<" in v or ">" in v for v in m.values())):
        raise ValueError("metadata")
    page = (r"https://www\.eso\.org/public/images/(eso[0-9]{4})[a-z]/"
            if row["provider"] == "eso" else r"https://fixture\.invalid/images/(demo[0-9]{4})[a-z]/")
    match = re.fullmatch(page, m["page"])
    associated = match and match[1] == row["item"]
    if row["provider"] == "earth":
        photo = row["story"].get("photo")
        associated = (photo and m["page"] == row["url"] and m["original_sha256"] == photo["sha256"]
                      and m["credit"] == m["creator"] == photo["credit"])
    start, end = map(intake.timestamp, (m["reviewed"], m["expires"]))
    if (not re.fullmatch("[a-f0-9]{64}", m["original_sha256"])
            or not associated or m["article"] != row["url"]
            or m["license"] != row["license"] or m["policy"] != row["policy"]
            or m["rights"] not in (PNG_RIGHTS, *JPEG_RIGHTS)
            or any(m[k] != "none" for k in ("people", "exceptions", "endorsement", "credit_links"))
            or not intake.timestamp(row["reviewed"]) <= start <= intake.now() < end <= start + timedelta(hours=24)):
        raise ValueError("asset not cleared")
    return m


SCHEMA = """CREATE TABLE IF NOT EXISTS asset(
    id TEXT PRIMARY KEY, revision INTEGER NOT NULL UNIQUE REFERENCES record,
    metadata BLOB NOT NULL CHECK(length(metadata)<=4096),
    png BLOB NOT NULL CHECK(length(png)<=2097152),
    binding TEXT NOT NULL, reviewer INTEGER NOT NULL,
    revoked TEXT, revoked_by INTEGER) STRICT"""


def binding(rid, digest, metadata):
    return hashlib.sha256(f"{rid}:{digest}:".encode() + metadata).hexdigest()


def approve(db, rid, metadata, raw):
    row = intake.check(db, rid, "approve")
    m = review(metadata, row)
    if len(raw) > LIMIT or hashlib.sha256(raw).hexdigest() != m["original_sha256"]:
        raise ValueError("unreviewed file")
    scale = JPEG_RIGHTS.get(m["rights"])
    png = convert(raw, scale) if scale else sanitize(raw)
    review(metadata, row)
    intake.check(db, rid, "approve")
    digest = hashlib.sha256(png).hexdigest()
    db.execute(SCHEMA)
    db.execute("INSERT INTO asset(id,revision,metadata,png,binding,reviewer) VALUES(?,?,?,?,?,?)",
               (digest, rid, metadata, png, binding(rid, digest, metadata), os.getuid()))
    return digest


def revoke(db, digest):
    changed = db.execute("UPDATE asset SET revoked=CURRENT_TIMESTAMP,revoked_by=? "
                         "WHERE id=? AND revoked IS NULL", (os.getuid(), digest))
    if not changed.rowcount:
        raise ValueError("unknown or revoked asset")


def attachment(db, rid, row, requested=None):
    """Return only valid image metadata and bytes from the caller's read snapshot."""
    try:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='asset'").fetchone():
            return None
        result = db.execute("SELECT id,metadata,png,binding FROM asset WHERE revision=? "
                            "AND revoked IS NULL AND length(png)<=? AND length(metadata)<=4096",
                            (rid, LIMIT)).fetchone()
        if not result:
            return None
        digest, metadata, png, seal = result
        if hashlib.sha256(png).hexdigest() != digest or binding(rid, digest, metadata) != seal:
            return None
        m = review(metadata, row)
        if digest == requested and sanitize(png) != png:
            return None
        public = {k: m[k] for k in ("creator", "credit", "page", "alt_ru", "alt_en")}
        if m["rights"] in JPEG_RIGHTS:
            public["jpeg"] = JPEG_RIGHTS[m["rights"]]
        return dict(public, id=digest), png, intake.timestamp(m["expires"])
    except (ValueError, sqlite3.Error, RecursionError, struct.error, zlib.error):
        return None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("approve").add_argument("revision", type=int)
    commands.add_parser("revoke").add_argument("digest")
    args = parser.parse_args()
    try:
        if args.action == "approve":
            metadata = sys.stdin.buffer.readline(4097)
            raw = sys.stdin.buffer.read(LIMIT + 1)
            with intake.database(args.database) as db:
                result = approve(db, args.revision, metadata, raw)
            print(result)
        else:
            with intake.database(args.database) as db:
                revoke(db, args.digest)
    except (ValueError, OverflowError, OSError, sqlite3.Error, RecursionError, struct.error, zlib.error):
        sys.exit("Asset operation rejected")
