#!/usr/bin/env python3
"""Parse Smith's BORI Critical Edition files (raw/smith/MBhNN.txt) and supplements
(raw/supp/SuppNN.txt) into JSON under parsed/. Run: python3 -I data_pipeline/mahabharata/parse_smith_mbh.py"""
import json, re, sys, unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__import__('os').environ.get('MBH_DIR', 'sources/mahabharata')).resolve()
RAW, OUT = ROOT / "raw", ROOT / "parsed"
OUT.mkdir(exist_ok=True)

def read_lines(p):
    t = p.read_text(encoding="utf-8")
    if t.startswith("﻿"): t = t[1:]
    ls = t.split("\n")
    if ls and ls[-1] == "": ls.pop()
    return [l.rstrip("\r") for l in ls]

def dump(p, o):
    p.write_text(json.dumps(o, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

SM = re.compile(r"^(\d\d)(\d{3})(\d{3})(.) (.*)$")

def parse_smith(n):
    f = RAW / "smith" / f"MBh{n:02d}.txt"
    header, lines, unparsed, blanks = [], [], [], 0
    for i, l in enumerate(read_lines(f), 1):
        if l.startswith("%"): header.append(l); continue
        if not l.strip(): blanks += 1; continue
        l = unicodedata.normalize("NFC", l)
        m = SM.match(l)
        if not m or int(m[1]) != n:
            unparsed.append((i, l)); continue
        pv, ad, vs, ch, text = m[1], m[2], m[3], m[4], m[5]
        if ch == " ": kind, text = "speaker", text.lstrip()
        elif ch.isupper(): kind = "prose"
        elif ch.islower(): kind = "verse"
        else: unparsed.append((i, l)); continue
        d = {"id": f"{pv}{ad}{vs}{ch}", "parvan": n, "adhyaya": int(ad), "verse": int(vs),
             "letter": ch, "kind": kind, "text": text, "line_no": i}
        if kind == "verse" and ";" in text:
            d["pada_split"] = [x.strip() for x in text.split(";")]
        lines.append(d)
    lu = next((h[len("% Last updated:"):].strip() for h in header if h.startswith("% Last updated:")), None)
    ids = [d["id"] for d in lines]
    nonsp = [d["id"] for d in lines if d["kind"] != "speaker"]
    dup = [k for k, c in Counter(nonsp).items() if c > 1]
    spdup = [k for k, c in Counter(d["id"] for d in lines if d["kind"] == "speaker").items() if c > 1]
    stats = {
        "lines": len(lines), "distinct_ids": len(set(ids)),
        "adhyayas": len({d["adhyaya"] for d in lines}),
        "verse_lines": sum(d["kind"] == "verse" for d in lines),
        "prose_lines": sum(d["kind"] == "prose" for d in lines),
        "speaker_lines": sum(d["kind"] == "speaker" for d in lines),
        "invocation_lines_verse000": sum(d["verse"] == 0 for d in lines),
        "last_id_char_hist": dict(Counter(("<space>" if d["letter"] == " " else d["letter"]) for d in lines)),
        "unparsed": len(unparsed), "blank_lines": blanks,
        "duplicate_ids_non_speaker": dup, "duplicate_speaker_ids": len(spdup),
        "first_id": ids[0] if ids else None, "last_id": ids[-1] if ids else None,
        "semicolon_lines": sum("pada_split" in d for d in lines),
    }
    dump(OUT / f"smith_{n:02d}.json", {"parvan": n, "source": "Smith BORI CE", "header": header,
         "last_updated": lu, "lines": lines, "stats": stats})
    if unparsed:
        (OUT / f"MBh{n:02d}_unparsed.txt").write_text("".join(f"{a}\t{b}\n" for a, b in unparsed), encoding="utf-8")
    return stats, ids

STAR = re.compile(r"^(\d\d)\*(\d{4})([A-Za-z]?)([_=])(\d+)(?: (.*))?$")
APP = re.compile(r"^(\d\d)_(\d{3})([A-Za-z]?)([_=])(\d+)(?: (.*))?$")
APPC = re.compile(r"^(\d\d)_(\d{3}): ?(.*)$")

def parse_supp(n):
    f = RAW / "supp" / f"Supp{n:02d}.txt"
    header, lines, unparsed, trailing, banners = [], [], [], [], []
    pending, blanks, seen_first = [], 0, False
    last_pass = None
    for i, l in enumerate(read_lines(f), 1):
        l = unicodedata.normalize("NFC", l)
        if l.startswith("%"):
            if not seen_first and not lines and len(header) < 5 and not l.startswith("%%") and not re.match(r"% Book \d\d", l):
                header.append(l)
            elif l.startswith("%%%") or re.match(r"% Book \d\d", l):
                banners.append({"line_no": i, "text": l})
            else:
                pending.append(l)
            continue
        if not l.strip(): blanks += 1; continue
        d = None
        m = STAR.match(l)
        if m and int(m[1]) == n:
            d = {"id": l.split(" ")[0], "kind": "star", "parvan": n, "star_no": int(m[2]),
                 "star_suffix": m[3] or None, "line_no_in_passage": int(m[5]),
                 "uncounted_header_line": m[4] == "=", "text": (m[6] or "").strip()}
        else:
            m = APP.match(l)
            if m and int(m[1]) == n:
                d = {"id": l.split(" ")[0], "kind": "appendix1", "parvan": n, "app_no": int(m[2]),
                     "app_suffix": m[3] or None, "line_no_in_passage": int(m[5]),
                     "uncounted_header_line": m[4] == "=", "text": (m[6] or "").strip()}
            else:
                m = APPC.match(l)
                if m and int(m[1]) == n:
                    d = {"id": f"{m[1]}_{m[2]}:", "kind": "appendix1", "parvan": n, "app_no": int(m[2]),
                         "app_suffix": None, "line_no_in_passage": None, "prose_layout": True,
                         "text": m[3].strip()}
                elif last_pass and not re.match(r"^\d\d[*_]", l):
                    d = {"id": last_pass + "+", "kind": "unnumbered", "parvan": n,
                         "continues_passage": last_pass, "text": l.strip()}
        if d is None:
            unparsed.append((i, l)); continue
        seen_first = True
        if d["kind"] != "unnumbered":
            last_pass = d["id"].rsplit("_", 1)[0].rsplit("=", 1)[0] if d["id"][-1] != ":" else d["id"][:-1]
        d["text"] = d["text"].strip() if d["kind"] != "unnumbered" else d["text"]
        d["line_no"] = i
        d["apparatus_comments"] = pending
        pending = []
        lines.append(d)
    trailing = pending
    stats = {"lines": len(lines), "star": sum(d["kind"] == "star" for d in lines),
             "appendix1": sum(d["kind"] == "appendix1" for d in lines),
             "unnumbered": sum(d["kind"] == "unnumbered" for d in lines),
             "star_passages": len({d["star_no"] and (d["star_no"], d["star_suffix"]) for d in lines if d["kind"] == "star"}),
             "app_passages": len({(d["app_no"], d["app_suffix"]) for d in lines if d["kind"] == "appendix1"}),
             "lines_with_comments": sum(bool(d["apparatus_comments"]) for d in lines),
             "unparsed": len(unparsed), "blank_lines": blanks, "trailing_comment_lines": len(trailing)}
    dump(OUT / f"supp_{n:02d}.json", {"parvan": n, "source": "Smith BORI CE supplementary passages",
         "header": header, "banners": banners, "lines": lines, "trailing_comments": trailing, "stats": stats})
    if unparsed:
        (OUT / f"Supp{n:02d}_unparsed.txt").write_text("".join(f"{a}\t{b}\n" for a, b in unparsed), encoding="utf-8")
    return stats

def main():
    summ, allids, checks = {}, {}, {}
    for n in range(1, 19):
        s, ids = parse_smith(n); summ[f"{n:02d}"] = s; allids[n] = ids
    checks["no_duplicate_ids_non_speaker"] = all(not s["duplicate_ids_non_speaker"] for s in summ.values())
    checks["MBh01_first_id_01001000a"] = allids[1][0] == "01001000a" or allids[1][0]
    checks["MBh01_last_id_01225019c"] = allids[1][-1] == "01225019c" or allids[1][-1]
    checks["06023001a_exists"] = "06023001a" in set(allids[6])
    supp = {f"{n:02d}": parse_supp(n) for n in range(1, 19)}
    dump(OUT / "smith_summary.json", {"parvans": summ, "checks": checks, "supp": supp})
    print(json.dumps(checks))
    for k, s in summ.items():
        print(k, s["lines"], s["adhyayas"], s["verse_lines"], s["unparsed"], s["duplicate_ids_non_speaker"][:3], s["duplicate_speaker_ids"])
    for k, s in supp.items(): print("supp", k, s)

main()
