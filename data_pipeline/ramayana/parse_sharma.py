#!/usr/bin/env python3
"""Parse the Chaturvedi Dwarka Prasad Sharma Ramayana OCR (archive.org ValmikiRamayan-Hinditranslation).

Usage: python3 -I parse_sharma.py [raw_dir]   (default: ../raw/sharma)
Reads sharma_all_djvu.txt, writes parsed/<kanda>.json and parsed/<kanda>_skipped.txt.
Output (stream): [{"idx","hint_sarga" (colophon/restart guess, unreliable),"verse_nos":[..], "lines":[..], "hindi": str|None, "ocr_flags":[..]}] in text order.
One unit = a run of consecutive Sanskrit verses followed by one Hindi paragraph.
OCR text is kept verbatim (NFC + whitespace collapse only). Nothing is corrected.
"""
import json, os, re, sys, unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = sys.argv[1] if len(sys.argv) > 1 else os.path.join("sources", "ramayan", "raw", "sharma")
OUT = os.path.join(RAW, "parsed")

# 1-based start lines of each kanda in sharma_all_djvu.txt. Ayodhya/Aranya/Sundara/Yuddha differ from the
# rough lines in the task (those pointed at table of contents / mid-sarga): found via first verse + sarga-1 colophon.
STARTS = [("baala", 1292), ("ayodhya", 22064), ("aranya", 69700), ("kishkindha", 96315),
          ("sundara", 119557), ("yuddha", 143232), ("uttara", 201730)]
EXPECTED = {"baala": 77, "ayodhya": 119, "aranya": 75, "kishkindha": 67,
            "sundara": 68, "yuddha": 131, "uttara": 111}

DIG = str.maketrans("०१२३४५६७८९", "0123456789")
NUM = r"[०-९0-9&]{1,3}"
MARKCH = set("॥।|I०१२३४५६७८९0123456789& -–.,")
NOTEEND = re.compile(r"CC-O|eGangotri|Deshmukh|Nanaji")
WATER = re.compile(r"Vinay|Avasthi|Bhuvan|Trust Donations|Deshmukh|eGangotri|Nanaji|CC-O|Initiative|Jammu|Sahib", re.I)
COLOPHON = re.compile(r"(?<![ऀ-ॿ])स(?:र्?|)्?ग(?:े|ं)?(?![ऀ-ॿ])\s*(?:पूरा|प्ररा|प्रा|पूर|समाप्त|हुआ|हुग्रा|हग्रा|हआ|ऊरा|समात|समाप्)")
RUNHEAMARKCH = set("॥।|I०१२३४५६७८९0123456789& -–.,")
NOTEEND = re.compile(r"CC-O|eGangotri|Deshmukh|Nanaji")
WATER = re.compile(r"Vinay|Avasthi|Bhuvan|Trust Donations|Deshmukh|eGangotri|Nanaji|CC-O|Initiative|Jammu|Sahib", re.I)
COLOPHON = re.compile(r"(?<![ऀ-ॿ])स(?:र्?|)्?ग(?:े|ं)?(?![ऀ-ॿ])\s*(?:पूरा|प्ररा|प्रा|पूर|समाप्त|हुआ|हुग्रा|हग्रा|हआ|ऊरा|समात|समाप्)")
RUNHEAD = re.compile(r"काण्ड|काएड|काणड|कारड|[ऀ-ॿ]+:?\s+स(?:र्?)?्?गः?\s*[०-९0-9]*\s*$")
NOTE_START = re.compile(r"^\s*(?:[०-९0-9]{1,2}\s+\S|[*†‡#&$@]\s*\S|\[\s*टिप्पणी|\[\s*डिप्पणी|टी\s)")
# strong Hindi markers only; को/का/की/सहित/तथा/कर/तक etc. are also valid Sanskrit forms
HINDI_WORDS = set("है हैं था थे थी गया गये गयी किया करते करता करने हुआ हुए हुई और में से नहीं ओर वहाँ यहाँ मैं मुझे तुम्हें हम आप अपने अपना अपनी उनके उनकी उसके उसकी इसके रहे रही रहा थीं लिये द्वारा ने भी कौन कोन उन्हें इन्हें".split())
HINDI_SUF = re.compile(r"(?:वाला|वाले|वाली|करके|हुए)$")


