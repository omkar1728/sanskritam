#!/usr/bin/env python3
"""Split the Gita Press Mahabharata OCR (archive.org mahabharata-by-gita-press-in-hindi-and-sanskrit) into blocks.

Usage: python3 -I parse_gitapress_hi.py <mahabharata_dir>
Input:  <dir>/raw/translations/gitapress_hi/vol<N>_djvu.txt (untrusted; read as text only)
Output: <dir>/parsed/gitapress_hi_vol<N>.json

A block is one Hindi paragraph plus the Sanskrit it translates. The paragraph ends with a double-danda verse
marker ("|| 68--70 ||"); the Sanskrit verses carrying those printed numbers must all stand before it, otherwise
the block is marked not `range_ok`. OCR text is kept verbatim (NFC and outer whitespace only). Nothing is corrected.
A block says nothing about where it belongs in our text: that is decided by gitapress_hi_attach.py.
"""
import json
import re
import sys
import unicodedata
from pathlib import Path

ITEM = "mahabharata-by-gita-press-in-hindi-and-sanskrit"
SOURCE_URL = f"https://archive.org/details/{ITEM}"
VOLUME_PARVANS = {1: [1, 2], 2: [3, 4], 3: [5, 6], 4: [7, 8, 9, 10, 11], 5: [12], 6: [13, 14, 15, 16, 17, 18]}
MAX_SPAN = 15          # a paragraph claiming more verses than this is treated as a misread marker
DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

DD = r"(?:॥|।\s*।|\|\s*\||।\s*\||\|\s*।)"                      # a double danda as the OCR writes it
END_DD = re.compile(DD + r"[\s।॥|'\"”’)\]]*$")
MARKER = re.compile(DD + r"[।॥|]*\s*([0-9०-९][0-9०-९\s\-–—½]*?(?:\s+[^\s।॥|]{1,2})?)\s*(?:" + DD + r"|[।॥|])[\s।॥|'\"”’)\]]*$")
END_DANDA = re.compile(r"[।॥|][\s।॥|'\"”’)\]]*$")
SPEAKER = re.compile(r"(?:उवाच|ऊचुः|ऊचतुः|ऊचु:)\s*[।॥|]*$")
COLOPHON_SA = re.compile(r"^\W*इति\s+(?:श्री|महाभारत)")
COLOPHON_HI = re.compile(r"^\W*इस\s+प्रकार\s+श्री")
COLOPHON_END = re.compile(r"(?:हुआ|हुआ।)[\s।॥|0-9०-९]*$")
# a single dash or a note sign and a space; "--" opens a line of quoted Hindi speech and is not a footnote
FOOTNOTE = re.compile(r"^\s*(?:(?:-|[*•†‡])\s+\S|[0-9०-९]{1,2}\s*\.\s*\S)")

# Strong Hindi evidence: forms that do not occur in Sanskrit (OCR glues postpositions to nouns, so substrings).
HI_STRONG = re.compile(
    r"ों|ें|हूँ|लिये|ऑ|है(?![ऀ-ॣ])|हैं|"
    r"(?<![\u0900-\u097F])(?:और|वह|यह|था|थे|थी|ने|में|भी|हुआ|हुई|हुए|गया|गयी|गये|रहे|रहा|रही|करके|नहीं|कहा|तुम)"
    r"(?![\u0900-\u097F])")
# Weak evidence: postposition-like word endings, also possible in Sanskrit; three are needed.
HI_WEAK = re.compile(r"(?:के|की|को|से|का)(?![ऀ-ॿ])|ड़|ढ़")


def nfc(s):
    return unicodedata.normalize("NFC", s).strip()


def hindi_line(t):
    strong = [m for m in HI_STRONG.findall(t)]
    return bool(strong) or len(HI_WEAK.findall(t)) >= 3


