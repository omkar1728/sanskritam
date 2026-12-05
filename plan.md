# Sanskrit Śloka Studio: plan

An interactive app to **generate** slow, clear Sanskrit chant audio and to **learn** from it with word- and syllable-level highlighting.
Status: see `CLAUDE.md` (Current status, Open items, Development log); it is kept current every session. Earlier status text, kept for history, follows.

Status (history, 2026-11-28 snapshot): MVP. Built: backend (FastAPI, Postgres, S3 blob storage via MinIO/AWS/Dokploy, SQLite mirror backup), alignment (MMS_FA), React frontend (Library, Generate, Learn with word/syllable highlight and word meanings + summary, Settings), Colab executors (Drive hand-off and manual bundle; tested with fakes only, not on real Colab). Epics browser (Epics > Ramayana > Kāṇḍa > Sarga > verses, all source variants and meanings, reader text toggle) reads from Postgres tables epic_sargas/epic_verses, loaded by the rerunnable `uv run python -m backend.app.epics_import` from sources/ramayan/unified (26100 verses, 651 sargas; not in the SQLite mirror, re-import to restore). It also serves the Mahābhārata (`--epic mahabharata --src sources/mahabharata/unified`: 18 parvans as kāṇḍa, adhyāya as sarga, southern-only adhyāyas stored at 1000+N, sarga 0 = unplaced supplements; 102670 verses, 2367 sarga rows) and the Harivaṃśa (`--epic harivamsha`: 7408 verses, 125 sarga rows). Mahābhārata CE text is © BORI: internal use only, do not ship without permission. Source pipelines and READMEs: sources/ramayan, sources/mahabharata. Epic audio (Generate > Epic verses): pick scope (verse/sarga/kāṇḍa/whole Ramayana), app materialises critical-text verses into `verses`, auto-suggests meter per verse, creates `awaiting_result` jobs (executor colab_batch) and exports batch.zip; `notebooks/colab_batch.ipynb` (one cell, Drive folder for models/code) renders it and downloads results.zip, which is uploaded back (colab_staged executor then does MP3 + alignment). Results land in the user's Drive under batch_results/ramayana/<kanda>/sarga_NNN/<verse_id>/ (layout is carried in batch.json; batch.zip also carries the worker code, so a stale Drive code copy cannot break a run); `WORKERS` runs N render processes (2 max on a free T4 session: 2 vCPU, 12 GB; speed-up unmeasured); into the app via 'Import from Drive folder' (needs Settings colab_drive_dir mounted locally) or by uploading results.zip. One batch is capped at 2000 jobs. First real Colab run: ~15 s/verse, 3.6 GB RAM and 2.2 GB GPU per worker (COLAB.md). Parallel workers, Drive results and import tested with fakes only. Not built: SSH executor, Claude-drafted meanings pipeline, seeding from the user's verses file. Android/ holds a standalone Capacitor app reusing frontend/ (build flag VITE_STANDALONE; data snapshot from Android/export_data.py: Ramayana Bāla kāṇḍa only, no Mahābhārata; Generate/Settings read-only offline); debug APK builds and is installed on a test phone (110 Bāla sarga-1 chants bundled; epic reader shows a Listen link per chanted verse). Generate has a drop-in 'Align results zip' box (PUT /api/alignment/upload, batch auto-detected). Known: 52 of the 110 sarga-1 chants had alignment rejected (16 vs 17 syllables expected), so they play without word highlights. EC2 Terminal page (/terminal): backend WebSocket /api/ssh/terminal (asyncssh, key file path read on the backend machine, trust-on-first-use host keys in storage/ssh_known_hosts, localhost origin only) relays a PTY to xterm.js; tested against a local fake sshd only, not a real EC2 instance. Quality of audio/alignment is unverified by ear. Standalone batch pipeline in pipeline/ (see pipeline/SPEC.md): written 2026-11-10; first real runs on Kaggle 2x T4 on 2026-11-13 (`--env kaggle`, run from the notebook editor, results to S3): 200 Bala verses at steps 11 rendered, aligned, merged and verified (`verify` exit 0), about 4.19 s/verse steady with `--workers 2 --align-device cuda`, so the full Ramayana is about 30 h; fake-engine tests pass (104). Audio quality and highlight sync are unchecked by ear; EC2, Colab, `bench` and `compact` untested; full 26,100-verse input not yet uploaded. Runbook and gotchas: pipeline/SPEC.md section 14. Render input (2026-11-28): Hindi OCR text gated out, long meters tagged with matching reference clips, merged records over 4 lines rendered last (SPEC D34-D36); meter audio unchecked by ear. Ramayana gap work 2026-11-28: build_unified.py sarga mapping now handles one-to-many and free-sarga cases and sources/ramayan/unified was rebuilt (critical verses with no meaning: Ayodhya 202 to 56, Sundara 80 to 58, Yuddha 461 to 366, Aranya 26 to 13; Bala/Kishkindha/Uttara unchanged); verse ids in Aranya, Ayodhya, Sundara and Yuddha changed (97 ids now point at a different verse, 120 removed), the DB held only Bala jobs (155, unchanged ids), so epic_verses was re-imported 2026-11-28 (ramayana 26899 rows). Sharma (Chaturvedi Dwarka Prasad Sharma, archive.org OCR, licence unconfirmed) added as text.vulgate_sharma + meanings.hindi_translation_sharma (scripts/parse_sharma.py, build_unified.py) with a trust gate (ok/quarantined; Hindi-contaminated or poorly matched ones quarantined, flags sharma_quarantined/needs_text_review). Audio text order in epic_jobs.py: critical_smith, vulgate_net, vulgate_sharma (trust ok only), vulgate_gitapress OCR (unverified); second Gita Press scan (0076-0077, text.vulgate_gitapress2, same trust gate, parse_gitapress2.py) is a last tier and refilled only 12 of the 387 no-text verses; the other 370 are Sharma-parse artifacts (vulgate_only rows with only quarantined OCR) now flagged not_a_verse (skipped for audio, hidden in the reader unless include_not_a_verse=true, nothing deleted); valmikiramayan.in text is an audio tier after net (5 Bala verses). Re-imported 2026-11-28 (26899 rows, 370 not_a_verse; Bala jobs untouched). Before this work 2629 verses had only OCR text. All OCR-derived text is unreviewed and must be checked by ear/eye (USER-CHECK). Uttara English: Dutt 1894 parsed (scripts/parse_uttara_english.py) but only 31 of 123 sections mapped to sargas, 3 checked, so nothing attached; Gemini-drafted Uttara English (AshuVj dataset) deliberately not used.
Repo: `backend/` is the implementation; `POC/` holds the earlier experiment scripts and outputs (not needed by the app). Run: `uv run uvicorn backend.app.main:app`; tests: `uv run pytest backend/tests`.

