#!/usr/bin/env python3
"""Convert the unified Mahabharata (critical edition), Southern-only and Harivamsha trees to JobRecord JSONL (SPEC 13.7).

usage: python mbh_to_jsonl.py <unified_root> <out_dir> [--work mahabharata|mahabharata_southern|harivamsha|all]
<unified_root> contains <parvan>/[southern_only_]adhyaya_NNN/verse_NNN.json and
harivamsha/<part>/adhyaya_NNN/unit_NNNN.json.
Per work it writes <work>.jsonl, <work>_long.jsonl (more than 4 padas) and <work>_held.tsv
(verse_id, reason, source path, optional note).
Text is only read, never edited. Every record carries `source` (the verse file's source string and licence note).
Mahabharata: critical_smith only. Speaker lines stay in the padas but are ignored when the meter is detected.
Mahabharata Southern: southern_sarit of the Southern-only verse files; rows that are not plain verse, or that
repeat rendered critical text, are held. Both use meter_detect.choose_meter; a record whose clip is only the
closest one has meter_fallback, meter_detected and meter_quarters.
Harivamsha: only constituted verses of the main text are rendered; long-meter tags must pass strict_reject.
Duplicate texts are listed on stderr and kept. Exit code 1 when a critical or Harivamsha row has no text.
"""
import argparse
import collections
import itertools
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from backend.engine.epic_text import (REPEAT_FAR_MIN_BLOCK, REPEAT_MIN_CHARS, _TRAILING, _key,  # noqa: E402
                                      _matched, find_repeats, has_junk, render_padas)
from backend.engine.meter_detect import (ANUSHTUBH, choose_meter, quarter_note, strict_reject,  # noqa: E402
                                         weights)

PARVAN_ORDER = ["adi", "sabha", "aranyaka", "virata", "udyoga", "bhishma", "drona", "karna", "shalya", "sauptika",
                "stri", "shanti", "anushasana", "ashvamedhika", "ashramavasika", "mausala", "mahaprasthanika",
                "svargarohana"]
HV_VARIANT = "harivamsha_gretil_translit"
HV_DIRS = ["front", "parvan_1", "parvan_2", "parvan_3", "unplaced", "appendix_1"]
MAX_PADAS = 4
SOUTHERN = "mahabharata_southern"
SOUTHERN_VARIANT = "southern_sarit"
WORKS = ["mahabharata", SOUTHERN, "harivamsha"]
# Each pada is rendered in one pass lasting (reference clip + syllables * seconds per syllable). 64 syllables
# stays under about 32 s with the slowest and longest clips; the model cuts off at about 43 s.
MAX_PADA_SYLLABLES = 64
# Southern rows without a real meter: a stretch without any danda longer than this is suspected prose (the
# longest half-verse in the bank is 42).
PROSE_SYLLABLES = 44
# an adhyaya folder with this many rows held as prose_suspected / line_too_long is a prose chapter
PROSE_CHAPTER_ROWS = 3
VERSE_PAIR_SYLLABLES = (16, 22, 24, 32)
# a Southern row this much inside one rendered critical verse of the parvan (blocks of at least
# epic_text.REPEAT_FAR_MIN_BLOCK letters) is held repeats_critical_parvan
PARVAN_COVERAGE = 0.95
SPEAKER_MAX_SYLLABLES = 14
TITLE_MAX_SYLLABLES = 20

# anything but the Devanagari block, space and zero-width joiners; ';' marks quarters in the critical text
_FOREIGN_CRIT = re.compile(r"[^ऀ-ॿ ;‌‍]")
_FOREIGN_HV = re.compile(r"[^ऀ-ॿ ‌‍]")
# Transliteration artefacts (Harivamsha only; the critical text has real hiatus such as a vowel inside a compound):
# an independent vowel glued to the preceding letter, a virama not followed by a consonant / space / end,
# or candrabindu / anusvara / visarga with nothing that can carry it (avagraha can: it stands for an elided vowel).
_ARTEFACT = re.compile(
    r"(?<=[ँ-्])[ऄ-औॠॡ]"
    r"|्(?![क-ह ‌‍]|$)"
    r"|(?<![ऄ-ह़-ौॠॡ])[ँ-ः]")