def norm(s):
    return re.sub(r"[ \t ]+", " ", unicodedata.normalize("NFC", s)).strip()


def toint(s):
    s = s.translate(DIG)
    return int(s) if s.isdigit() else None


def marker(t):
    t = t.rstrip()
    if not (t.endswith("॥") or t[-2:] in ("||", "।।", "II")):
        return None
    i = len(t)
    while i > 0 and t[i - 1] in MARKCH:
        i -= 1
    span = t[i:]
    # a leading danda belongs to the verse text; keep marker start at first marker char
    j = 0
    while j < len(span) and span[j] in " -–.,।|I":
        j += 1
    if span[j:j + 1] not in ("॥",) and not re.match(r"[०-९0-9&]", span[j:j + 1]) and span[j:j + 2] not in ("||", "।।", "II"):
        j = 0
    span2 = span[j:]
    nums = re.findall(r"[०-९0-9&]+", span2)
    if not nums:
        return ("bare", i + j, [])
    return ("num", i + j, [toint(x) for x in nums])


def hscore(t):
    n = 0
    for w in re.findall(r"[ऀ-ॿ]+", t):
        w = w.rstrip("‌‍")
        if w in HINDI_WORDS or (len(w) > 3 and HINDI_SUF.search(w)):
            n += 1
    return n


def is_sa(t):
    return bool(re.search(r"[।!|,;:.\-]\s*$", t)) and hscore(t) == 0 and not NOTE_START.match(t)