---

## 1. Decisions (from your answers)

| Topic | Decision |
|---|---|
| Frontend | React |
| Backend | Python, FastAPI |
| Theme | Dark |
| Generation inputs | Śloka text, meter, voice |
| Output | MP3 |
| Learning view | Text highlighted in sync with audio; click a **word or syllable** to hear just that slice; playback speed adjustable |
| Syllable granularity | Word + syllable (not per-letter) |
| Voices | Stored on the server; user picks from a dropdown. No upload by users |
| Slow playback | **Browser speed control** to start (see §9, risk R3) |
| Sources | Every śloka has a source (work, reference, link, edition) |
| Pre-loaded verses | You supply the text and citations as a JSON file; the app never invents text or citations |
| Meter field | Dropdown of the bank's meters, plus an auto-suggestion based on syllable count |
| Users | Single user, local, no login |
| Execution environments | Switchable: **local**, **VM over SSH**, **Google Colab / Kaggle** |
| Where environment is set | Both: a global default in Settings, and an override on each generation job |

## 2. What already exists (reused, not rebuilt)

Verified in this session:
- `render_cpu.py` (generated by `port_renderer.py`): CPU port of Vāgdhenu's production renderer. Voice-steered DiT + BigVGAN. Saves per-pāda mels (`<out>.mel{i}.npy`).
- `revocode.py`: mel-stretch re-vocoding (not used by the app for now, see R3).
- Reference bank: 18 clips + `bank.json` (wav, ref_text, sec_per_syll, mode) in `EdgeSanskrit-TTS/vagdhenu/src/reference_bank/`.
- Weights in `EdgeSanskrit-TTS/vagdhenu/models/`: `voice_steer_ema_2026-06-17.pt`, `voice_armA_ema_2026-06-11.pt`, `voc_bigvgan_EMA_2026-06-11.pth`.
- Vāgdhenu text tools: `prep_text.py` (Devanagari → Kannada routing), `tts_syllabify.py` (SLP1 syllables), `tts_meter.py` (`detect_meter`).
- uv environment: Python 3.11, CPU torch 2.8, pins for pyarrow<20 etc.