def parse_marker(t):
    """Closing verse marker of a line -> None (no closing double danda), or dict(a, b, half, raw).
    a is None for a bare or unreadable marker. A trailing token ("७४ ३") is the OCR's half-verse sign."""
    if not END_DD.search(t):
        m = MARKER.search(t)
        if not m:
            return None
    else:
        m = MARKER.search(t)
    if not m:
        return {"a": None, "b": None, "half": False, "raw": None}
    raw = m.group(1).strip()
    s = raw.translate(DEV_DIGITS)
    mm = re.match(r"^(\d{1,4})(?:\s*[-–—]+\s*(\d{1,4}))?(\s*½|\s+\S{1,2})?$", s)
    if not mm:
        return {"a": None, "b": None, "half": False, "raw": raw}
    a = int(mm.group(1))
    b = int(mm.group(2)) if mm.group(2) else a
    return {"a": a, "b": b, "half": bool(mm.group(3)), "raw": raw}


def _unglue_half(rng, nums):
    """OCR often prints "21 1/2" as "213": drop the last digit when only the shorter number matches a pending verse."""
    a, b, half = rng["a"], rng["b"], rng["half"]
    if b is not None and b not in nums and b >= 10 and b // 10 in nums:
        short = b // 10
        if a == b:
            return short, short, True
        if a <= short:
            return a, short, True
    return a, b, half


