"""Parse GRETIL Harivamsha (Vaidya CE) + Appendix I into hv_*.json. Run: python3 -I parse_hv.py
Devanagari is MACHINE-converted (indic_transliteration); IAST kept verbatim."""
import json, re, sys
from pathlib import Path
from indic_transliteration import sanscript

ROOT = Path(__import__('os').environ.get('MBH_DIR', 'sources/mahabharata')).resolve()
RAW = ROOT / "raw" / "gretil_hv"
OUT = ROOT / "parsed"
OUT.mkdir(exist_ok=True)

def deva(s):
    return sanscript.transliterate(s, sanscript.IAST, sanscript.DEVANAGARI)

def back(s):
    return sanscript.transliterate(s, sanscript.DEVANAGARI, sanscript.IAST)

def parvan_of(adh):
    # Only the Visnu-parvan start (adh 46) is stated in the text (colophon line 7937).
    # Bhavishya-parvan start (114) is INFERRED (content + Vaidya's division), not in the file.
    if adh is None or adh == 0: return None
    return 1 if adh <= 45 else (2 if adh <= 113 else 3)

def segs(text):
    """split a star/appendix text on dandas '||' '|' '/' '//' ; return stripped nonempty segments"""
    out = [s.strip() for s in re.split(r'\|\||\||//|/', text)]
    return [s for s in out if s]

def mk(id_, kind, adh, verse, parvan, padas, ls, le, markers, raw, **extra):
    u = {"id": id_, "kind": kind, "parvan_hv": parvan, "adhyaya": adh, "verse": verse,
         "padas_iast": padas, "padas_devanagari": [deva(p.replace('@', '').strip()) for p in padas],
         "lines_devanagari": [deva(p.replace('@', '').strip()) for p in padas],
         "devanagari_origin": "machine-converted (indic_transliteration IAST->DEVANAGARI)",
         "markers": markers, "line_start": ls, "line_end": le, "raw": raw}
    u.update(extra)
    return u

def text_start(lines):
    for i, l in enumerate(lines):
        if l.strip() == "# Text": return i + 1
    raise SystemExit("no '# Text'")

def line_markers(t):
    m = []
    if '+ +' in t or '+' in t: m.append("compound_split_plus")
    if '...' in t: m.append("lacuna_ellipsis")
    if '@' in t: m.append("uneven_pada_marker_@")
    if '$' in t: m.append("pada_separator_$")
    if '||' in t: m.append("double_danda")
    return m

ID_RE = re.compile(r'^(.*?)\s*//\s*HV_(\d+)(?:[.,](\d+))?\s*$')