Measured on this laptop (i5-1035G1, 7 GB RAM): about 3.4 GB peak, 3.5 to 7 min per 2-line verse at 16 steps. Measured by the user on Colab (T4, batch notebook, first real run): about 15 s per verse, 3.6 GB system RAM, 2.2 GB GPU RAM (see COLAB.md); alignment time on the app machine is not yet measured. Everything below about speed on other hardware is an estimate.

## 3. Architecture

```
React (Vite)  ──HTTP/JSON + audio──►  FastAPI
 /generate  /library  /learn/:id  /settings          │
                                                      ├─ SQLite (verses, voices, meters, jobs, settings)
                                                      ├─ storage/ (mp3, wav, alignment.json per job)
                                                      └─ Job queue (1 worker, in-process thread)
                                                              │
                                              Executor interface: run(job) -> artifacts
                                   ┌──────────────┬──────────────────┬───────────────────┐
                              LocalExecutor   SSHExecutor      NotebookExecutor (Colab/Kaggle)
                              (subprocess)    (rsync + ssh)    (HTTP worker behind a tunnel)
                                   └──────────────┴──────────────────┴───────────────────┘
                                         all run the same engine package (§5)
```

One job at a time: the model needs about 3.4 GB and the laptop cannot hold two.

### Repository layout (proposed)

```
sankrit_sholk/
  plan.md
  backend/
    app/            main.py, api/, db.py, models.py, settings.py, queue.py
    executors/      base.py, local.py, ssh.py, notebook.py
    engine/         synth.py (library form of render_cpu), align.py, mp3.py, meter.py
    seed/           verses.json  (you provide)
    storage/        generated files (gitignored)
  frontend/         Vite + React (+ TypeScript, proposed)
  worker/           small FastAPI/CLI used by SSH and notebook executors
  notebooks/        colab_worker.ipynb, kaggle_worker.ipynb
  EdgeSanskrit-TTS/ (existing downloads), render_cpu.py, port_renderer.py, revocode.py
```

## 4. Data model (SQLite)

- **verses**: id, title, text (Devanagari, lines), source_work, source_reference, source_url, source_edition, notes, origin (`seed`|`user`), created_at. Source fields are required; the UI and seed loader reject a verse without them.
- **meters**: id, display name, wav path, ref_text, syllable_count, sec_per_syll. Filled from `bank.json` at startup.
- **voices**: id, name, checkpoint path, vocoder path, speaker notice, enabled. Seeded with the two bundled checkpoints. Both are the same speaker, so the dropdown is really "checkpoint" today.
- **jobs**: id, verse_id, meter_id, voice_id, executor, device, steps, seed, status (`queued|running|aligning|done|failed|cancelled`), progress (0..1), log, error, timestamps.
- **assets**: job_id, mp3 path, wav path, alignment.json path, duration.
- **settings**: key/value (default executor, device, steps, SSH config, worker URL).

## 5. Generation

**Form**: verse (pick existing or enter new text + required source fields), meter (dropdown + auto-suggest), voice (dropdown), executor (default from Settings, overridable), steps (default 16, overridable), seed.

**Meter suggestion**: count syllables per line with `n_aksharas` and `PT.model_text`, compare to each bank clip's `ref_text` count (the nearest-meter logic in `render_production.py`), and show the reason ("2 × 16 syllables; closest clip: anuṣṭubh, 16"). Optional: run Vāgdhenu's `detect_meter` and show its guess, labelled as a guess.

**Engine** (`engine/synth.py`): refactor `render_cpu.py` into a function `render(verse, meter, voice, steps, seed, progress_cb, device)`:
1. Load DiT + BigVGAN once per worker process (about 15 s, so keep warm between jobs; unload on idle to free RAM).
2. For each pāda: Devanagari → Kannada routing → infer → mel saved → BigVGAN → gate.
3. Stitch with gaps; write WAV; encode MP3 (192k mono, loudnorm) with ffmpeg; write mels for later.
4. Report progress per pāda (parsed from the same `pada{i}` events).

**Progress**: per-pāda only. Finer progress is possible via the diffusion step callback but is not planned.

## 6. Executors

All three share one contract: take a job spec (text, reference clip, voice id, steps, seed) and return the WAV, mels and a log.

