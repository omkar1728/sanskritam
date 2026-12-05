"""Offline pack format: writer, reader and verifier. The format is specified in PACK_FORMAT.md.

Pure standard library; no network, database or models.
"""
import gzip
import hashlib
import json
import os
import re
import struct
import zlib
from pathlib import Path

FORMAT = "sloka-offline-pack"
INDEX_FORMAT = "sloka-offline-index"
FORMAT_VERSION = 1
READER_VERSION = 1
MANIFEST = "manifest.json"
HEADER = b"SLPK" + struct.pack("<HH", 1, 0)
DEFAULT_TARGET = 100 * 1024 * 1024
DEFAULT_LEAD_MS = 400
DEFAULT_LIBRARY_ID = "sloka-library"
CODECS = ("raw", "gz")

PACK_RE = re.compile(r"pack-([0-9]{4,})-([0-9a-f]{8})\.slpk")
BOOK_RE = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")
SHA_RE = re.compile(r"[0-9a-f]{64}")


class PackError(Exception):
    """code: NO_MANIFEST, BAD_MANIFEST, UNSUPPORTED_VERSION, BAD_INDEX, BAD_PACK, MISSING_FILE,
    SIZE_MISMATCH, SHORT_READ, CRC_MISMATCH, BAD_BLOB, NO_KEY, BAD_ITEM, BLOB_TOO_LARGE, CONFLICT."""

    def __init__(self, code, message):
        super().__init__(f"{code}: {message}")
        self.code = code


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(obj):
    """Canonical UTF-8 JSON (sorted keys, no spaces), so an unchanged record gives unchanged bytes."""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def gzip_bytes(data):
    """Deterministic single-member gzip: mtime 0, no file name, fixed OS byte on every Python version."""
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    return (b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x02\xff" + c.compress(data) + c.flush()
            + struct.pack("<II", zlib.crc32(data), len(data) & 0xFFFFFFFF))


def _decode(stored, codec, what):
    if codec == "raw":
        return stored
    try:
        return gzip.decompress(stored)
    except (OSError, EOFError, zlib.error) as e:
        raise PackError("BAD_BLOB", f"{what}: gzip failed: {e}")


def _is_int(v, low=0):
    return type(v) is int and v >= low


def _file_sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _need_file(path, size):
    if not path.is_file():
        raise PackError("MISSING_FILE", f"{path.name} is missing")
    got = path.stat().st_size
    if got != size:
        raise PackError("SIZE_MISMATCH", f"{path.name} is {got} bytes, expected {size}")


# ---------------------------------------------------------------- reading

