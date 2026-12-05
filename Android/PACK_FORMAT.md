# Offline pack format, version 1

Contract between the exporter (`Android/packfmt.py` is the reference writer, reader and verifier), the native
`SlokaData` plugin and the TypeScript reader. Golden test data: `Android/tests/fixtures/golden/`.

A library is one flat folder (no subfolders):

| File | Content |
|---|---|
| `manifest.json` | root; the only file with a fixed name |
| `index-<generation>-<book>.json.gz` | gzipped JSON: logical key to blob location |
| `pack-NNNN-<hash8>.slpk` | 8-byte header, then concatenated blobs |

Only files listed in `manifest.json` belong to the library. **Readers ignore all other files** (old indexes,
unused packs, `*.tmp`).

All integers are non-negative JSON integers below 2^53. All hashes are 64 lowercase hex digits. All text is
UTF-8 without BOM. Sizes and offsets are in bytes.

## manifest.json

Plain (not compressed) JSON object. Whitespace and key order are not significant. All fields are required.
Readers ignore unknown extra fields.

```json
{
  "format": "sloka-offline-pack",
  "format_version": 1,
  "min_reader_version": 1,
  "library_id": "sloka-library",
  "generation": 1,
  "lead_ms": 400,
  "notices": ["text to show in Settings"],
  "packs":   [{"name": "pack-0001-0123abcd.slpk", "bytes": 104857000, "sha256": "..."}],
  "indexes": [{"name": "index-1-common.json.gz", "bytes": 512, "sha256": "...", "book": "common"}]
}
```

| Field | Rule |
|---|---|
| `format` | exactly `"sloka-offline-pack"` |
| `format_version` | integer >= 1; the version the writer produced (information only) |
| `min_reader_version` | integer >= 1; the reader refuses the library if this exceeds its own version (1) |
| `library_id` | non-empty string; stays the same across updates of one library |
| `generation` | integer >= 1; goes up by 1 whenever the published content changes |
| `lead_ms` | silence before the chant in each MP3. Informational: alignment times already include it, **do not add it again** |
| `notices` | array of strings (may be empty) |
| `packs[]` | `name` matches `^pack-[0-9]{4,}-[0-9a-f]{8}\.slpk$`; `bytes` >= 8 is the whole file size; `sha256` of the whole file; names unique. May be empty only if there are no entries |
| `indexes[]` | `book` matches `^[a-z0-9][a-z0-9_-]{0,39}$`, unique; `name` is exactly `index-<generation>-<book>.json.gz`; `bytes` >= 1 and `sha256` are of the compressed file |

`generation` in names is plain decimal with no padding. There are no timestamps, so output is reproducible.

## File naming

- `NNNN`: pack sequence number, decimal, zero-padded to at least 4 digits. A new pack is numbered above every
  pack in the previous manifest. Numbers can have gaps. Readers must not derive anything from the number.
- `<hash8>`: first 8 hex digits of the SHA-256 of the whole pack file. Writers use it; readers need not check it.
- `book`: grouping of keys into index files. The reader loads **all** listed indexes and merges them into one
  key map; it must not depend on which book a key is in. Convention for the exporter: `common` (epics list,
  kanda list, meters, voices) and `ramayana-k<N>` for everything belonging to kanda N.

## Pack file

Bytes 0..7: header, `53 4C 50 4B 01 00 00 00`, that is ASCII `SLPK`, uint16 little-endian pack version `1`,
uint16 little-endian reserved `0`. In base64: `U0xQSwEAAAA=`.

From byte 8: blobs, back to back, no padding, no per-blob headers. A blob lies entirely inside one pack. One
sarga may be spread over several packs. A pack is never modified after it is written. The default maximum pack
size (header included) is 100 MiB; the target is a writer option and **not** a reader rule (readers accept any
size). Within one write run, every new pack except the last is at least (target - largest blob) bytes.

Several keys may point at the same location (identical stored bytes). A pack may also contain dead bytes that
no entry points at (superseded by an update).

## Index file

One gzip member containing this JSON object:

```json
{
  "format": "sloka-offline-index",
  "format_version": 1,
  "library_id": "sloka-library",
  "generation": 1,
  "book": "common",
  "entries": {
    "meters": ["pack-0001-0123abcd.slpk", 8, 123, "gz", 3735928559, "...sha256..."]
  }
}
```

`library_id`, `generation` and `book` must equal the manifest's values for this index; `format_version` is 1.