| Executor | How | Notes |
|---|---|---|
| **Local** | Subprocess running the engine. `device` = `cpu` or `cuda` (setting). Optional half precision on GPU. | Works today on CPU. CUDA path untested here. |
| **VM over SSH** | rsync job spec (+ reference wav) to the VM, run the engine over ssh in a pre-built env, rsync results back. Config: host, user, key path, remote project dir. | VM needs the repo, weights (~3 GB) and a CUDA torch build installed once. Host key checking stays on. No password auth. |
| **Colab / Kaggle** | A notebook starts the worker service and exposes it through a tunnel; the app POSTs jobs to that URL with a shared token. | **Needs a spike (R2).** Colab's free-tier terms and tunnel rules need checking before I commit to it; I have not verified them. Verse text and the reference clip leave your machine. |

Each executor exposes a `health()` check, shown in Settings with a "Test connection" button. A failed job records which executor ran it.

## 7. Learning view

### Data: `alignment.json` per job
```json
{ "audio_duration": 10.3,
  "lines": [ { "words": [
      { "text": "कर्मण्येव", "start": 0.42, "end": 1.31,
        "syllables": [ {"text": "कर्", "start": 0.42, "end": 0.71}, ... ] } ] } ] }
```

### Alignment pipeline (the hardest part, see R1)
1. Resample generated WAV to 16 kHz.
2. Run an aligner to get word timings.
3. Split each word into syllables with `tts_syllabify` (SLP1) and divide the word's time span among them.
4. Validate: syllable count equals expected (32 for Gītā 2.47), times are monotonic, all within the audio length. A verse that fails validation is marked "alignment unavailable" and the player falls back to line-level timing.

**Chosen: B, torchaudio MMS_FA** (`backend/engine/align.py`): SLP1 → latin letters → CTC forced alignment → per-character times → syllables. Word-level accuracy is unverified by ear. Candidates considered:
- **A.** AI4Bharat IndicConformer (Sanskrit) CTC + `torchaudio.functional.forced_align`. This is what Vāgdhenu's own `training/align_indic_conformer.py` does. Concern: it needs NeMo and a large model, which may not fit this laptop's RAM or the Python/torch pins. Not tested.
- **B.** Another CTC forced aligner. Sanskrit support not verified.
- **C.** No ASR model: use the known syllable count per pāda plus energy/onset detection to place boundaries. Lower accuracy, tiny footprint.

### Player (React)
- Devanagari text rendered per line, per word, per syllable (`<span data-start data-end>`).
- Highlight follows `audio.currentTime` via `requestAnimationFrame`. Current word highlighted; current syllable emphasised within it.
- **Click a word or syllable** → plays only `[start - pad, end + pad]` and stops. A "loop this" toggle repeats it. Slicing is done client-side from the one MP3 (decoded to an `AudioBuffer`), so no per-word files are stored.
- **Speed**: 0.5× to 1.5× slider with presets, using `playbackRate` with `preservesPitch`. Applies to the full play and to word/syllable clicks.
- Controls: play/pause, seek, line repeat, keyboard shortcuts (space, ←/→ word, R repeat).
- **Source card** under the verse: work, reference, edition, link. Always visible.
- Dark theme with a Devanagari-capable web font (Noto Sans Devanagari or similar), sized for reading.

### Library
List of verses with source, available audio versions (voice/meter/steps), and a "Generate audio" button for verses without one.

## 8. Settings page
Default executor, device, steps; SSH config; Colab/Kaggle worker URL and token (stored server-side, never sent to the browser after saving); per-executor test button; disk usage and cleanup of old WAV/mels.

## 9. Risks and open items