def _junk(lines, foreign) -> bool:
    return any(has_junk(l) or foreign.search(l) for l in lines)


def _pada(line) -> str:
    """The render_padas clean-up for one line (a test keeps the two equal)."""
    return _TRAILING.sub("", re.sub(r" {2,}", " ", line.replace(";", " "))).strip()


def _render(lines, kinds):
    """Harivamsha: (padas, meter, reason, sub). sub is set when a long-meter tag fails meter_detect.strict_reject."""
    verse = [l for l, k in zip(lines, kinds) if k != "speaker"]
    _, meter, reason = render_padas(verse or lines)
    sub = None if reason else strict_reject(verse or lines, meter or ANUSHTUBH)
    if sub:
        reason = "meter_unrecognised"
    padas = [_pada(l) for l in lines]
    if not reason and not all(padas):
        reason = "no_text"
    return (None, None, reason, sub) if reason else (padas, meter, None, None)


def _note(lines, sub) -> str:
    """Held-file note: '<sub-category> <quarter syllable counts>'; 'unmatched-shape' = classify found no meter."""
    return f"{sub or 'unmatched-shape'} {quarter_note(lines)}"


def _syllables(text) -> int:
    return len(weights(text))


def _choose(padas, detect):
    """Mahabharata and Southern: (padas, meter, reason, note, marks). `detect` are the lines the meter is read
    from; marks are the extra record fields of a fallback clip."""
    longest = max(map(_syllables, padas))
    if longest > MAX_PADA_SYLLABLES:
        return None, None, "line_too_long", f"{longest} syllables in one pada", {}
    name, category = choose_meter(detect)
    marks = {} if category is None else {"meter_fallback": True, "meter_detected": category,
                                         "meter_quarters": quarter_note(detect)}
    return padas, None if name == ANUSHTUBH else name, None, "", marks


def _critical(d):
    """Critical verse -> (padas, meter, reason, note, marks); None when the file has no critical text."""
    cs = (d.get("text") or {}).get("critical_smith")
    if not cs:
        return None
    lines, kinds = cs.get("lines") or [], cs.get("kinds") or []
    if "prose" in kinds:
        return None, None, "prose", "", {}
    if not lines or len(lines) != len(kinds) or not all(isinstance(l, str) and l.strip() for l in lines):
        return None, None, "no_text", "", {}
    lines = [l.strip() for l in lines]
    if _junk(lines, _FOREIGN_CRIT):
        return None, None, "junk_in_text", "", {}
    padas = [_pada(l) for l in lines]
    if not all(padas):
        return None, None, "no_text", "", {}
    return _choose(padas, [l for l, k in zip(lines, kinds) if k != "speaker"] or lines)


def mahabharata_row(d):
    """Unified verse -> (padas, meter, reason, note); None when the file has no critical text (not a row)."""
    row = _critical(d)
    return None if row is None else row[:4]


# ---- Southern-only rows. The patterns below only classify rows to hold; no text is changed.
_DEVA_LETTER = re.compile(r"[ऄ-हक़-ॡ]")
_COLOPHON = re.compile(
    r"इत[िी]\s*र?\s*श्र[ीा]\s*म"                      # iti shriman...
    r"|महाभार.{0,60}पर्वणि"
    r"|[ोौ]\s*ऽ?\s*[धष]्यायः\s*(?=[।॥(|*]|$)"          # ordinal + 'o 'dhyayah
    r"|समाप्तं?\s+(?:च\s+)?\S*पर्व(?!णि)|पर्व[ंः]?\s*(?:च\s+)?समाप्त(?:म्|ं)")
