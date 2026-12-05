# Plan: standalone APK reading a data folder (2026-11-28)

Requirement (user): standalone APK; all data is packaged into pack files in the phone's local storage; an app setting
points to that folder; the app builds its screens from those files. Files ideally equal in size.
Interpretation: roughly equal pack files; the APK holds only app code; ALL data (text, meanings, alignment, audio,
index) is in the chosen folder; fully offline. No phone is connected yet: build now, phone checks later.

## Verified in the repo
- Capacitor 6.2.3, compile/target SDK 34, minSdk 22, AGP 8.2.1, Java only, no plugins, only INTERNET permission. No emulator.
- Capacitor's `WebViewLocalServer` answers Range with 206 but its Java never skips the stream; content URLs open whole files.
- `SargaView` hides verse text whenever audio is listed (`hidden={!!audio?.length}`): a failed chant shows no text.
- Every mounted `Player` has its own animation loop and window key listener; InlineChant never unmounts.
- `SargaView` calls `api.verses()` (whole library); will not scale. `index.html` loads Google Fonts (not offline).
- `list_verses` orders audio by job id desc; the UI plays `audio[0]`.

## Folder access and audio
SAF tree URI with persisted read grant, thin custom Java plugin `SlokaData`, registered in `MainActivity` before
`super.onCreate`. Reads with `openFileDescriptor("r")` + `FileChannel.read(buf, pos)` looped, off the UI thread; list
children once via `DocumentsContract` and cache name->URI. JS parses manifest and index.
Plugin API (contract):
- `pickFolder() -> {state, name?}` ; `getFolder() -> {state: 'none'|'ok'|'lost'|'unsupported', name?}`
- `list() -> {files: [{name, size}]}`
- `readSlice({name, offset, length, crc32?, gzip?, text?}) -> {data}`: base64, or UTF-8 string when `gzip` or `text`
  is true. `crc32` (unsigned int) is checked on the stored bytes, before gunzip.
- `hashFile({name}) -> {sha256, size}`
- reject codes: NOT_FOUND, SHORT_READ, CRC_MISMATCH, NO_PERMISSION, UNSUPPORTED, BAD_RANGE, IO
Audio: read one verse's MP3 -> Blob URL; small LRU; revoke on eviction/unmount. Fallback if the phone fails this:
a `BridgeWebViewClient` serving `/_pack/...` with Range.

## Pack format
Custom concatenated blobs + JSON index (not ZIP, not SQLite). Reuse pipeline ideas (offset index, sha256, manifest
written last); do NOT reuse pipeline segments/compact as the phone format.
- `manifest.json`: format, format_version, min_reader_version, library id, generation, packs [{name, bytes, sha256}],
  indexes [{name, bytes, sha256, book}], notices, lead_ms.
- `index-<gen>-<book>.json.gz`: logical key (mirrors API paths; audio/alignment keyed by job id) ->
  [pack, off, len, codec, crc32, sha256].
- `pack-NNNN-<hash8>.slpk`: magic+version header then blobs; immutable; JSON gzipped, MP3 as is.
- Target 100 MiB (configurable); fill in kanda/sarga/verse order; a blob never spans packs, a sarga may.
- Updates: blobs with unchanged sha256 keep their location; new/changed go to new packs; old packs never rewritten;
  report superseded bytes; `--rebase` repacks into equal sizes. Copy packs and indexes first, manifest last.
- Failures: bad/no manifest, newer min_reader_version, lost permission -> setup screen. Check pack sizes on open,
  CRC32 on read, sha256 only in "Verify data". Missing audio pack leaves text readable and names the file.

## Exporter
`Android/export_pack.py` + pure `Android/packfmt.py`. Input: the app's GET API (after merge + pipeline_import).
One audio per verse: (1) manual override file, (2) newest `pipeline` job by finished_at whose text_sha256 matches the
current input JSONL, (3) highest done job id (reported as legacy / possibly stale); legacy audio whose text differs:
export text only. All sargas and held verses' text included (`not_a_verse` hidden). `--kandas` default 1. Fail on
missing blobs unless allowed. Default audio pass-through 192k; optional `--bitrate 64` (check decoded duration/start
within about 20 ms; no re-padding or loudnorm).

## Frontend
`src/data/source.ts`: `DataSource { getJson(path); audio(jobId) -> {url, release} }`, `web.ts` (current behaviour),
`pack.ts` (injectable readSlice). `useAudioSrc` replaces `audioUrl`; add `api.chants(epic, kanda, sarga)`.
Standalone: Settings = folder choose/change, generation, notices, reload, verify; first run -> Settings; home Epics;
hide Library/Generate/Terminal/meaning editing/import hints; verse text stays visible until audio is ready; one
mounted player (tap to play); no external fonts. Error states for every failure above.

## Phases (disjoint file ownership)
- P0 native: `Android/android/app/src/main/java/**` (+ host unit tests, MainActivity): `SlokaDataPlugin`, pure
  `SliceReader`. Accept: host tests (first, last, boundary, short read, bad range); debug APK builds.
- P1 contract: `Android/PACK_FORMAT.md`, `Android/packfmt.py`, `Android/tests/**`, golden FIXTURE (no invented
  verses). Accept: round trip, size bound, append leaves old packs byte-identical, rebase, corruption detected.
- P2a exporter: `Android/export_pack.py`, `Android/tests_export/**`. P2b data layer: `frontend/src/data/**`,
  `frontend/src/api.ts`, `frontend/package.json` + lockfile.
- P3 UI: `frontend/src/App.tsx`, `pages/**`, `player/**`, `index.html`, `vite.config.ts`.
- P4 integration: `Android/package.json`, `README.md`, native finalise; APK must contain no `data/` and no MP3s;
  real export; host check of every index entry against the API; retire `export_data.py` only after phone parity.
Gradle only with no model process running (6 GB RAM).

## Adopted defaults (2026-11-28; the user can change them)
100 MiB packs (>=94% full, short last pack); short extra packs after updates are fine; 192k first export (compare 64k
by ear before the full Ramayana); old non-pipeline audio only where no new render, labelled legacy; epic reader only
(no Library); target folder `Documents/SlokaData`, copied over USB; include unreviewed OCR/Hindi with warnings
(personal use only); remove bundled-data mode only after the new build passes on the phone. minSdk stays 22.

## Risks and phone checks (USER-CHECK, none verified yet)
The spike gate cannot run without a phone, so everything is built on unproven assumptions: grant survives
restart/reboot/update; local provider gives seekable descriptors; Blob MP3 seeking works in the WebView; airplane mode.
Also: pick folder; read near end of a pack under about 300 ms per 250 KB; the 4-minute item plays; highlights match
audio after seeks; scrolling/memory/Devanagari; removed or truncated pack; incremental copy. Data folder and backups
contain restricted texts: keep out of git and the APK.