- **R1: Word/syllable timing.** The model gives audio only, no timings. Everything in the learning view depends on aligner quality, and I cannot hear the result. Mitigation: validation in §7, spike in Phase 0, and you checking by clicking words.
- **R2 update:** the Colab batch notebook ran for real (Drive hand-off, no tunnel); a stale code copy on Drive caused one failed run. Still open: terms of use for long unattended batches, and VM wipes losing results (not saved to Drive as it goes).
- **R2: Colab/Kaggle executor.** Needs an inbound tunnel from a notebook and compliance with each service's terms. Unverified. May be dropped or replaced by Kaggle only. Will be decided after a spike.
- **R3: Slow playback quality.** You found ffmpeg stretching robotic; browser `playbackRate` uses a similar technique and I have not heard whether it is acceptable. Mel-stretch (`revocode.py`) is the fallback: pre-render 0.85× and 0.7× versions per job and let the player switch. Both left open until you listen.
- **R4: Voice and licence.** The bundled voice belongs to Prof. Prathosh (IISc); the Vāgdhenu README asks users not to impersonate the speaker. The app shows a credit and a "synthetic, not the speaker" notice on the player. Code licences seen: Vāgdhenu Apache-2.0, EdgeSanskrit MIT, IndicF5 MIT, BigVGAN MIT; I have not checked the weights' terms for redistribution beyond what the READMEs state.
- **R5: Pronunciation quality is unverified.** You judged the first attempt robotic and off-meter. This app does not fix that by itself; it depends on which render settings you end up preferring.
- **R6: Memory.** One job at a time. The engine must be unloaded after idle time or the laptop will run out of RAM alongside the browser.
- **R7: Speed.** 3.5 to 7 min per verse locally. The queue and progress UI are required, not optional.

- **R8: Alignment syllable-count mismatch (open).** On Bāla sarga 1, 52 of 110 batch chants were first rejected because the aligner's syllabifier and the text-based counter (`textprep.n_aksharas`) disagree by one (e.g. "16 syllables, expected 17", likely conjuncts such as ज्ञ). Now a count mismatch alone keeps the alignment and flags it (`syllable_count_note` in alignment.json); timing errors still reject. Word timing is trusted, syllable highlights on flagged chants are unverified by ear. `uv run python -m backend.app.realign [ids]` re-aligns finished jobs that have none (~16 s per chant, model reloaded per job: slow, see todo.md).
- **R9: Job worker can hang (open).** On 2026-11-01 four jobs sat at "aligning 0.99" with nobody working them and the worker stopped picking up queued jobs until the backend was restarted. Root cause not found.

Proposals I made without asking (change freely): Vite + TypeScript for the frontend; SQLite via SQLAlchemy; one in-process job worker thread; client-side slicing of audio; alignment run on the machine hosting the backend.

## 10. Phases

0. **Spikes** (before committing to the design)
   - Aligner A/B/C on the existing Gītā 2.47 render: how accurate are word times? (You verify by clicking.)
   - Whether NeMo/IndicConformer installs under the current Python 3.11 / torch 2.8 pins and fits in RAM.
   - Colab/Kaggle tunnel feasibility and terms.
1. **Backend core**: DB, seed loader (rejects verses without sources), engine package, local executor, job queue, MP3 output, progress events.
2. **Frontend: generate + library**: form with meter auto-suggest, job progress with live log, library list. Dark theme.
3. **Alignment + learning view**: chosen aligner, `alignment.json`, player with highlighting, word/syllable click, speed control, source card.
4. **Executors**: Settings page, SSH executor, then notebook executor if the spike passes.
5. **Seeding + polish**: load your verses JSON, pre-generate audio, empty/error states, cleanup, README.

## 11. Verification (I cannot hear audio)

Automated:
- Seed loader rejects missing source fields; duplicate verse ids.
- Syllable count for a verse equals the expected count (32 for Gītā 2.47); alignment times monotonic and within duration.
- API tests for job lifecycle (queued → running → done / failed / cancelled), including executor failure and cancel.
- Playwright check: open `/learn/:id`, click a word, assert playback range and highlight state.

By you (listening):
- Do word and syllable highlights land on the audible words?
- Does each word/syllable clip sound complete, not clipped or from a neighbour?
- Is the slow playback acceptable?
- Is the generated chant acceptable (open from §9 R5)?

## 12. Inputs I need from you
- The verses JSON (text and source for each verse), in the format below.
- Which verses should be pre-generated first (each costs several minutes locally).
- Details for the SSH VM and/or a Colab/Kaggle account when we reach Phase 4.

### Seed file format (`backend/seed/verses.json`)
```json
[
  {
    "id": "bg-2-47",
    "title": "Bhagavad Gītā 2.47",
    "text": ["कर्मण्येवाधिकारस्ते मा फलेषु कदाचन।", "मा कर्मफलहेतुर्भूर्मा ते सङ्गोऽस्त्वकर्मणि॥"],
    "source": { "work": "…", "reference": "2.47", "edition": "…", "url": "…" },
    "meter_hint": "anuṣṭubh"
  }
]
```
`source.work`, `source.reference` and `text` are required; `edition`, `url` and `meter_hint` are optional.
