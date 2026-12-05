# Android (Capacitor) offline app

The same React UI as `frontend/`, read-only and offline. **The APK holds only app code.** All data (text, meanings,
timing, audio) is in pack files in a folder on the phone that you choose in the app's Settings.
Design: `PLAN_offline_packs.md`. File format: `PACK_FORMAT.md`. **Not yet tested on a phone.**

## Build the APK
1. `cd Android && npm install` (first time).
2. `export ANDROID_HOME=/home/omkar/Android/Sdk` (also `sdk.dir` in `local.properties` and `android/local.properties`), Java 17.
3. `npm run apk` -> `Android/app-debug.apk`. Do not run it while an audio model is running (6 GB RAM).

## Export the data folder
Needs the services (`docker compose up -d`) and the backend, after rendered audio has been imported
(`backend.app.pipeline_import`, see the root CLAUDE.md).

    uv run python Android/export_pack.py --base http://127.0.0.1:8000 --out Android/packdata --kandas 1

Options: `--bitrate 64` (re-encode; compare by ear first), `--rebase` (repack into equal sizes), `--override FILE`,
`--dry-run`. Running it again on the same `--out` adds only new or changed items in new packs; old packs are unchanged.
`Android/packdata*/` is gitignored: it contains texts that must not be redistributed. Keep it private.

## Put it on the phone
1. Install: `adb install -r Android/app-debug.apk` (or copy the APK over and open it).
2. Copy the contents of `Android/packdata/` into a folder such as `Documents/SlokaData` (USB). For an update, copy new
   pack and index files first and `manifest.json` last.
3. In the app: Settings -> choose that folder -> "Verify data".

## Phone checks still to do
Folder choice persists after force-stop, reboot and app update; works in airplane mode; audio plays and word taps seek
correctly (try the 4-minute record, Bala 8.1); highlights match the audio; scrolling, memory and Devanagari display;
a missing or truncated pack shows a clear error; an incremental data copy works.

## Tests (no phone needed)
`uv run python -m pytest Android/tests Android/tests_export -q`; `cd frontend && npm test`;
`cd Android/android && ./gradlew testDebugUnitTest`.

## Old bundled-data build
Kept until the new app passes on the phone: `npm run apk:bundled` (needs `staticdata/` from `export_data.py --base
http://127.0.0.1:8000 --out Android/staticdata`). The last built copy is `app-debug-bundled-2026-11-01.apk`.