_EDITORIAL = re.compile(r"तस(्य|्म)ायमाद्यः\s*श्लोकः|पर्व\S{0,2}\s+भविष्यति")
_TITLE_END = re.compile(r"(पर्व[ंः]?|ध्यायः)$")
_INVOCATION = re.compile(r"^(श्रीः|ओम्|ॐ|हरिःओम्|हरिःॐ|(ॐ|ओम्)?श्री\S{0,30}नमः)$")
_SPEAKER_END = re.compile(r"(वाच|उवच|[ऊू]चुः|[ऊू]चतुः)$")
_BRACKET = re.compile(r"[()\[\]{}]")
_PRINTED_NUMBER = re.compile(r"(?<=[।॥])\s*[0-9०-९]+(?=\s*(?:[।॥]|$))|\s*[0-9०-९]+(?=\s*[।॥])")
_NOT_LETTER = re.compile(r"[^ऀ-ॣ ]")
_SEGMENT = re.compile(r"[।॥|]+")


def _segments(lines) -> list[str]:
    """Stretches between dandas that hold at least one Devanagari letter."""
    return [s.strip() for l in lines for s in _SEGMENT.split(l) if _DEVA_LETTER.search(s)]


def _bare(text) -> str:
    return " ".join(_NOT_LETTER.sub(" ", text).split())


def _is_speaker(segment) -> bool:
    bare = _bare(segment)
    return bool(_SPEAKER_END.search(bare)) and _syllables(bare) <= SPEAKER_MAX_SYLLABLES


def _label_reason(lines, units):
    """colophon / chapter_heading / invocation_label / speaker_only / prose, else None."""
    joined = " ".join(lines)
    if _COLOPHON.search(joined):
        return "colophon"
    bare = _bare(_SEGMENT.sub(" ", joined))
    if (_EDITORIAL.search(joined) or any(u.get("type") == "head" for u in units)
            or (_syllables(bare) <= TITLE_MAX_SYLLABLES and _TITLE_END.search(bare)
                and (len(_segments(lines)) == 1 or bare.startswith("अथ")))
            or any(u.get("kind") == "heading" for u in units)):
        if not _INVOCATION.match(bare.replace(" ", "")):
            return "chapter_heading"
    if _INVOCATION.match(bare.replace(" ", "")):
        return "invocation_label"
    segments = _segments(lines)
    if segments and all(map(_is_speaker, segments)):
        return "speaker_only"
    if any(u.get("kind") == "prose" for u in units):
        return "prose"
    return None


def _verse_like(w: str) -> bool:
    """A stretch between dandas that could be epic verse: a verse length and the cadence before the free last
    syllable (anushtubh and jagati end L G L x, trishtubh L G x)."""
    n = len(w)
    anushtubh_end, trishtubh_end = w[-4:-1] == "LGL", w[-3:-1] == "LG"
    if 15 <= n <= 17 or 31 <= n <= 33:
        return anushtubh_end
    if n in (8, 11, 12) or 21 <= n <= 31 or 37 <= n <= 43:
        return anushtubh_end or trishtubh_end
    return False


def _verse_segments(lines) -> list[str]:
    """Weights of the stretches between dandas, speaker stretches left out."""
    segments = _segments(lines)
    return [weights(s) for s in [s for s in segments if not _is_speaker(s)] or segments]


def _in_prose_chapter_suspect(lines, fallback) -> bool:
    """In a prose chapter: some stretch is not verse-like, or the row has no real meter and not two or more
    stretches within 3 syllables of each other. Two equal verse-length stretches are always let through."""
    found = _verse_segments(lines)
    sizes = set(map(len, found))
    if len(found) > 1 and len(sizes) == 1 and sizes <= set(VERSE_PAIR_SYLLABLES):
        return False
    if fallback and (len(found) < 2 or max(sizes) - min(sizes) > 3):
        return True
    return not all(map(_verse_like, found))


