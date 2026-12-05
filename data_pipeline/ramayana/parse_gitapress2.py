#!/usr/bin/env python3
"""Parse the SECOND Gita Press OCR (archive.org 0076-0077-shri-valmiki-ramayan, one djvu text, all 7 kandas).

Usage: python3 -I parse_gitapress2.py [raw_dir]   (default: ../raw/gitapress2)
Reuses the first-scan parser (parse_gitapress.parse_kanda) after a light, text-neutral line clean-up:
  * ZWNJ/ZWJ removed (this scan puts one after every virama), '।।' -> '॥', a trailing '|' / '।' after a verse
    number is read as '॥', short running page headers ("... काण्डे ... सर्गः") are dropped.
Nothing else is altered; Sanskrit lines stay verbatim OCR. The scan's own sarga numbers are NOT trusted:
build_unified.py places the ordered record stream into vulgate sargas by text anchoring.
Writes parsed/<key>.json (ordered records), <key>_unparsed.txt, <key>_skipped.txt, summary.json.
"""
import importlib.util, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = sys.argv[1] if len(sys.argv) > 1 else os.path.join("sources", "ramayan", "raw", "gitapress2")
OUT = os.path.join(RAW, "parsed")
SRC = os.path.join(RAW, "gp7677_djvu.txt")

_argv = sys.argv
sys.argv = [_argv[0]]
spec = importlib.util.spec_from_file_location("parse_gitapress", os.path.join(HERE, "parse_gitapress.py"))
gp1 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gp1)
sys.argv = _argv

# kanda text ranges (1-based line numbers in gp7677_djvu.txt), found by hand from the kanda title pages and
# the "... काण्डं सम्पूर्णम्" colophons; verified by check_starts() below.
RANGES = [("baala", 1, 4608, 20809, "बालकाण्डम्"), ("ayodhya", 2, 20818, 54957, "अयोध्याकाण्डम्"),
          ("aranya", 3, 54957, 73103, "अरण्यकाण्डम्"), ("kishkindha", 4, 73103, 92400, None),
          ("sundara", 5, 93871, 117239, "सुन्दरकाण्डम्"), ("yuddha", 6, 117247, 162739, "युद्धकाण्डम्"),
          ("uttara", 7, 162742, None, "उत्तरकाण्डम्")]

TRAILNUM = re.compile(r"([०-९0-9])\s*[|।]\s*$")
RUNHDR = re.compile(r"^\W{0,4}\S*\s*\S*का\S{0,3}डे\s+\S+\s+\S{1,8}\W{0,4}$")


def clean_line(l):
    l = l.replace("‌", "").replace("‍", "").replace("।।", "॥").replace(" ", " ")
    l = TRAILNUM.sub(r"\1॥", l.rstrip())
    return l


def main():
    os.makedirs(OUT, exist_ok=True)
    with open(SRC, encoding="utf-8", errors="replace") as f:
        raw = f.read().split("\n")
    for key, n, a, b, name in RANGES:
        if name:
            assert name in raw[a - 1], (key, raw[a - 1])
    lines = [clean_line(l) for l in raw]
    summary = {}
    for key, knum, a, b, _ in RANGES:
        b = b or len(lines)
        # keep line numbering of the original file (blank out dropped headers instead of deleting)
        seg = lines[:b]
        dropped = 0
        for i in range(a, b):
            t = seg[i].strip()
            if t and len(t) < 70 and "॥" not in t and ("काण्डे" in t or "काएडे" in t or "काप्डे" in t or "काण्डै" in t) and "इत्य" not in t:
                seg[i] = ""
                dropped += 1
        units, unp, skp, titles, heads = gp1.parse_kanda(seg, a, b, key, knum)
        for u in units:
            u["source_scan"] = "gp7677"
        with open(os.path.join(OUT, key + ".json"), "w", encoding="utf-8") as f:
            json.dump(units, f, ensure_ascii=False, indent=1)
        with open(os.path.join(OUT, key + "_unparsed.txt"), "w", encoding="utf-8") as f:
            for ln, t in unp:
                f.write("%d\t%s\n" % (ln, t))
        with open(os.path.join(OUT, key + "_skipped.txt"), "w", encoding="utf-8") as f:
            for ln, why, t in skp:
                f.write("%d\t%s\t%s\n" % (ln, why, t))
        summary[key] = {"start_line": a, "end_line": b, "units": len(units),
                        "explicit": sum(1 for u in units if u["verse_ref_confidence"] == "explicit"),
                        "flagged": sum(1 for u in units if u["ocr_flags"]), "unparsed_lines": len(unp),
                        "running_headers_dropped": dropped, "sarga_headings_seen": heads}
    with open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
