# Harivamsha meanings (Gita Press Hindi, M. N. Dutt English)

**Personal use only. Everything is unreviewed.** Our Harivamsha rows are the critical text (GRETIL, Devanagari machine-transliterated). Both translations follow the longer vulgate.

## Files
- `hv_fetch.sh <dir>` downloads into `raw/translations/{gitapress_hv_hi,dutt_hv}/` (untrusted data, resumable; the Gutenberg mirror can be very slow).
- `hv_gitapress.py` OCR parsing and Sanskrit alignment; `hv_dutt.py` Dutt parsing and chapter mapping; `hv_meanings.py` entry point.
- Run: `python3 -I data_pipeline/mahabharata/hv_meanings.py sources/mahabharata [--samples DIR]`. Tests (fixtures): `uv run pytest data_pipeline/mahabharata/tests -q`.

## Output (`parsed/`)
- `hv_meanings.json`: `{"verses": {verse_id: {"hindi_translation": [item]}}, "adhyayas": {"N": {"english_translation": [item]}}}`. These are the keys the reader already shows (item `text`, `source`, `verse_ref`).
- Every item has `source`, `method`/`match`, `similarity`, evidence, `trust`, `review_status: "unreviewed"`, `licence_note`.
- `hv_meanings_report.json` counts, thresholds and control measurements; `hv_dutt_chapters.json` every Dutt chapter with its text and decision (unmapped chapters are kept here, with the reasons).

## Sources
| Source | Rights |
|---|---|
| archive.org `harivansh-puran-gita-press`, `_djvu.txt` (Sanskrit and Hindi OCR) | uploader's label CC BY-NC-ND 4.0; Gita Press rights not confirmed. Do not ship |
| Project Gutenberg 61937, M. N. Dutt, 1897 | public domain in the USA; PG terms apply to the PG file. No Sanskrit |

## Hindi rules (verse level)
1. The scan is split into Sanskrit lines and Hindi paragraphs; page headers, footnotes, watermark noise, chapter headings and colophons are removed. Kept text is the OCR text with whitespace collapsed. Nothing is corrected, so OCR errors and inline footnote marks remain.
2. Our half-lines are aligned to the scan's Sanskrit lines by similarity in one monotone chain (maximum weight; crossing matches are dropped).
3. A verse passes only if every usable line is in the chain, each at >= 0.65 and the mean at >= 0.75.
4. The scan's own verse numbers only link its Sanskrit to its own Hindi paragraph: same chapter segment, within 150 scan lines, exactly one candidate. A printed number is used only if a neighbouring one is consecutive with it. Our verse numbers are never used.
5. A paragraph is trusted only if its range follows the previous marker (or opens a chapter at 1), spans at most 10 shlokas, has plausible length and Hindi share, and holds no Sanskrit line, marker, header or heading leftover.
6. A paragraph covering several shlokas keeps its range (`scan_shloka_range`; `spans_beyond_this_verse: true` when it says more than this verse). Hindi may therefore include vulgate content that our critical text does not have.

Measured: the report's `similarity_controls` gives the same score for the next verse and for the best match inside a random 400-line window (both 0 of the sample reached even 0.60 on 2026-11-29). `pairing_check_shared_sanskrit_stems` is an independent check of the Sanskrit-to-Hindi link: the share of the verse's Sanskrit 4-character stems that reappear in the attached Hindi against neighbouring and random paragraphs. It is a statistical check, not proof for each verse.

## English rules (adhyaya level only)
Dutt prints no Sanskrit, so no verse-level English is attached, and chapter numbers are never used. His inline `(n)` ranges are left in the text and not interpreted. Footnotes and their reference marks are removed. A chapter is attached only when two routes agree on proper names (consonant skeletons, idf-weighted cosine):
- A: Dutt chapter against the IAST of all CE adhyayas; the best one must beat the next by 1.10.
- B: Dutt chapter against the Hindi of each Gita Press scan chapter; the best must equal the choice of a whole-book monotone alignment and beat the next by 1.15; that scan chapter must share >= 8 aligned Sanskrit lines (>= 0.75) with the adhyaya A chose. The routes are independent except that both use names from the same Dutt chapter.

A second adhyaya is added only if at least 60% of its lines lie in the same scan chapter. Items record the share of the adhyaya's lines found in that scan chapter (`ce_lines_of_this_adhyaya_in_scan_chapter`; a low value means the chapter covers only part of it) and other adhyayas sharing it. The chapter text is the vulgate chapter and can hold passages absent from the CE. An unmapped chapter does not mean it has no CE counterpart.

## Known limits
- No person has read the mapping or the Hindi against the Sanskrit beyond samples. OCR damage is not measured per verse.
- A Hindi paragraph that continues across a page break could absorb an unmarked footnote line.
- `build_mbh.py` (not part of this work) must merge `hv_meanings.json` into the Harivamsha build.