def parse_kanda(lines, s, e, key):
    sargas = {}      # n -> list of units
    skipped = []
    st = {"sarga": 0, "need_new": True, "lastv": 0, "grp": None, "buf": [], "bound": ""}

    def cur_units():
        return sargas.setdefault(st["sarga"], [])

    def flush():
        g = st["grp"]
        if g:
            g["ocr_flags"].append("hindi_missing")
            g["hindi"] = None
            cur_units().append(g)
        st["grp"] = None

    def new_sarga(why):
        flush()
        for ln, t in st["buf"]:
            skipped.append((ln, "trailing-at-sarga-end", t))
        st["buf"] = []
        st["sarga"] += 1
        st["need_new"] = False
        st["lastv"] = 0
        st["bound"] = why

    for i in range(s, e):
        ln = i + 1
        t = norm(lines[i])
        if not t:
            continue
        if WATER.search(t):
            skipped.append((ln, "watermark", t))
            if NOTEEND.search(t) or "Vinay" in t:
                st["note"] = False
            continue
        if st.get("note"):
            mk0 = marker(t)
            if mk0 and mk0[0] == "num" and 1 <= len(mk0[2]) and all(x is not None and x < 1000 for x in mk0[2]):
                st["note"] = False
            else:
                skipped.append((ln, "footnote", t))
                continue
        if NOTE_START.match(t) and not marker(t) and hscore(t) < 3 or re.match(r"^\s*[०-९]{1,2}\s*[.\-]?\s+\S.*\(\s*(?:गो|रा|शि)", t):
            st["note"] = True
            skipped.append((ln, "footnote", t))
            continue
        nl = len(re.findall(r"[ऄ-हक़-ॡ]", t))
        if nl < 2 and not marker(t):
            skipped.append((ln, "no-devanagari-noise", t))
            continue
        if COLOPHON.search(t) and len(t) < 110 and not marker(t):
            flush()
            for l2, t2 in st["buf"]:
                skipped.append((l2, "trailing-at-sarga-end", t2))
            st["buf"] = []
            st["need_new"] = True
            skipped.append((ln, "sarga-colophon", t))
            continue
        m = marker(t)
        if not m and RUNHEAD.search(t) and len(t) < 60:
            skipped.append((ln, "running-header", t))
            continue
        st["buf"].append((ln, t))
        if not m:
            continue
        buf = st["buf"]; st["buf"] = []
        body = t[:m[1]].strip()
        k = 0
        j = len(buf) - 2
        while j >= 0 and k < 3 and is_sa(buf[j][1]):
            k += 1; j -= 1
        mnums = m[2]
        first = next((x for x in mnums if x is not None), None)
        hb = hscore(body)
        lv = 0 if st["need_new"] else st["lastv"]
        exp = lv + 1
        valid = [x for x in mnums if x is not None]
        if st["grp"] is None and not st["need_new"] and lv == 0:
            pass
        if len(body) < 3 and not (st["grp"] is None):
            valid = []
        if valid and len(valid) == 1 and (first == exp or (first == 1 and lv >= 4)):
            is_sk = not (k == 0 and hb >= 3 and st["grp"] is not None)
        elif valid and st["grp"] is not None and (len(valid) > 1 or first <= lv):
            is_sk = (k >= 2 and hb == 0 and first != lv)
        elif st["grp"] is None:
            is_sk = True
        else:
            is_sk = k >= 1 and hb <= 1 and len(body) > 6
        if is_sk:
            # Sanskrit verse
            v = first
            slines = [x[1] for x in buf[len(buf) - 1 - k:]]
            slines[-1] = body
            lead = buf[:len(buf) - 1 - k]
            flags = []
            if st["need_new"] and not st["sarga"] and v is None:
                pass
            # sarga boundary by restart
            if st["need_new"]:
                new_sarga("colophon" if st["sarga"] else "first")
            elif v == 1 and st["lastv"] >= 4:
                new_sarga("restart")
                flags.append("sarga_boundary_by_verse_restart")
            # lead lines: lost Hindi (when a group is pending) or notes
            if lead:
                g = st["grp"]
                idx = 0
                while idx < len(lead) and not NOTE_START.match(lead[idx][1]):
                    idx += 1
                hl = lead[:idx]
                if g and hl and sum(hscore(x[1]) for x in hl) >= 2:
                    g["hindi"] = " ".join(x[1] for x in hl)
                    g["ocr_flags"].append("hindi_marker_lost")
                    cur_units().append(g); st["grp"] = None
                    lead = lead[idx:]
                for l2, t2 in lead:
                    skipped.append((l2, "lead-before-verse(note/other)", t2))
            if v is None:
                v = st["lastv"] + 1
                flags.append("marker_unreadable_inferred")
            elif v != st["lastv"] + 1:
                flags.append("verse_number_nonsequential_expected_%d" % (st["lastv"] + 1))
            if len(mnums) > 1:
                flags.append("sanskrit_marker_range")
            st["lastv"] = v
            g = st["grp"]
            if g is None:
                g = st["grp"] = {"verse_nos": [], "lines": [], "hindi": None, "ocr_flags": []}
            g["verse_nos"].append(v)
            g["lines"].extend(slines)
            g["ocr_flags"].extend(flags)
        else:
            # Hindi paragraph
            g = st["grp"]
            hl = [x for x in buf]
            if g is None:
                for l2, t2 in hl:
                    skipped.append((l2, "hindi-without-sanskrit", t2))
                continue
            # drop leading note lines (footnote carry-over) from the paragraph
            idx = 0
            while idx < len(hl) and NOTE_START.match(hl[idx][1]) and hscore(hl[idx][1]) < 2:
                skipped.append((hl[idx][0], "note-before-hindi", hl[idx][1])); idx += 1
            hl = hl[idx:]
            g["hindi"] = " ".join(x[1] for x in hl) or None
            if m[0] == "bare" or not mnums:
                g["ocr_flags"].append("hindi_marker_no_digits")
            elif set(x for x in mnums if x) != set(g["verse_nos"]) and not (len(mnums) == 1 and mnums[0] in g["verse_nos"]):
                g["ocr_flags"].append("hindi_marker_%s_vs_sanskrit_%s" % ("-".join(str(x) for x in mnums), "-".join(str(x) for x in g["verse_nos"])))
            cur_units().append(g); st["grp"] = None
    flush()
    for ln, t in st["buf"]:
        skipped.append((ln, "trailing-without-marker", t))
    # validate restart-only sarga boundaries: the new sarga must continue 1,2/3 ...
    order = sorted(sargas)
    out, prev_key = [], None
    for n in order:
        us = sargas[n]
        vs = [x for u in us for x in u["verse_nos"]]
        restart = any("sarga_boundary_by_verse_restart" in f for f in us[0]["ocr_flags"]) if us else False
        if restart and prev_key is not None and not (len(vs) >= 3 and vs[1] in (2, 3) and len(vs) >= 6):
            for u in us:
                u["ocr_flags"].append("false_restart_merged_into_previous_sarga")
            out[-1][1].extend(us)
            continue
        out.append([n, list(us)])
        prev_key = n
    sargas = {i + 1: us for i, (n, us) in enumerate(out)}
    return sargas, skipped