def _verse_shape(found) -> bool:
    """All stretches of about anushtubh length, or two or more long ones of about equal length."""
    sizes = list(map(len, found))
    if all(15 <= n <= 17 or 31 <= n <= 33 for n in sizes):
        return True
    return len(sizes) > 1 and 21 <= min(sizes) and max(sizes) <= 43 and max(sizes) - min(sizes) <= 2


def _plain_row(lines, lenient=False):
    """Gates from line length on, for lines without junk: (padas, meter, reason, note, marks).
    lenient (outside prose chapters): a row with the shape of verse is not suspected of being prose."""
    padas = [_pada(l) for l in lines]
    if not all(padas):
        return None, None, "no_text", "", {}
    segments = _segments(lines)
    row = _choose(padas, [s for s in segments if not _is_speaker(s)] or segments)
    if row[2] is None:
        found = _verse_segments(lines)
        verse_like, longest = sum(map(_verse_like, found)), max(map(len, found))
        if ((2 * verse_like < len(found) or (row[4] and longest > PROSE_SYLLABLES))
                and not (lenient and _verse_shape(found))):
            note = f"{verse_like} of {len(found)} stretches verse-like, longest {longest} syllables"
            return None, None, "prose_suspected", note, {}
    return row


def southern_row(d, lenient=False):
    """Southern-only verse -> (padas, meter, reason, note, marks, number_only); None for other files.

    The repeat check is not done here (see convert). number_only is the row that would result if the printed
    verse numbers beside dandas were the only thing wrong (reason 'printed_number_only'); it is never written.
    """
    if d.get("kind") != "southern_only":
        return None
    ss = (d.get("text") or {}).get(SOUTHERN_VARIANT) or {}
    lines, units = ss.get("lines") or [], ss.get("units") or []

    def held(reason, note=""):
        return None, None, reason, note, {}, None

    if not lines or not all(isinstance(l, str) for l in lines) or not _DEVA_LETTER.search("".join(lines)):
        return held("no_text")
    lines = [l.strip() for l in lines]
    if not all(lines):
        return held("no_text")
    reason = _label_reason(lines, units)
    if reason:
        return held(reason)
    if _BRACKET.search("".join(lines)) or any(u.get("variants_or_parenthesised") for u in units):
        return held("variant_reading")
    if _junk(lines, _FOREIGN_HV):
        without = [_PRINTED_NUMBER.sub("", l).strip() for l in lines]
        if not _junk(without, _FOREIGN_HV) and all(without):
            row = _plain_row(without, lenient)
            if row[2] is None:
                return None, None, "printed_number_only", "", {}, row
        return held("junk_in_text")
    return (*_plain_row(lines, lenient), None)


def harivamsha_row(d):
    """Unified Harivamsha unit -> (padas, meter, reason, note)."""
    if d.get("part") != "main":
        return None, None, "appendix", ""
    if d.get("kind") == "star":
        return None, None, "star_passage", ""
    if d.get("kind") == "prose" or "prose" in (d.get("markers") or []):
        return None, None, "prose", ""
    lines = (d.get("text") or {}).get("devanagari_machine_transliterated") or []
    if d.get("kind") != "verse" or not lines or not all(isinstance(l, str) and l.strip() for l in lines):
        return None, None, "no_text", ""
    lines = [l.strip() for l in lines]
    if _junk(lines, _FOREIGN_HV):
        return None, None, "junk_in_text", ""
    if any(_ARTEFACT.search(l) for l in lines):
        return None, None, "translit_artifact", ""
    padas, meter, reason, sub = _render(lines, ["verse"] * len(lines))
    return padas, meter, reason, _note(lines, sub) if reason == "meter_unrecognised" else ""