def read_manifest(directory):
    path = Path(directory) / MANIFEST
    if not path.is_file():
        raise PackError("NO_MANIFEST", f"no {MANIFEST} in {directory}")
    try:
        m = json.loads(path.read_bytes().decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        raise PackError("BAD_MANIFEST", f"not UTF-8 JSON: {e}")

    def bad(why):
        raise PackError("BAD_MANIFEST", why)

    if not isinstance(m, dict) or m.get("format") != FORMAT:
        bad(f"format is not {FORMAT!r}")
    if not _is_int(m.get("min_reader_version"), 1):
        bad("min_reader_version")
    if m["min_reader_version"] > READER_VERSION:
        raise PackError("UNSUPPORTED_VERSION",
                        f"library needs reader {m['min_reader_version']}, this reader is {READER_VERSION}")
    if not _is_int(m.get("format_version"), 1):
        bad("format_version")
    if not isinstance(m.get("library_id"), str) or not m["library_id"]:
        bad("library_id")
    if not _is_int(m.get("generation"), 1):
        bad("generation")
    if not _is_int(m.get("lead_ms")):
        bad("lead_ms")
    if not isinstance(m.get("notices"), list) or not all(isinstance(n, str) for n in m["notices"]):
        bad("notices")
    for field in ("packs", "indexes"):
        if not isinstance(m.get(field), list):
            bad(field)
        names, books = set(), set()
        for f in m[field]:
            if not isinstance(f, dict) or not isinstance(f.get("name"), str):
                bad(f"{field} item")
            if not _is_int(f.get("bytes"), 1) or not isinstance(f.get("sha256"), str) or not SHA_RE.fullmatch(f["sha256"]):
                bad(f"{field} {f.get('name')}: bytes or sha256")
            if field == "packs":
                if not PACK_RE.fullmatch(f["name"]) or f["bytes"] < len(HEADER):
                    bad(f"pack {f['name']!r}")
            else:
                book = f.get("book")
                if not isinstance(book, str) or not BOOK_RE.fullmatch(book) or book in books:
                    bad(f"index book {book!r}")
                books.add(book)
                if f["name"] != f"index-{m['generation']}-{book}.json.gz":
                    bad(f"index name {f['name']!r}")
            if f["name"] in names:
                bad(f"duplicate name {f['name']}")
            names.add(f["name"])
    return m


def _read_index(directory, info, manifest, pack_sizes):
    path = Path(directory) / info["name"]
    _need_file(path, info["bytes"])
    raw = path.read_bytes()
    if sha256_hex(raw) != info["sha256"]:
        raise PackError("BAD_INDEX", f"{info['name']}: sha256 mismatch")

    def bad(why):
        raise PackError("BAD_INDEX", f"{info['name']}: {why}")

    try:
        d = json.loads(_decode(raw, "gz", info["name"]).decode("utf-8"))
    except (UnicodeDecodeError, ValueError, PackError) as e:
        bad(f"unreadable: {e}")
    if not isinstance(d, dict) or d.get("format") != INDEX_FORMAT or not isinstance(d.get("entries"), dict):
        bad("not an index")
    for field, want in (("format_version", FORMAT_VERSION), ("library_id", manifest["library_id"]),
                        ("generation", manifest["generation"]), ("book", info["book"])):
        if d.get(field) != want:
            bad(f"{field} does not match the manifest")
    for key, e in d["entries"].items():
        if not isinstance(e, list) or len(e) != 6:
            bad(f"entry {key!r} is not a 6-element array")
        pack, off, length, codec, crc, sha = e
        if not (isinstance(pack, str) and pack in pack_sizes):
            bad(f"entry {key!r}: unknown pack")
        if not (_is_int(off, len(HEADER)) and _is_int(length, 1) and off + length <= pack_sizes[pack]):
            bad(f"entry {key!r}: range outside pack")
        if codec not in CODECS or not _is_int(crc) or crc > 0xFFFFFFFF:
            bad(f"entry {key!r}: codec or crc32")
        if not (isinstance(sha, str) and SHA_RE.fullmatch(sha)):
            bad(f"entry {key!r}: sha256")
    return d["entries"]


class PackReader:
    """Loads manifest and indexes (any problem there raises). Packs are only checked when a blob is read."""

    def __init__(self, directory):
        self.directory = Path(directory)
        self.manifest = read_manifest(self.directory)
        sizes = {p["name"]: p["bytes"] for p in self.manifest["packs"]}
        self._sizes = sizes
        self.books = {}  # book -> {key: entry}
        self.entries = {}
        for info in self.manifest["indexes"]:
            entries = _read_index(self.directory, info, self.manifest, sizes)
            dup = self.entries.keys() & entries.keys()
            if dup:
                raise PackError("BAD_INDEX", f"key {sorted(dup)[0]!r} is in two indexes")
            self.books[info["book"]] = entries
            self.entries.update(entries)

    def keys(self):
        return sorted(self.entries)

    def __contains__(self, key):
        return key in self.entries

    def read_stored(self, key):
        if key not in self.entries:
            raise PackError("NO_KEY", f"{key!r} is not in the library")
        pack, off, length, _codec, crc, _sha = self.entries[key]
        path = self.directory / pack
        _need_file(path, self._sizes[pack])
        with open(path, "rb") as f:
            f.seek(off)
            data = f.read(length)
        if len(data) != length:
            raise PackError("SHORT_READ", f"{pack}: short read for {key!r}")
        if zlib.crc32(data) != crc:
            raise PackError("CRC_MISMATCH", f"{pack}: CRC32 mismatch for {key!r}")
        return data

    def get(self, key):
        """Decoded bytes of a key."""
        stored = self.read_stored(key)
        return _decode(stored, self.entries[key][3], key)

    def get_json(self, key):
        return json.loads(self.get(key).decode("utf-8"))


def verify(directory):
    """Full check of every listed file and every entry. Returns {"ok": bool, "errors": [str]}."""
    try:
        r = PackReader(directory)
    except PackError as e:
        return {"ok": False, "errors": [str(e)]}
    errors = []
    by_pack = {}
    for key, e in r.entries.items():
        by_pack.setdefault(e[0], []).append((e[1], key, e))
    for p in r.manifest["packs"]:
        path = r.directory / p["name"]
        try:
            _need_file(path, p["bytes"])
        except PackError as e:
            errors.append(str(e))
            # still check the entries of a truncated or grown pack
            if not path.is_file():
                continue
        if _file_sha(path) != p["sha256"]:
            errors.append(f"BAD_PACK: {p['name']}: sha256 mismatch")
        with open(path, "rb") as f:
            if f.read(len(HEADER)) != HEADER:
                errors.append(f"BAD_PACK: {p['name']}: bad header")
            for off, key, (_, _, length, codec, crc, sha) in sorted(by_pack.get(p["name"], [])):
                f.seek(off)
                data = f.read(length)
                if len(data) != length:
                    errors.append(f"SHORT_READ: {p['name']}: {key}")
                elif zlib.crc32(data) != crc:
                    errors.append(f"CRC_MISMATCH: {p['name']}: {key}")
                elif sha256_hex(data) != sha:
                    errors.append(f"BAD_BLOB: {p['name']}: {key}: sha256 mismatch")
                else:
                    try:
                        _decode(data, codec, key)
                    except PackError as e:
                        errors.append(str(e))
    return {"ok": not errors, "errors": errors}


# ---------------------------------------------------------------- writing

def _atomic_write(path, data):
    """Write via a temp file and rename. A file that already holds these bytes is left untouched."""
    if path.is_file() and path.stat().st_size == len(data) and _file_sha(path) == sha256_hex(data):
        return
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _sync_dir(directory):
    fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_packs(items, out_dir, previous_dir=None, *, target_size=DEFAULT_TARGET, rebase=False,
                library_id=None, notices=(), lead_ms=DEFAULT_LEAD_MS):
    """Write a complete library into out_dir and return stats.

    items: iterable, in fill order, of (book, key, data, codec). It is the WHOLE new library: keys left out
    are removed. data is the decoded bytes, or a zero-argument callable returning them (so audio need not
    all be in RAM; at most about one pack is buffered). codec "gz" makes the writer compress.

    previous_dir defaults to out_dir when out_dir already has a manifest. Blobs whose stored sha256 is in
    the previous indexes keep their location; other blobs go into new packs. rebase=True repacks everything.
    No file is ever deleted. manifest.json is written last.
    """
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    if previous_dir is None and (out / MANIFEST).is_file():
        previous_dir = out
    prev_dir = None if previous_dir is None else Path(previous_dir)
    current = read_manifest(out) if (out / MANIFEST).is_file() else None
    protected = {f["name"]: f["sha256"] for f in current["packs"] + current["indexes"]} if current else {}

    prev = reader = None
    if prev_dir is not None:
        if rebase:  # only numbering is needed, so a damaged previous library can still be rebased
            prev = read_manifest(prev_dir)
        else:
            reader = PackReader(prev_dir)
            prev = reader.manifest
        if library_id is None:
            library_id = prev["library_id"]
        elif library_id != prev["library_id"] and not rebase:
            raise PackError("CONFLICT", "library_id differs from the previous library (use rebase)")
    if current and (prev is None or current["generation"] > prev["generation"]):
        raise PackError("CONFLICT", "out_dir holds a newer library than previous_dir")
    library_id = library_id or DEFAULT_LIBRARY_ID
    if not _is_int(lead_ms):
        raise PackError("BAD_ITEM", "lead_ms must be a non-negative integer")
    notices = list(notices)

    old_loc = {}  # stored sha256 -> (pack, off, len, crc32)
    if reader:
        for key in reader.keys():
            pack, off, length, _, crc, sha = reader.entries[key]
            old_loc.setdefault(sha, (pack, off, length, crc))

    number = max((int(PACK_RE.fullmatch(p["name"])[1]) for p in prev["packs"]), default=0) if prev else 0
    new_packs, entries, seen = [], {}, set()
    placed = {}  # stored sha256 -> [pack or None while open, off, len, crc32]
    buf = bytearray(HEADER)
    pending = []  # entries and locations that await the open pack's name

    def put(name, data):
        path = out / name
        if name in protected and protected[name] != sha256_hex(data):
            raise PackError("CONFLICT", f"refusing to change published file {name}")
        _atomic_write(path, data)

    def close():
        nonlocal buf, number
        if len(buf) == len(HEADER):
            return
        number += 1
        data = bytes(buf)
        digest = sha256_hex(data)
        name = f"pack-{number:04d}-{digest[:8]}.slpk"
        put(name, data)
        new_packs.append({"name": name, "bytes": len(data), "sha256": digest})
        for record in pending:
            record[0] = name
        pending.clear()
        buf = bytearray(HEADER)

    for book, key, data, codec in items:
        if not isinstance(book, str) or not BOOK_RE.fullmatch(book):
            raise PackError("BAD_ITEM", f"bad book {book!r}")
        if not isinstance(key, str) or not key or key.startswith("/") or "?" in key:
            raise PackError("BAD_ITEM", f"bad key {key!r}")
        if key in seen:
            raise PackError("BAD_ITEM", f"duplicate key {key!r}")
        if codec not in CODECS:
            raise PackError("BAD_ITEM", f"{key}: bad codec {codec!r}")
        seen.add(key)
        if callable(data):
            data = data()
        if not isinstance(data, (bytes, bytearray)):
            raise PackError("BAD_ITEM", f"{key}: data must be bytes")
        stored = gzip_bytes(data) if codec == "gz" else bytes(data)
        if not stored:
            raise PackError("BAD_ITEM", f"{key}: empty blob")
        sha = sha256_hex(stored)
        if sha in old_loc:
            record = list(old_loc[sha])
        elif sha in placed:
            record = placed[sha]
        else:
            if len(HEADER) + len(stored) > target_size:
                raise PackError("BLOB_TOO_LARGE", f"{key}: {len(stored)} bytes do not fit target {target_size}")
            if len(buf) + len(stored) > target_size:
                close()
            record = placed[sha] = [None, len(buf), len(stored), zlib.crc32(stored)]
            pending.append(record)
            buf += stored
        entries.setdefault(book, {})[key] = (record, codec, sha)
    close()

    # location records are final now
    index_entries = {book: {k: [r[0], r[1], r[2], codec, r[3], sha] for k, (r, codec, sha) in es.items()}
                     for book, es in entries.items()}
    flat = [e for es in index_entries.values() for e in es.values()]
    used = {e[0] for e in flat}
    old_packs = [p for p in prev["packs"] if p["name"] in used] if reader else []

    superseded = 0
    if reader:
        live = {(e[0], e[1]): e[2] for e in flat}
        for p in prev["packs"]:
            superseded += p["bytes"] - len(HEADER) - sum(n for (name, _), n in live.items() if name == p["name"])

    # reused packs must be intact before a new manifest points at them
    for p in old_packs:
        src, dst = prev_dir / p["name"], out / p["name"]
        _need_file(src, p["bytes"])
        if _file_sha(src) != p["sha256"]:
            raise PackError("BAD_PACK", f"{p['name']}: sha256 mismatch in the previous library (use rebase)")
        if src.resolve() != dst.resolve():
            put(p["name"], src.read_bytes())

    packs = old_packs + new_packs
    unchanged = bool(reader) and not new_packs and packs == prev["packs"] and index_entries == reader.books \
        and notices == prev["notices"] and lead_ms == prev["lead_ms"] and prev["format_version"] == FORMAT_VERSION
    generation = 1 if prev is None else prev["generation"] + (0 if unchanged else 1)

    indexes = []
    for book in sorted(index_entries):
        data = gzip_bytes(json_bytes({"format": INDEX_FORMAT, "format_version": FORMAT_VERSION,
                                      "library_id": library_id, "generation": generation, "book": book,
                                      "entries": index_entries[book]}))
        name = f"index-{generation}-{book}.json.gz"
        put(name, data)
        indexes.append({"name": name, "bytes": len(data), "sha256": sha256_hex(data), "book": book})

    manifest = {"format": FORMAT, "format_version": FORMAT_VERSION, "min_reader_version": 1,
                "library_id": library_id, "generation": generation, "lead_ms": lead_ms, "notices": notices,
                "packs": packs, "indexes": indexes}
    _sync_dir(out)
    _atomic_write(out / MANIFEST, (json.dumps(manifest, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    _sync_dir(out)

    listed = {f["name"] for f in packs + indexes}
    new_names = {p["name"] for p in new_packs}
    return {
        "generation": generation,
        "unchanged": unchanged,
        "keys": len(seen),
        "packs": [{"name": p["name"], "bytes": p["bytes"], "new": p["name"] in new_names} for p in packs],
        "indexes": [{"name": i["name"], "bytes": i["bytes"], "book": i["book"]} for i in indexes],
        "total_pack_bytes": sum(p["bytes"] for p in packs),
        "new_bytes": sum(p["bytes"] for p in new_packs),
        "superseded_bytes": superseded,
        "unlisted_files": sorted(f.name for f in out.iterdir()
                                 if f.name not in listed and (f.name.startswith(("pack-", "index-")))),
    }