Each entry is an array of exactly 6 elements:

| # | Name | Type | Meaning |
|---|---|---|---|
| 0 | pack | string | pack file **name** (not a position); must be in `manifest.packs` |
| 1 | off | integer >= 8 | absolute byte offset in the pack file |
| 2 | len | integer >= 1 | stored length; `off + len <= pack bytes` |
| 3 | codec | `"raw"` or `"gz"` | `raw`: stored bytes are the content. `gz`: stored bytes are one gzip member |
| 4 | crc32 | integer 0..4294967295 | CRC-32 (IEEE, as in zlib/gzip), **unsigned**, of the STORED bytes |
| 5 | sha256 | string | SHA-256 of the STORED bytes |

A key appears at most once across all indexes. The writer stores JSON records as `gz` and MP3 as `raw`, but a
reader must follow the entry's codec, not guess from the key.

## Logical keys

A key is the GET API path without `/api/`, with no leading slash, no query string, and **no percent-encoding**.
A reader that receives a URL path such as `/api/verses/a%20b` strips `/api/` and any `?...`, then applies
`decodeURIComponent` to each `/`-separated segment. Keys are case-sensitive. `{e}` is the epic id, `{k}` the
kanda number, `{s}` the sarga number (plain decimal, no padding), `{j}` the job id, `{v}` the library verse id.

"Types" below are in `frontend/src/types.ts`. Each JSON value is what the named GET endpoint returns with
default query parameters (so `not_a_verse` rows are hidden). Extra fields from the API are kept.

| Key | Content | Shape source |
|---|---|---|
| `epics` | `EpicSummary[]` | `GET /api/epics` (`backend/app/epics.py` `list_epics`), reduced to packed epics; `kanda_count` and `verse_count` describe the packed kandas |
| `epics/{e}/kandas` | `KandaSummary[]` | `epics.py` `kandas`, reduced to packed kandas |
| `epics/{e}/kandas/{k}/sargas` | `SargaSummary[]` | `epics.py` `sargas` |
| `epics/{e}/kandas/{k}/sargas/{s}` | `SargaDetail` | `epics.py` `sarga` (includes verse text and meanings, also of verses without audio) |
| `epics/{e}/kandas/{k}/sargas/{s}/chants` | chant map, below | **pack only**; no backend endpoint. Derived by the exporter from the `audio` lists of `GET /api/verses` |
| `jobs/{j}` | `Job` | `GET /api/jobs/{j}` (`backend/app/main.py`). The exporter may set `log` to `null` |
| `jobs/{j}/alignment` | `Alignment` | `GET /api/jobs/{j}/alignment` |
| `jobs/{j}/audio.mp3` | MP3 bytes (`raw`) | `GET /api/jobs/{j}/audio.mp3` |
| `verses/{v}` | `Verse` with `meanings` | `GET /api/verses/{v}`. As in the API, it has **no `audio` field**; use the chant map |
| `meters` | `Meter[]` | `GET /api/meters` |
| `voices` | `Voice[]` | `GET /api/voices` |

There are no keys for `/api/verses` (the whole library list), `/api/jobs` (list), settings or executors.

### Chant map

A JSON object. Property name: library verse id `{e}-{epic verse id}` (what `SargaView` looks up). Value: a
non-empty array of `AudioRef`, `{job_id, meter_id, voice_id, steps, duration}`, plus optionally
`"legacy": true` (older audio, possibly stale). The exporter writes exactly one element per verse; the UI plays
element 0. Verses without audio are omitted.

```json
{"ramayana-fixture-001-001": [{"job_id": 1, "meter_id": "m", "voice_id": "v", "steps": 1, "duration": 1.5}]}
```

Library requirements for the exporter (a property of exported data; `packfmt.py` does not check it): every
packed sarga has a `chants` key (`{}` if it has no audio), and every `job_id` in a chant map has `jobs/{j}`,
`jobs/{j}/audio.mp3` and the verse's `verses/{v}`. `jobs/{j}/alignment` may be absent (the UI then shows the
plain player).

## Reading through the plugin

`readSlice({name, offset, length, crc32?, gzip?, text?}) -> {data}`: `data` is a UTF-8 string if `gzip` or
`text` is true, otherwise standard padded base64. `crc32` is checked on the stored bytes **before** gunzip.
`list() -> {files: [{name, size}]}` gives the sizes.