def parse_main():
    lines = (RAW / "sa_harivaMza.txt").read_text(encoding="utf-8").split("\n")
    units, unparsed = [], []
    buf = []            # (lineno, text) pending lines since last id/blank
    adjacent = False    # no blank since the last id line
    last = None         # (adh, verse) of last id seen
    nstar = {}
    def star_unit(run, anchor, pos):
        a, v = anchor
        nstar[anchor] = nstar.get(anchor, 0) + 1
        padas = []
        for _, t in run: padas += segs(t)
        mk_ = sorted({m for _, t in run for m in line_markers(t)})
        return mk(f"*HV_{a}.{v}*{nstar[anchor]}", "star", a, v, parvan_of(a), padas,
                  run[0][0], run[-1][0], mk_, [t for _, t in run],
                  anchor_verse=f"HV_{a}.{v}", position=pos, star_number_synthetic=True)
    def runs(b):
        out = []
        for ln, t in b:
            st = '|' in t
            if out and out[-1][0] == st: out[-1][1].append((ln, t))
            else: out.append((st, [(ln, t)]))
        return out
    def flush_noid(b):  # lines before a blank with no id
        for st, run in runs(b):
            anchor = last or (0, 0)
            units.append(star_unit(run, anchor, "after_unanchored"))
    i0 = text_start(lines)
    for off, raw in enumerate(lines[i0:]):
        ln = i0 + off + 1
        t = raw.rstrip()
        if not t.strip():
            if buf: flush_noid(buf); buf = []
            adjacent = False
            continue
        s = t.strip()
        if s.startswith("[h:") or s.startswith("[k:"):
            kind = "header" if s.startswith("[h:") else "commentary"
            units.append(mk(None, kind, None, None, None, [s], ln, ln, [], [t])); continue
        if s.startswith("||*") and s.endswith("*||"):
            if buf: flush_noid(buf); buf = []
            par = 2 if "viṣṇuparva" in s else (3 if "bhaviṣyaparva" in s else (1 if "harivaṃśaparva" in s else None))
            units.append(mk(None, "prose", None, None, par, [s], ln, ln, ["prose" ] + (["parvan_colophon"] if par else []), [t]))
            adjacent = False; continue
        m = ID_RE.match(t)
        if not m:
            if '//' in t and 'HV_' in t:
                unparsed.append(f"{ln}: id-like line not matched: {t[:200]}"); continue
            buf.append((ln, t)); continue
        body, a = m.group(1), int(m.group(2))
        src_id = t[t.rindex('HV_'):]
        bad = m.group(3) is None or ',' in src_id
        v = int(m.group(3)) if m.group(3) else -1
        full = buf + [(ln, body)]
        rs = runs(full)
        # leading star run adjacent to previous id line -> belongs after previous verse
        lead = []
        if adjacent and last and rs and rs[0][0]:
            lead = rs[0][1]; rs = rs[1:]
        if lead: units.append(star_unit(lead, last, "after_previous_verse"))
        cons = [x for st, r in rs if not st for x in r]
        within = [r for st, r in rs if st]
        if '|' in body and not cons:   # id line itself carries only star text; no constituted lines
            unparsed.append(f"{ln}: id line without constituted text: {t[:120]}")
        mks = sorted({m_ for _, x in cons for m_ in line_markers(x)})
        units.append(mk(f"HV_{a}.{v}", "verse", a, v, parvan_of(a), [x for _, x in cons],
                        full[0][0], ln, mks, [x for _, x in full], id_source=src_id, id_suspect=bad))
        for r in within: units.append(star_unit(r, (a, v), "within_verse"))
        last = (a, v); buf = []; adjacent = True
    if buf: flush_noid(buf)
    repair_ids(units, unparsed)
    cnt = {}
    for st in units:   # renumber synthetic star ids in file order per anchor
        if st["kind"] == "star":
            cnt[st["anchor_verse"]] = cnt.get(st["anchor_verse"], 0) + 1
            st["id"] = f"*{st['anchor_verse']}*{cnt[st['anchor_verse']]}"
    return units, unparsed

def repair_ids(units, unparsed):
    """Source typos (malformed / duplicated ids): infer id = previous verse + 1 when the next verse
    agrees; flag it, keep id_source verbatim."""
    vs = [u for u in units if u["kind"] == "verse"]
    seen = set()
    for i, u in enumerate(vs):
        dup = u["id"] in seen
        seen.add(u["id"])
        if u["verse"] != -1 and not dup: continue
        prv = vs[i-1] if i else None; nxt = vs[i+1] if i + 1 < len(vs) else None
        ok = False
        if prv and nxt:
            a, v = prv["adhyaya"], prv["verse"] + 1
            ok = (nxt["adhyaya"], nxt["verse"]) in ((a, v + 1), (a + 1, 1))
        if not ok:
            unparsed.append(f"{u['line_end']}: suspicious id {u['id_source']} left as is")
            continue
        old = u["id"]
        u["id"], u["adhyaya"], u["verse"] = f"HV_{a}.{v}", a, v
        u["parvan_hv"] = parvan_of(a)
        u["id_repaired"] = True
        u["markers"] = sorted(set(u["markers"]) | {"id_inferred_from_sequence"})
        nxt_start = nxt["line_start"]
        for st in units:
            if st["kind"] == "star" and st["anchor_verse"] == old and u["line_start"] <= st["line_start"] < nxt_start:
                st["anchor_verse"], st["adhyaya"], st["verse"] = u["id"], a, v
                st["parvan_hv"] = parvan_of(a)
        unparsed.append(f"{u['line_end']}: source id '{u['id_source']}' repaired to {u['id']} (neighbour sequence); markers id_repaired")

APP_ID = re.compile(r'^(.*?)\((\*\*)?HV_App\.I,(\d+)([A-Z]?)\.(\d+)(?:\*\*(\d+[A-Z]?):(\d+))?\)\s*$')

