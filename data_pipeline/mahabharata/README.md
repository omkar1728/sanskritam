# Mahabharata unified source

One JSON file per verse, built by the same process as `../ramayan/` (read `../ramayan/README.md` for the shared method). `source.md` is the original research handoff; this file records what was actually built and the small details that affect correctness.

**Licence status: internal use only.** The Critical Edition text is (c) BORI (1999) with no open licence. Every verse file carries a `licence_note`. Do not ship the text in an app that others use until BORI's permission is confirmed (decided with the user: "internal use, proceed").

## Layout
- `raw/` downloaded originals (untrusted, never edit): `smith/MBh01..18.txt` (CE Devanagari; `MBh00.txt` is Smith's README), `supp/Supp01..18.txt` (star passages and Appendix I), `sarit/mahabharata-devanagari.xml` (Southern/Kumbhakonam, CC BY-SA 3.0), `gretil_hv/` (Harivamsha, Roman IAST), `translations/` (Ganguli, Itihasa, enjoylearningsanskrit caches).
- `parsed/` intermediate JSON per source (`smith_NN`, `supp_NN`, `sarit_NN`, `hv_main`, `hv_app1`, `trans_<name>_NN`, plus summaries and `*_unparsed.txt`/`*unplaced*` files; nothing is dropped silently).
- `data_pipeline/mahabharata/` (this dir) `fetch_mbh.sh`, `parse_smith_mbh.py`, `parse_sarit.py`, `parse_hv.py`, `fetch_parse_ganguli.py`, `split_itihasa.py`, `fetch_parse_els.py`, `build_mbh.py`.
- `unified/<parvan>/adhyaya_NNN/verse_NNN.json`, `_adhyaya.json`, `<parvan>/_report.json`, `unified/harivamsha/`, `unified/supplements/`.

Rebuild: `python3 -I data_pipeline/mahabharata/build_mbh.py sources/mahabharata <parvan_key|all>`. Parvan keys: adi sabha aranyaka virata udyoga bhishma drona karna shalya sauptika stri shanti anushasana ashvamedhika ashramavasika mausala mahaprasthanika svargarohana.

## Sources and layers (each stays a separate key)
| Layer | Source | Text | Notes |
|---|---|---|---|
| critical_smith | Smith, BORI Critical Edition | Devanagari, no danda marks | all 18 parvans |
| supplements | Smith Supp files | star passages, Appendix I, exactly as printed | separate layer, apparatus comments kept |
| southern_sarit | SARIT TEI XML, Kumbhakonam edition | Devanagari with dandas | CC BY-SA 3.0 |
| harivamsha | GRETIL (Vaidya CE, CC BY-NC-SA 4.0) | Roman IAST kept; Devanagari is our machine transliteration | own layer, no alignment |
| English chapter text | Ganguli (public domain), sacred-texts.com | per section, attached in `_adhyaya.json` | vulgate section numbers, no verse numbers |
| English verse text | Itihasa (rahular/itihasa, M. N. Dutt) | verse pairs placed by text matching | dataset licence unverified (HF card Apache-2.0, repo states none) |
| English verse text | enjoylearningsanskrit.com | per verse | Its adhyaya and verse numbers follow the Critical Edition (verified on Adi: 225 adhyayas, verse 1.1.5 equals Smith's), so its Devanagari is effectively a CE witness. All rights reserved; translator unstated; possibly machine-generated; used at the user's instruction for internal study |

| Hindi paragraph text | Gita Press, 6 volumes (archive.org `mahabharata-by-gita-press-in-hindi-and-sanskrit`, `_djvu.txt` only) | Sanskrit and Hindi interleaved, vulgate numbering, unreviewed OCR | licence unconfirmed: personal use only, do not ship (added at the user's instruction) |

The other Hindi meaning keys stay null (the enjoylearningsanskrit pages carry no Hindi in static HTML). Harivamsha meanings come from the optional `parsed/hv_meanings.json` (`{"verses": {verse_id: {meanings keys}}, "adhyayas": {"N": {meanings keys}}}`): `build_mbh.py ... harivamsha` merges verse entries into unit `meanings` and writes `<parvan>/adhyaya_NNN/_adhyaya.json` for adhyaya entries (main text only); without the file nothing changes.

## Gita Press Hindi (`parse_gitapress_hi.py`, then `gitapress_hi_attach.py`, called by the parvan build)
Key: `meanings.hindi_translation_gitapress` (the reader lists it under "Hindi translation"). Without `parsed/gitapress_hi_vol<N>.json` the build is as before.
- **Blocks:** one Hindi paragraph plus the Sanskrit before it. The paragraph's closing marker (`|| 68--70 ||`) gives the covered printed verses, and Sanskrit verses with those numbers must precede it (`range_ok`; a missing inner number is allowed when the last one agrees, flagged). A trailing sign ("73 3/6/$") means "and part of the next verse".
- **Placement is by Sanskrit only:** OCR lines against critical lines and, separately, Southern lines; one monotone chain per stream per parvan; stray matches without close neighbours dropped. Printed numbers never choose a row.
- **Trust gate:** `range_ok`; Hindi quality checks (no Latin/junk, mostly Hindi lines, no colophon/heading/footnote/Sanskrit leftovers, Hindi/Sanskrit length 0.8-5); at least half of the paragraph's Sanskrit lines in the chain; row gets it only if at least half its verse lines are matched at similarity >= 0.80 (union over passing paragraphs). A critical row matched only through its Southern lines also needs a chain match to one of its own critical lines.
- Passing the paragraph checks but no row: `_adhyaya.json` (`match: chapter_level_row_gate_not_met`). Everything else stays only in `parsed/` (`gitapress_hi_placement_NN.json` gives outcome and reasons for every paragraph in the parvan's region). Paragraphs outside all regions (front matter etc.) remain in the volume file.
- Each item records source, volume, source line, method, similarity, row line coverage, matched text, covered printed range, `covers_rows`, trust, review status and licence note. A paragraph is **not** a per-verse translation: it is repeated on every row it covers.
- Evidence is rebuilt every time: `_report.json` `hindi_gitapress.calibration` (chain similarity histogram; next-verse and other-volume controls) and `control_wrong_volume_end_to_end` (rows that would receive Hindi from the wrong volume). The gate shows only that the Hindi sits under matching Sanskrit; it does not check the translation or the OCR.

## Process
Same as the Ramayana: parse each source, map CE adhyayas to Southern adhyayas by text (monotone DP over text hits; `INFERRED` only when there is no evidence), align half-lines by similarity (below 0.60 never matched, below 0.85 flagged LOW), group rows into verse files anchored on CE verses, southern-only rows get their own files, attach translations (rules below), completeness audit per parvan (every CE line, Southern unit, supplement passage and translation unit appears in the output). `completeness_ok` in each `_report.json` must be true.

## Translation attachment (rules since 2026-11-28)
A chapter or verse number alone never attaches a verse translation. Each attached item records `source`, `method` (same value as `match`) and `similarity`. Comparison is on a normalised Devanagari key; stored text is never edited.

| Source | Critical rows | Southern-only rows | `method` |
|---|---|---|---|
| enjoylearningsanskrit (CE numbering) | own CE adhyaya and verse number (`smith_ids`) **and** whole-verse similarity >= 0.95 | only if its lines align to the row and the row's own Southern text is >= 0.95 | `ce_number_verified`, `southern_text_verified` (suffix `_speaker_lines_ignored` if the 0.95 needed "X uvaca" lines left out) |
| Itihasa (Dutt, own numbering) | line alignment on the Southern text (>= 0.60 per line) | same | `sanskrit_line_alignment` (`similarity` = the aligned line's) |
| Itihasa, unit with no aligned line | the SARIT number only proposes a row; accepted only if one half-line is >= 0.85 | same | `adhyaya_verse_number_text_verified` |
| Ganguli | chapter level only (unchanged) | | `chapter_level` |

Everything else stays in `_adhyaya.json` (`verse_unplaced_attached_to_chapter`, listed in `translations_unplaced_verse`). The completeness audit counts only ids actually present in the output.

enjoylearningsanskrit items also carry `origin: "machine"`, `review_status: "unreviewed"` and a `provenance` note: translator unknown, method not stated, samples contain invented content. The 0.95 check proves only that the English is filed under the right Sanskrit, **not** that the English is correct.

Why: the site follows CE numbering, but was labelled `vulgate` and attached through Southern chapter and verse numbers, so many critical rows carried another verse's English (all 35,401 number-fallback attachments on critical rows scored below 0.6). For Itihasa, about 97% of number-fallback attachments on critical rows and 99% on Southern-only rows shared no half-line at 0.85. Older `parsed/trans_els_*` files still say `"numbering": "vulgate"`; `build_mbh.py` treats `trans_els_*` as CE whatever the header says.

Tests (fixture data only): `uv run pytest data_pipeline/mahabharata/tests -q`.

## Details from the sources' READMEs
- Smith line ids: `PPAAAVVVc` (parvan 2, adhyaya 3, verse 3 digits, one character). Lowercase a/c/e = verse lines with two padas each; tristubh padas are separated by `;` (kept verbatim, `pada_split` added). A capital letter (A to Q seen) = prose. A space as last character = speaker/header line ("janamejaya uvaca"). Verse 000 is the invocation. These are all kept as rows; speaker lines attach to the verse that follows.
- The CE text has no danda marks or verse numbers. `punctuated_derived` adds them only for clean two-line anustubh verses, never for prose, speaker lines or tristubh lines; it is derived, not source text.
- Smith deliberately departs from the printed CE in about 70 places (typo corrections), writes छत्र/सत्र/पत्र with a single t, normalises some spellings and keeps किंचित् as one word. These are expected differences; do not "correct" them back.
- Supplements are reproduced exactly as printed, including suspected misprints.
- Use the in-file "Last updated" date to detect changes (HTTP dates are all the deployment time). `MBh01` shows "Thu Aug 22 2026" which is not a Thursday; recorded, not fixed.
- Parvans 15 and 16 are swapped in the SARIT XML (n=15 is Mausala, n=16 is Asramavasika); the files keep the XML's own numbering and carry `parvan_by_content_n`; the merge aligns by content and records the swap in the report.
- Harivamsha: ids `HV_a.v` give adhyaya.verse; HV_0.0 is the invocation; parvan division is inferred from adhyaya numbers (1 to 45, 46 to 113, 114 to 118); star-passage ids are synthetic (the file has no numbers); five source id typos were repaired from neighbouring verses (listed in `parsed/hv_unparsed.txt`).
- Ganguli: the site's table of contents omits 10 sections (parvan 7: 38, 54, 55, 150, 189; parvan 11: 13; parvan 12: 34, 35, 364; parvan 14: 10), so those are missing; duplicate section numbers in parvans 4, 7 and 14 are kept with a `numbering_note`.
- Itihasa: 83 pairs could not be placed (`parsed/trans_itihasa_unplaced.json`). Its adhyaya numbers are Dutt's own.

## Known limits
- Alignment is by text similarity, not by a reader. Check LOW rows and any INFERRED mapping in each `_report.json`.
- The Southern text is much longer than the CE in some parvans (Virata especially), so many unmatched lines are real divergence, not failure.
- Ganguli and Itihasa use vulgate numbering; enjoylearningsanskrit follows the CE. See the attachment rules above. Units not attached to a verse are kept in `_adhyaya.json` under `translations_unplaced_verse`. Their English is unverified and its rights vary (see table).
- The `text_match_N_of_M_lines` counts in the reports can differ by 1 between rebuilds (ties broken by set order); mappings and alignments did not change in the 2026-11-28 comparison.
- `review_status` is `unreviewed` everywhere.

## How to rebuild
Run from the repo root; data is in `sources/mahabharata/` (override with env `MBH_DIR`).
`bash data_pipeline/mahabharata/fetch_mbh.sh sources/mahabharata`, then `python3 -I data_pipeline/mahabharata/<parse_*.py>` (`parse_gitapress_hi.py` takes `sources/mahabharata`), then `python3 -I data_pipeline/mahabharata/build_mbh.py sources/mahabharata all`. Paths not run-tested.
