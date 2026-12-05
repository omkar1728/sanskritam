# Running this project on another machine

A clone holds the code only. Weights, source texts, the database, audio and Android data packs are not in git.

## 1. Tools
| Tool | Needed for | Version used here |
|---|---|---|
| uv (Python 3.11, see `.python-version`) | backend, pipeline | 0.11 |
| Node + npm | frontend, Android | 22 (Vite needs 20.19+ or 22.12+) |
| Docker + Compose v2 | Postgres, MinIO | 29 / 2.40 |
| ffmpeg | MP3 encoding | |
| git | clone, `f5-tts` dependency | |
| JDK 17 + Android SDK (platform 34) | building the APK only | |

RAM: about 3.4 GB free for one local render, 1.2 GB for alignment. `pyproject.toml` installs **CPU** PyTorch.
Developed on Linux; other systems are untested.

## 2. Install and run
```bash
git clone https://github.com/omkar1728/sanskritam.git && cd sanskritam
cp .env.example .env                       # defaults match docker-compose.yml
export LOCAL_UID=$(id -u) LOCAL_GID=$(id -g)
mkdir -p blobdata                          # so that it is owned by you, not root
docker compose up -d                       # Postgres :5433 (also creates sloka_test), MinIO :9000/:9001
uv sync
uv run uvicorn backend.app.main:app        # API on :8000
cd frontend && npm ci && npm run dev       # UI on :5173
```
This gives a working but **empty** app. Sections 3 and 4 add rendering and data.

## 3. Model weights (only for rendering)
`EdgeSanskrit-TTS/` (about 4.4 GB, gitignored). Either copy the folder from the old machine, or download it:
```bash
uv run python -m pipeline bootstrap --source hf    # Hugging Face prathoshap/vagdhenu + GitHub sources
```
(`--source s3` uses the private bucket copy and needs AWS credentials.) The download was not retested while writing this.

## 4. Data
### Option A: copy from the old machine (recommended, keeps everything)
| What | Size here | Holds |
|---|---|---|
| Postgres dump | | verses, epic text and meanings, jobs, settings |
| `blobdata/` | 0.7 GB | job audio and alignment (MinIO's own layout) |
| `sources/` | 2.9 GB | raw, parsed and unified source texts |
| `pipeline/input/`, `pipeline/output/` | 0.7 GB | render input and merged render results |
| `Android/packdata/` | 0.55 GB | data folder for the phone |
| `backups/` (optional) | 0.9 GB | DB dumps, SQLite mirror, browsable renders |

On the old machine (stop the backend first, so the dump and the audio agree):
```bash
docker exec sloka_db pg_dump -U sloka -Fc sloka > sloka.dump
docker compose stop minio                  # before copying blobdata/
```
On the new machine, after section 2, with the backend stopped and the folders copied into the repo root:
```bash
docker exec -i sloka_db pg_restore -U sloka -d sloka --clean --if-exists < sloka.dump
docker compose restart minio
```
These dump and restore commands have not been rehearsed on a second machine.

### Option B: rebuild
- Source texts: `data_pipeline/ramayana/README.md` and `data_pipeline/mahabharata/README.md`. These download from third-party sites, which may have changed.
- Load into Postgres: `uv run python -m backend.app.epics_import --epic ramayana --src sources/ramayan/unified`
- Rendered audio: merge from S3 and import (commands in `CLAUDE.md`).
- Verses and meanings you added by hand exist only in the database and its backups.

## 5. Android app
```bash
cd Android && npm ci
export ANDROID_HOME=/path/to/Android/Sdk   # or sdk.dir=... in Android/android/local.properties
npm run apk                                # -> Android/app-debug.apk
```
A new machine signs debug builds with a different key, so `adb install -r` over an existing install fails: uninstall the
app first (this deletes its bookmarks), or copy `~/.android/debug.keystore` from the old machine.
The APK holds no data; see `Android/README.md` for exporting and copying the data folder.

## 6. Batch rendering (Kaggle / EC2)
Runbook: `pipeline/SPEC.md` section 14. Needs your own credentials, none of which are in git:
- AWS credentials with access to the results bucket (names and prefixes are in `CLAUDE.md`).
- Kaggle access token (`~/.kaggle/access_token`); the notebook's secrets are attached in the Kaggle editor.

## 7. Check the setup
```bash
uv run python -m pytest backend/tests pipeline/tests Android/tests Android/tests_export -q   # needs docker compose up
cd frontend && npm test && npm run lint && npm run build
```

## Keep private
The Mahābhārata Critical Edition text is © BORI (internal use only). Sharma and Gita Press OCR texts have unconfirmed
copyright. Do not publish data folders, dumps or packs. Never commit `.env` or keys.
