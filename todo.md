# TODO

- [ ] Render the full Ramayana via `pipeline/` (SPEC section 14).
- [ ] Alignment speed: ~16 s per chant (~14 min for 52). `backend/engine/align.py` loads MMS_FA and `queue._align` calls `A.unload()` after every job, so the model reloads each time. Ideas: keep it loaded for the whole batch, re-align in one process, reuse the resample, GPU/ONNX; measure load vs forced_align first. ~2300 chants x 16 s is ~10 h per kanda.

## USER-CHECK (nobody has listened or verified yet)
- [ ] Audio quality; do highlights land on the audible words?
- [ ] OCR-tier verses (~3,000) are unverified.
- [ ] 370 `not_a_verse` rows: confirm they are not verses.
- [ ] Licences of Sharma and Gita Press text/translations are unconfirmed.
- [ ] Uttara English meanings are empty.
- [ ] Unplaced sargas: Ayodhya 102-104, Kishkindha 28/41/42, Sundara 29/54, Yuddha 27/95/110/111.

## Notes
- `archive/` holds the legacy Colab flow (see `archive/colab/COLAB.md`, old todo in `archive/todo_2026-11-01.md`).