def harivamsha_id(d) -> str:
    """Stable id in [a-z0-9_-]: hv-<adhyaya>-<verse> for main verses; other units (all held) are told apart
    by part and source_index."""
    if d.get("part") == "main" and d.get("kind") == "verse":
        return f"hv-{int(d['adhyaya']):03d}-{int(d['verse']):03d}"
    part = "app" if d.get("part") != "main" else "main"
    return f"hv-{part}-unit{int(d['source_index']):05d}"


def _number(path: Path) -> int:
    m = re.search(r"(\d+)$", path.stem)
    return int(m.group(1)) if m else 10**9


def _files(root: Path, work: str):
    """(book, source path) in reading order."""
    if work == "harivamsha":
        books = [("harivamsha", root / "harivamsha" / p) for p in HV_DIRS]
        pattern, chapter_dirs = "unit_*.json", ["adhyaya_*"]
    else:
        books = [(b, root / b) for b in PARVAN_ORDER]
        pattern = "verse_*.json"
        chapter_dirs = ["adhyaya_*"] + (["southern_only_adhyaya_*"] if work == SOUTHERN else [])
    for book, base in books:
        for glob in chapter_dirs:
            for chapter in sorted((p for p in base.glob(glob) if p.is_dir()), key=lambda p: (_number(p), p.name)):
                for f in sorted(chapter.glob(pattern), key=_number):
                    yield book, f


def _source(d, variant=None) -> str:
    """Human-readable provenance from the verse file: source string and, where it applies, the licence note."""
    if variant == SOUTHERN_VARIANT:
        # not the file's licence_note: it describes the Critical Edition, which this text is not
        parts = [d["text"][variant].get("source")]
    elif variant:
        parts = [d["text"][variant].get("source"), d.get("licence_note")]
    else:  # Harivamsha files name the source inside the licence note
        parts = [d.get("licence_note"), d.get("devanagari_origin")]
    out = " | ".join(p for p in parts if p)
    if not out:
        raise ValueError(f"no source or licence note for {d.get('id')!r}")
    return out


def _record(work, book, d, f):
    """(verse_id, chapter, seq, record fields) for one verse file."""
    if work == "harivamsha":
        return harivamsha_id(d), d.get("adhyaya"), d.get("verse"), {
            "text_variant": HV_VARIANT, "source": _source(d), "text_machine_transliterated": True}
    variant = SOUTHERN_VARIANT if work == SOUTHERN else "critical_smith"
    chapter = d.get("adhyaya")
    if f.parent.name.startswith("southern_only_"):
        chapter = 1000 + _number(f.parent)  # as backend.app.epics_import numbers them
    return d["id"], chapter, d.get("seq_in_adhyaya"), {"text_variant": variant, "source": _source(d, variant)}


class _Contained:
    """Rendered critical texts of one parvan, indexed by letter runs, to find a row lying inside one of them."""

    def __init__(self, texts):
        self.texts, self.index = texts, collections.defaultdict(set)  # texts: [(verse_id, key)]
        for n, (_, key) in enumerate(texts):
            for i in range(len(key) - REPEAT_FAR_MIN_BLOCK + 1):
                self.index[key[i:i + REPEAT_FAR_MIN_BLOCK]].add(n)

    def find(self, key):
        """(verse_id, coverage) of the critical verse covering >= PARVAN_COVERAGE of key, else None."""
        if len(key) < REPEAT_MIN_CHARS:
            return None
        shared = collections.Counter()
        for i in range(len(key) - REPEAT_FAR_MIN_BLOCK + 1):
            shared.update(self.index.get(key[i:i + REPEAT_FAR_MIN_BLOCK], ()))
        for n, _ in sorted(shared.items(), key=lambda x: (-x[1], x[0]))[:10]:
            vid, other = self.texts[n]
            coverage = len(_matched(key, other, REPEAT_FAR_MIN_BLOCK)[0]) / len(key)
            if coverage >= PARVAN_COVERAGE:
                return vid, coverage
        return None