def parse_app():
    lines = (RAW / "sa_harivaMza-app1.txt").read_text(encoding="utf-8").split("\n")
    units, unparsed = [], []
    start = text_start(lines)
    buf = []
    for off, raw in enumerate(lines[start:]):
        ln = start + off + 1
        t = raw.rstrip()
        if not t.strip():
            if buf:
                unparsed.append(f"{buf[0][0]}-{buf[-1][0]}: no trailing id before blank (kept as app_line_noid)")
                txt = " ".join(x for _, x in buf)
                pr = txt.lstrip().startswith("||")
                units.append(mk(None, "prose" if pr else "app_line_noid", None, None, None,
                                [txt.strip()] if pr else segs(txt), buf[0][0], buf[-1][0],
                                line_markers(txt) + (["prose"] if pr else []), [x for _, x in buf]))
                buf = []
            continue
        buf.append((ln, t))
        m = APP_ID.match(t)
        if not m:
            continue   # id lies on a later physical line of the same unit
        body_last, star, sec, subsec, line_, pas, pline = m.groups()
        body = " ".join([x for _, x in buf[:-1]] + [body_last])
        prose = body.lstrip().startswith("||")
        mks = line_markers(body) + (["prose"] if prose else [])
        ref = f"HV_App.I,{sec}{subsec}.{line_}"
        id_ = ("**" + ref + "**" + pas + ":" + pline) if star else ref
        padas = [body.strip().lstrip('|').strip().rstrip('*|').strip()] if prose else segs(body)
        units.append(mk(id_, "prose" if prose else ("star" if star else "verse"), int(sec), int(line_), None,
                        padas, buf[0][0], ln, sorted(set(mks)), [x for _, x in buf], section=sec + subsec,
                        star_passage=pas, star_line=pline))
        buf = []
    if buf:
        unparsed.append(f"{buf[0][0]}-{buf[-1][0]}: trailing lines without id")
        txt = " ".join(x for _, x in buf)
        units.append(mk(None, "app_line_noid", None, None, None, segs(txt), buf[0][0], buf[-1][0], line_markers(txt), [x for _, x in buf]))
    return units, unparsed

def check_roundtrip(units, n=20):
    import random
    random.seed(1)
    pool = [(u["id"], p) for u in units for p in u["padas_iast"]]
    fails, tot = [], 0
    for id_, p in pool:
        q = p.replace('@', '').strip()
        tot += 1
        if back(deva(q)).lower() != q.lower(): fails.append((id_, p, back(deva(q))))
    sample = random.sample(pool, min(n, len(pool)))
    sfail = [(i, p) for i, p in sample if back(deva(p.replace('@','').strip())).lower() != p.replace('@','').strip().lower()]
    return {"sample_n": len(sample), "sample_failures": len(sfail), "all_checked": tot,
            "all_failures": len(fails), "failure_examples": fails[:10]}

def main():
    mu, mun = parse_main()
    au, aun = parse_app()
    (OUT / "hv_main.json").write_text(json.dumps(mu, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "hv_app1.json").write_text(json.dumps(au, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "hv_unparsed.txt").write_text(
        "# main\n" + "\n".join(mun) + "\n# app1\n" + "\n".join(aun) + "\n", encoding="utf-8")
    verses = [u for u in mu if u["kind"] == "verse"]
    adh = {}
    for u in verses:
        if u["parvan_hv"]: adh.setdefault(u["parvan_hv"], set()).add(u["adhyaya"])
    ids = [u["id"] for u in verses]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    kinds = lambda us: {k: sum(1 for u in us if u["kind"] == k) for k in sorted({u["kind"] for u in us})}
    summ = {"main": {"units": len(mu), "kinds": kinds(mu), "verses": len(verses),
                     "star_passages": sum(1 for u in mu if u["kind"] == "star"),
                     "adhyayas_per_parvan": {str(k): len(v) for k, v in sorted(adh.items())},
                     "adhyaya_ranges": {str(k): [min(v), max(v)] for k, v in sorted(adh.items())},
                     "duplicate_ids": dup, "unparsed_lines": len(mun),
                     "parvan_note": "Vishnu-parvan start (adh 46) explicit in text; Bhavishya (114) inferred"},
            "app1": {"units": len(au), "kinds": kinds(au), "unparsed_lines": len(aun)},
            "roundtrip_main": check_roundtrip(mu), "roundtrip_app1": check_roundtrip(au)}
    (OUT / "hv_summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summ, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()