HDR = re.compile(r"^\W*(?:पूर्वा|उत्तरा|पूर्वी)[द्र्धर्ध]*\S*\W*$|काण[डड्ए]|कारड|^\W*(?:प्रथम|द्वितीय|तृतीय|\S+)\s*स(?:र्?)?्?गः?\W*[०-९0-9]*\W*$")


def to_stream(sargas, skipped):
    """Flatten to an ordered record stream. Sarga numbers are only hints (colophon/restart based)."""
    stream = []
    for n in sorted(sargas):
        for u in sargas[n]:
            keep = []
            for l in u["lines"]:
                l = norm(l)
                if not l or not re.search(r"[\u0904-\u0939\u0958-\u0961]{2}", l):
                    skipped.append((0, "empty-sanskrit-line", l))
                elif HDR.search(l) and not marker(l) and len(l) < 40:
                    skipped.append((0, "stray-header-in-verse-lines", l))
                else:
                    keep.append(l)
            if not keep:
                skipped.append((0, "record-dropped-no-sanskrit-lines(verse_nos=%s)" % u["verse_nos"], u["hindi"] or ""))
                continue
            stream.append({"idx": len(stream), "hint_sarga": n, "verse_nos": u["verse_nos"], "lines": keep,
                           "hindi": u["hindi"], "ocr_flags": u["ocr_flags"]})
    return stream


def main():
    with open(os.path.join(RAW, "sharma_all_djvu.txt"), encoding="utf-8", errors="replace") as f:
        lines = f.read().split("\n")
    os.makedirs(OUT, exist_ok=True)
    summ = {}
    for idx, (key, s) in enumerate(STARTS):
        e = STARTS[idx + 1][1] - 1 if idx + 1 < len(STARTS) else len(lines)
        sargas, skipped = parse_kanda(lines, s, e, key)
        stream = to_stream(sargas, skipped)
        with open(os.path.join(OUT, key + ".json"), "w", encoding="utf-8") as f:
            json.dump(stream, f, ensure_ascii=False, indent=1)
        with open(os.path.join(OUT, key + "_skipped.txt"), "w", encoding="utf-8") as f:
            for ln, why, t in skipped:
                f.write("%d\t%s\t%s\n" % (ln, why, t))
        nv = sum(len(u["verse_nos"]) for u in stream)
        nh = sum(1 for u in stream if u["hindi"])
        nu = len(stream)
        nsk = sum(1 for x in skipped if x[1] not in ("watermark", "no-devanagari-noise", "running-header", "sarga-colophon"))
        summ[key] = {"sarga_hints": len(sargas), "units": nu, "verses": nv,
                     "units_with_hindi": nh, "skipped_lines": len(skipped), "skipped_content_lines": nsk,
                     "flagged_units": sum(1 for u in stream if u["ocr_flags"])}
    print(json.dumps(summ, indent=1))


if __name__ == "__main__":
    main()