def _southern_book(entries):
    """Southern rows of one parvan with the repeat check applied.

    entries: [(path, data)] of every verse file of the parvan. Only critical records that are rendered count,
    so nothing is held as a repeat of text that gets no audio. A row is compared with the whole critical text
    of the parvan (identical letters, then nearly all of it inside one verse), then by epic_text.find_repeats with
    the rendered critical verses of its adhyaya (for a Southern-only adhyaya: those mapped to that Southern
    adhyaya). Before that, in a prose chapter, rows with a stretch that is not verse-like are held.
    Returns {path: (padas, meter, reason, note, marks)}.
    """
    critical, identical, by_dir, by_southern = {}, {}, collections.defaultdict(list), collections.defaultdict(list)
    southern = collections.defaultdict(list)
    for f, d in entries:
        row = _critical(d)
        if row is not None and row[2] is None:
            rec = (d["id"], "critical_smith", row[0], d.get("seq_in_adhyaya"))
            critical[f] = rec
            identical.setdefault(_key(row[0]), d["id"])
            by_dir[f.parent].append(rec)
            for n in ((d.get("refs") or {}).get("southern") or {}).get("adhyaya") or []:
                by_southern[n].append(rec)
        row = southern_row(d)
        if row is not None:
            southern[f.parent].append((f, d, row))
    contained = _Contained([(r[0], _key(r[2])) for r in critical.values()])
    out = {}
    for folder, items in southern.items():
        renderable, numbered = [], []
        # rows that do not even have the shape of verse tell whether this is a prose chapter
        prose_chapter = sum(
            row[2] == "line_too_long" or (row[2] == "prose_suspected" and not
                                          _verse_shape(_verse_segments(d["text"][SOUTHERN_VARIANT]["lines"])))
            for _, d, row in items) >= PROSE_CHAPTER_ROWS
        for f, d, row in items:
            if not prose_chapter:
                row = southern_row(d, lenient=True)
            padas, meter, reason, note, marks, number_only = row
            candidate = padas if reason is None else number_only[0] if number_only else None
            same = identical.get(_key(candidate)) if candidate else None
            if same:
                out[f] = (None, None, "identical_to_critical", same, {})
                continue
            inside = contained.find(_key(candidate)) if candidate else None
            if inside:
                out[f] = (None, None, "repeats_critical_parvan", f"{inside[0]} {inside[1]:.2f}", {})
                continue
            out[f] = row[:5]
            if candidate and prose_chapter and _in_prose_chapter_suspect(
                    d["text"][SOUTHERN_VARIANT]["lines"], bool((row[4] if reason is None else row[5][4]))):
                if reason is None:
                    out[f] = (None, None, "prose_suspected", "in a prose chapter", {})
                else:  # number-only row that looks like prose stays held as junk
                    out[f] = (None, None, "junk_in_text", "", {})
                continue
            if candidate:
                (renderable if reason is None else numbered).append(
                    (d["id"], SOUTHERN_VARIANT, candidate, d.get("seq_in_adhyaya"), f))
        if folder.name.startswith("southern_only_"):
            context, merge = by_southern.get(_number(folder), []), False
        else:
            context, merge = by_dir.get(folder, []), True

        def repeats(rows):
            seq = context + [r[:4] for r in rows]
            if merge:
                seq.sort(key=lambda r: (r[3] or 0, r[0]))
            return find_repeats([r[:3] for r in seq])

        found = repeats(renderable)
        for vid, _, _, _, f in renderable:
            if vid in found:
                reason, other, cov = found[vid]
                out[f] = (None, None, reason, f"{other} {cov:.2f}", {})
        kept = [r for r in renderable if r[0] not in found]
        for cand in numbered:  # one at a time: a held row never causes another to be held
            hit = repeats(sorted(kept + [cand], key=lambda r: r[3] or 0)).get(cand[0])
            if hit:
                out[cand[4]] = (None, None, hit[0], f"{hit[1]} {hit[2]:.2f}", {})
    return out