def parse_volume(text, vol):
    blocks = []
    pending = []                 # completed Sanskrit verses not yet translated: {"num","lines","line_no"}
    open_lines, speakers = [], []  # Sanskrit lines not yet closed by a marker
    hi = None                    # Hindi paragraph being read: {"lines","line_no","sa_run"}
    colophon = None
    stats = {"lines": 0, "footnote_or_noise": 0, "hindi_unterminated": 0, "orphan_sanskrit_verses": 0}

    def sa_line(t, no):
        nonlocal open_lines
        open_lines.append(t)
        mk_ = parse_marker(t)
        if mk_ and mk_["a"] is not None:
            pending.append({"num": mk_["b"], "lines": open_lines, "line_no": no})
            open_lines = []
        if len(open_lines) > 12:
            open_lines = open_lines[-12:]
        if len(pending) > 40:
            stats["orphan_sanskrit_verses"] += 1
            pending.pop(0)

    def close_hindi(marker, terminated=True):
        nonlocal hi, open_lines, speakers, pending
        lines, line_no = hi["lines"], hi["line_no"]
        hi = None
        flags = []
        rng = marker if marker and marker["a"] is not None else None
        covered, extra, range_ok, a, b, half = [], [], False, None, None, False
        if not terminated:
            flags.append("hindi_paragraph_unterminated")
        elif rng is None:
            flags.append("hindi_marker_without_readable_number")
        else:
            nums = {v["num"] for v in pending}
            a, b, half = _unglue_half(rng, nums)
            if not 0 <= b - a < MAX_SPAN:
                flags.append("hindi_marker_range_implausible")
            else:
                covered = [v for v in pending if a <= v["num"] <= b]
                got = [v["num"] for v in covered]
                if sorted(got) == list(range(a, b + 1)):
                    range_ok = True
                elif (got and got[-1] == b and got == sorted(set(got)) and 3 * len(got) >= 2 * (b - a + 1)
                      and sum(len(v["lines"]) for v in covered) >= b - a + 1):
                    # the last number agrees; an unread marker leaves its lines inside the following verse
                    range_ok = True
                    flags.append("some_sanskrit_verse_numbers_unreadable")
                else:
                    flags.append("sanskrit_numbers_do_not_match_hindi_marker")
                if half:     # the paragraph runs into the first line of the next verse
                    nxt = next((v for v in pending if v["num"] == b + 1), None)
                    extra = (nxt["lines"] if nxt else open_lines)[:1]
        if range_ok:
            idx = max(i for i, v in enumerate(pending) if any(v is c for c in covered))
            stats["orphan_sanskrit_verses"] += sum(1 for v in pending[:idx] if not any(v is c for c in covered))
            sanskrit = covered
            pending = pending[idx + 1:]
            if half and open_lines and extra == open_lines[:1]:
                open_lines = open_lines[1:]
        else:
            sanskrit = list(pending)
            pending, extra = [], []
            if open_lines:
                sanskrit = sanskrit + [{"num": None, "lines": open_lines, "line_no": None}]
            open_lines = []
        blocks.append({"id": f"gphi-v{vol}-{len(blocks):05d}", "vol": vol, "line_no": line_no,
                       "verse_from": a, "verse_to": b, "half": half,
                       "marker_raw": marker["raw"] if marker else None, "range_ok": range_ok,
                       "sanskrit": [{"num": v["num"], "lines": v["lines"]} for v in sanskrit],
                       "sanskrit_half_line": extra, "speakers": speakers, "hindi": "\n".join(lines),
                       "flags": flags, "printed_colophon_before": colophon})
        speakers = []

    for no, raw in enumerate(text.split("\n"), 1):
        t = nfc(raw)
        if not t:
            continue
        stats["lines"] += 1
        if not re.search(r"[ऄ-ह]", t) and not (hi and END_DD.search(t)):
            stats["footnote_or_noise"] += 1
            continue
        if hi is not None:
            if (SPEAKER.search(t) and len(t) < 45 and not hindi_line(t)):
                stats["hindi_unterminated"] += 1
                close_hindi(None, terminated=False)
                speakers.append(t)
                continue
            if COLOPHON_SA.search(t) or COLOPHON_HI.search(t):
                stats["hindi_unterminated"] += 1
                close_hindi(None, terminated=False)
            else:
                looks_sa = not hindi_line(t) and bool(END_DANDA.search(t))
                mk_ = parse_marker(t)
                if looks_sa:
                    hi["sa_run"].append((t, no))
                    if len(hi["sa_run"]) >= 2:       # two Sanskrit-looking lines in a row: the paragraph was lost
                        run = hi["sa_run"]
                        del hi["lines"][len(hi["lines"]) - len(run) + 1:]
                        stats["hindi_unterminated"] += 1
                        close_hindi(None, terminated=False)
                        for t2, n2 in run:
                            sa_line(t2, n2)
                        continue
                    hi["lines"].append(t)
                    if mk_:
                        close_hindi(mk_)
                else:
                    hi["sa_run"] = []
                    hi["lines"].append(t)
                    if mk_:
                        close_hindi(mk_)
                    elif len(hi["lines"]) > 80:
                        stats["hindi_unterminated"] += 1
                        close_hindi(None, terminated=False)
                continue
        if COLOPHON_SA.search(t) or COLOPHON_HI.search(t):
            colophon = t
            pending, open_lines, speakers = [], [], []
            stats["footnote_or_noise"] += 1
            continue
        if SPEAKER.search(t) and len(t) < 45:
            speakers.append(t)
            continue
        if FOOTNOTE.search(t):
            stats["footnote_or_noise"] += 1
            continue
        if hindi_line(t):
            if COLOPHON_END.search(t) and "अध्याय" in t:      # second line of the Hindi chapter colophon
                stats["footnote_or_noise"] += 1
                continue
            lead = []      # lines just read without a closing danda are the start of this paragraph, not Sanskrit
            while open_lines and len(lead) < 2 and not END_DANDA.search(open_lines[-1]):
                lead.insert(0, open_lines.pop())
            hi = {"lines": lead + [t], "line_no": no, "sa_run": []}
            mk_ = parse_marker(t)
            if mk_:
                close_hindi(mk_)
        else:      # a verse line; odd padas of long metres carry no danda
            sa_line(t, no)
    if hi is not None:
        close_hindi(None, terminated=False)
    stats.update(blocks=len(blocks), blocks_range_ok=sum(1 for b_ in blocks if b_["range_ok"]))
    return blocks, stats


def main():
    root = Path(sys.argv[1]).resolve()
    raw = root / "raw" / "translations" / "gitapress_hi"
    out = root / "parsed"
    for vol in VOLUME_PARVANS:
        p = raw / f"vol{vol}_djvu.txt"
        if not p.is_file():
            print(f"volume {vol}: {p.name} missing, skipped")
            continue
        blocks, stats = parse_volume(p.read_text(encoding="utf-8", errors="replace"), vol)
        (out / f"gitapress_hi_vol{vol}.json").write_text(json.dumps(
            {"source_url": SOURCE_URL, "volume": vol, "file": f"Mahabharata Volume {vol}_djvu.txt",
             "parvans": VOLUME_PARVANS[vol], "stats": stats, "blocks": blocks}, ensure_ascii=False, indent=1) + "\n",
            encoding="utf-8")
        print(vol, json.dumps(stats))


if __name__ == "__main__":
    main()