| What | Call |
|---|---|
| manifest | `{name:"manifest.json", offset:0, length:<size from list()>, text:true}` |
| index | `{name, offset:0, length:<manifest bytes>, gzip:true}` (no crc32; gzip's own check applies) |
| entry with `gz` JSON | `{name:pack, offset:off, length:len, crc32, gzip:true}` then `JSON.parse` |
| entry with `raw` JSON | `{name:pack, offset:off, length:len, crc32, text:true}` then `JSON.parse` |
| `raw` binary (audio) | `{name:pack, offset:off, length:len, crc32}`, decode base64, `Blob` of type `audio/mpeg` |
| pack header (optional) | `{name:pack, offset:0, length:8}` equals `U0xQSwEAAAA=` |

`crc32` may be `0`; always pass it for entries, do not test it for truthiness. Binary `gz` entries are not
used by version 1 libraries.

## Validation and failure rules

Opening a library, in this order. Any failure here makes the whole library unusable (setup screen with the
reason):

1. Folder access is granted; `list()` contains `manifest.json`.
2. It parses as a JSON object with the right `format`.
3. `min_reader_version` is a positive integer and is <= 1. Check this **before** the remaining fields, so a
   newer library reports "app too old" rather than "corrupt".
4. All manifest rules above hold. Names are validated by the patterns, so no name can contain a path separator.
5. Every listed index is in `list()` with exactly the listed size, gunzips, parses, matches the manifest, and
   every entry satisfies the table above. No key is in two indexes. (Index SHA-256 is optional on open; the
   Python reader checks it.)

Packs are **not** fatal. On open, compare each listed pack with `list()` and record those that are missing or
have the wrong size. Reading an entry of such a pack fails with a message that names the file; everything in
other packs keeps working (so a missing audio pack leaves text readable).

On each read: a plugin rejection (`NOT_FOUND`, `SHORT_READ`, `CRC_MISMATCH`, `BAD_RANGE`, `IO`, `UNSUPPORTED`)
or a JSON error fails that request only, naming the pack and the key. Never use partial or unchecked data.
`NO_PERMISSION` returns to the setup screen. A key that is in no index is "not found" (like HTTP 404).

SHA-256 is checked only by the explicit "Verify data" action: `hashFile` on every listed index and pack,
compared with the manifest (size and hash). Per-entry hashes are checked by `packfmt.verify` on the desktop,
which also checks pack headers, every CRC-32 and that every `gz` entry decompresses.

## Writing and updating

`write_packs(items, out_dir, previous_dir=None, *, target_size, rebase, library_id, notices, lead_ms)`

- `items`: ordered `(book, key, data, codec)`; `data` is the **decoded** bytes (or a callable returning them);
  the writer compresses `gz`. The items are the whole new library. Fill order is item order (kanda, sarga,
  verse). All books share one pack sequence. Use `packfmt.json_bytes` for JSON so unchanged records stay
  byte-identical.
- Gzip is deterministic (mtime 0, no name, OS byte 255, level 9). A different zlib build may compress
  differently, which would only cause `gz` blobs to be written again.
- Reuse: a blob whose stored SHA-256 is in the previous indexes keeps its location, whatever its key. Others
  go into new packs; a short last pack from an earlier run is never extended. Packs with no live entry leave
  the manifest. Reused packs are hashed first; a damaged one stops the write (repair with `rebase`).
- `rebase=True` writes all blobs into fresh packs.
- `previous_dir` defaults to `out_dir` if it has a manifest. With a different `previous_dir`, reused packs are
  copied, so `out_dir` is always complete. `library_id` is inherited from the previous library.
- If nothing changed (entries, notices, `lead_ms`), the generation stays and no file is rewritten. Otherwise
  the generation goes up by 1 and all indexes get new names.
- No file is deleted. Every file is written to `<name>.tmp` and renamed; `manifest.json` is last. Files listed
  by the current manifest are never overwritten with different content (except the manifest itself).
- Stats: `generation`, `unchanged`, `keys`, `packs` (`name`, `bytes`, `new`), `indexes`, `total_pack_bytes`,
  `new_bytes` (size of packs created by this run), `superseded_bytes` (bytes in the previous manifest's packs,
  headers excluded, that no new entry uses; 0 for a first write or a rebase), `unlisted_files` (safe to delete
  once no copy uses an older manifest).

Copying to the phone: copy new packs and new indexes first, `manifest.json` last; delete old files only after.