def _rows(root: Path, work: str):
    """(book, path, data, row) in reading order; row = (padas, meter, reason, note, marks) or None (not a row)."""
    for book, group in itertools.groupby(_files(root, work), key=lambda bf: bf[0]):
        entries = [(f, json.loads(f.read_text(encoding="utf-8"))) for _, f in group]
        if work == SOUTHERN:
            # the repeat check needs the critical verses too
            extra = [(f, json.loads(f.read_text(encoding="utf-8"))) for f in
                     sorted((root / book).glob("adhyaya_*/verse_*.json"))]
            rows = _southern_book(list(dict(entries + extra).items()))
        for f, d in entries:
            if work == SOUTHERN:
                row = rows.get(f)
            elif work == "mahabharata":
                row = _critical(d)
            else:
                row = (*harivamsha_row(d), {})
            yield book, f, d, row


def convert(root: Path, out_dir: Path, work: str) -> dict:
    """Write the three files of one work and return its counts."""
    out_dir.mkdir(parents=True, exist_ok=True)
    c = collections.Counter()
    reasons, meters, fallbacks = collections.Counter(), collections.Counter(), collections.Counter()
    ids, texts = set(), collections.defaultdict(list)
    with open(out_dir / f"{work}.jsonl", "w", encoding="utf-8") as out, \
            open(out_dir / f"{work}_long.jsonl", "w", encoding="utf-8") as long_out, \
            open(out_dir / f"{work}_held.tsv", "w", encoding="utf-8") as held:
        for book, f, d, row in _rows(root, work):
            if row is None:
                c["skipped"] += 1
                continue
            padas, meter, reason, note, marks = row
            vid, chapter, seq, fields = _record(work, book, d, f)
            if vid in ids or not re.fullmatch(r"[a-z0-9_-]+", vid):
                raise ValueError(f"duplicate or bad verse_id {vid!r} ({f})")
            ids.add(vid)
            c["rows"] += 1
            if reason:
                reasons[reason] += 1
                held.write(f"{vid}\t{reason}\t{f}" + (f"\t{note}" if note else "") + "\n")
                continue
            rec = {"schema": 1, "verse_id": vid, "work": work, "book": book, "chapter": chapter, "seq": seq,
                   "text_fallback": False, "text_ocr": False, **fields, "padas": padas}
            if meter:
                rec["meter"] = meter
            rec.update(marks)
            if marks:
                fallbacks[f"{marks['meter_detected']} -> {meter or ANUSHTUBH}"] += 1
            meters[meter or ANUSHTUBH] += 1
            texts[tuple(padas)].append(vid)
            kind = "long" if len(padas) > MAX_PADAS else "written"
            c[kind] += 1
            (long_out if kind == "long" else out).write(json.dumps(rec, ensure_ascii=False) + "\n")
    dups = [v for v in texts.values() if len(v) > 1]
    for group in dups:
        print("duplicate text (kept): " + " ".join(group), file=sys.stderr)
    return {"rows": c["rows"], "written": c["written"], "long": c["long"], "held": sum(reasons.values()),
            "skipped": c["skipped"], "reasons": dict(reasons), "meters": dict(meters),
            "fallbacks": dict(fallbacks),
            "duplicate_groups": len(dups), "duplicate_records": sum(map(len, dups))}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("out_dir")
    ap.add_argument("--work", choices=WORKS + ["all"], default="all")
    a = ap.parse_args(argv)
    failed = False
    for work in (WORKS if a.work == "all" else [a.work]):
        s = convert(Path(a.root), Path(a.out_dir), work)
        print(f"{work}: " + json.dumps(s, ensure_ascii=False))
        # some Southern-only files hold only an empty line; that is expected there
        failed |= not s["rows"] or (work != SOUTHERN and bool(s["reasons"].get("no_text")))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
