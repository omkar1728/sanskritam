#!/usr/bin/env python3
"""Merge the Mahabharata sources into one JSON file per verse (mirrors data_pipeline/ramayana/build_unified.py).

Usage: python3 -I build_mbh.py <mahabharata_dir> <parvan_key|all|harivamsha>
  parvan_key: adi sabha aranyaka virata udyoga bhishma drona karna shalya sauptika stri shanti
              anushasana ashvamedhika ashramavasika mausala mahaprasthanika svargarohana
              (a trailing 'parva'/'parvan' is accepted, e.g. mausalaparva; a number 1..18 also works)

Inputs (<dir>/parsed): smith_NN (BORI CE), supp_NN (star / Appendix I passages), sarit_NN (Southern text,
SARIT; xml parvans 15/16 are swapped and are re-aligned by content), hv_main / hv_app1 (Harivamsha, machine
transliterated to Devanagari), optional trans_<name>_NN.json (translations, see attach_translations).
Output: <dir>/unified/<key>/adhyaya_NNN/verse_NNN.json, _adhyaya.json, <key>/_report.json,
        <dir>/unified/supplements/NN.json, <dir>/unified/harivamsha/...

Text sources are aligned per chapter at line level by text similarity (never by verse number):
similarity < MIN is never merged, < HIGH is flagged LOW. Helpers are imported from the Ramayana script.
Verse-level translations are attached only where the Sanskrit supports it (see attach_translations); a number
on its own never attaches anything.
"""
import collections
import importlib.util
import json
import math
import re
import shutil
import sys
from difflib import SequenceMatcher
from pathlib import Path

PARVANS = ["adi", "sabha", "aranyaka", "virata", "udyoga", "bhishma", "drona", "karna", "shalya", "sauptika",
           "stri", "shanti", "anushasana", "ashvamedhika", "ashramavasika", "mausala", "mahaprasthanika",
           "svargarohana"]
NAMES = ["Adi", "Sabha", "Aranyaka", "Virata", "Udyoga", "Bhishma", "Drona", "Karna", "Shalya", "Sauptika", "Stri",
         "Shanti", "Anushasana", "Ashvamedhika", "Ashramavasika", "Mausala", "Mahaprasthanika", "Svargarohana"]
LICENCE = "CE text (c) BORI; internal use only, do not ship without BORI permission"
LICENCE_HV = ("Harivamsha: GRETIL text (CC BY-NC-SA 4.0, non-commercial) based on the BORI critical edition "
              "(c) BORI; Devanagari is our machine transliteration of GRETIL IAST. Internal use only")
SRC_CE = "BORI Critical Edition, Tokunaga typing, Smith revision (bombay.indology.info)"
SRC_SA = "Mahabharata Southern recension, SARIT TEI XML (CC BY-SA 3.0)"
WINDOW = 60          # first-pass forward window (positions) when discovering chapter mapping
MIN, HIGH = 0.60, 0.85
VERIFY = 0.95        # CE-numbered translations: whole-row Devanagari similarity needed to attach
HALF_MIN_LEN = 16    # shortest half-line key that counts as text evidence for a number candidate
SPEAKER_RE = re.compile(r"(उवाच|ऊचुः|ऊचतुः)[\s।॥|०-९0-9]*$")
MACHINE_PROVENANCE = ("machine text, unverified and unreviewed: translator unknown, method not stated; "
                      "samples contain invented content")


# ---------------------------------------------------------------- import Ramayana helpers
def load_sibling(name):
    spec = importlib.util.spec_from_file_location(name, str(Path(__file__).resolve().parent / f"{name}.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_ram(root):
    p = Path(__file__).resolve().parent.parent / "ramayana" / "build_unified.py"
    spec = importlib.util.spec_from_file_location("ram_build_unified", str(p))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


R = None
_bi_cache, _ch_cache = {}, {}


def _bigrams(s):
    c = _bi_cache.get(s)
    if c is None:
        c = collections.Counter(s[i:i + 2] for i in range(len(s) - 1))
        _bi_cache[s] = c
    return c


def _chars(s):
    c = _ch_cache.get(s)
    if c is None:
        c = collections.Counter(s)
        _ch_cache[s] = c
    return c


def fsim(a, b):
    """Same contract as the Ramayana sim() but with cheap prefilters (length, character multiset, bigram
    overlap) so that whole parvans stay fast. The bigram prefilter is heuristic (a pair with ratio >= MIN
    and few, long matching blocks always shares >= 30% of bigrams)."""
    if a == b:
        return 1.0
    la, lb = len(a), len(b)
    if not la or not lb or 2 * min(la, lb) / (la + lb) < MIN:
        return 0.0
    ca, cb = _chars(a), _chars(b)
    if 2 * sum(min(v, cb.get(k, 0)) for k, v in ca.items()) / (la + lb) < MIN:
        return 0.0
    ba, bb = _bigrams(a), _bigrams(b)
    if 2 * sum(min(v, bb.get(k, 0)) for k, v in ba.items()) / (la + lb) < 0.30:
        return 0.0
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def mk(s):
    """Comparison key (never stored)."""
    return R.norm_for_compare(s.replace("`", "").replace("*", ""))


def mk_s(s):
    return mk(R.strip_punct(s))


def s_plain(s):
    return R.strip_punct(s).replace("`", "").replace("'", "").strip()


def deva_key(lines):
    """Normalised Devanagari of several lines (comparison only): no spaces, dandas, digits or other marks."""
    return mk("".join(c for c in R.nfc("".join(lines)) if "\u0901" <= c <= "\u0963"))


def _ratio(a, b):
    if not a or not b:
        return 0.0
    return 1.0 if a == b else SequenceMatcher(None, a, b, autojunk=False).ratio()


def verify_sim(row_lines, unit_lines):
    """Whole-verse similarity -> (similarity, speaker_lines_ignored). If the full texts are below VERIFY, they are
    compared again without 'X uvaca' lines, which sources place differently."""
    full = _ratio(deva_key(row_lines), deva_key(unit_lines))
    if full >= VERIFY:
        return full, False
    body = [[x for x in ls if not SPEAKER_RE.search(x.strip())] or ls for ls in (row_lines, unit_lines)]
    without = _ratio(deva_key(body[0]), deva_key(body[1]))
    return (without, True) if without > full else (full, False)


def half_line_sim(row_lines, unit_lines):
    """Best similarity between any half-line (split at dandas / semicolons) of the two texts."""
    def halves(lines):
        out = [deva_key([h]) for x in lines for h in re.split(r"[।॥|;]+", x) if not SPEAKER_RE.search(h.strip())]
        return [k for k in out if len(k) >= HALF_MIN_LEN]
    b = halves(unit_lines)
    return max((_ratio(x, y) for x in halves(row_lines) for y in b), default=0.0)


def jdump(path, obj, indent=2):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=indent) + "\n", encoding="utf-8")


def align_keys(a, b):
    R.BAND = max(80, abs(len(a) - len(b)) + 40)
    _bi_cache.clear(); _ch_cache.clear()
    return R.align(a, b)


# ---------------------------------------------------------------- inputs
def resolve_key(arg):
    a = arg.lower().strip()
    a = re.sub(r"parva(n)?$", "", a)
    if a.isdigit() and 1 <= int(a) <= 18:
        return PARVANS[int(a) - 1]
    if a in PARVANS:
        return a
    raise SystemExit(f"unknown parvan key {arg!r}")


def find_sarit(parsed, P, report):
    """The SARIT file whose CONTENT is canonical parvan P (xml n 15/16 are swapped)."""
    n_xml = P
    try:
        summ = json.loads((parsed / "sarit_summary.json").read_text(encoding="utf-8"))["parvans"]
        for k, v in summ.items():
            if v.get("parvan_by_content_n") == P:  # key exists only for the swapped parvans
                n_xml = int(k)
    except Exception as e:
        report["problems"].append(f"sarit_summary unreadable ({e}); trying file {P:02d}")
    d = json.loads((parsed / f"sarit_{n_xml:02d}.json").read_text(encoding="utf-8"))
    if d.get("parvan_by_content_n") not in (None, P):  # only files with a content check carry this key
        report["problems"].append(f"sarit_{n_xml:02d}.json content parvan is {d.get('parvan_by_content_n')}, expected {P}")
    report["southern_source"] = {"xml_file": f"sarit_{n_xml:02d}.json", "xml_n": n_xml, "canonical_n": P,
                                 "xml_id": d.get("xml_id"), "title": d.get("title"),
                                 "swap_flag": bool(d.get("swap_flag")),
                                 "swap_note": ("XML parvan numbers 15 and 16 are swapped vs the canonical order; "
                                               "aligned to the CE parvan by content (parvan_by_content_n)"
                                               if n_xml != P else "none"),
                                 "preface": d.get("preface")}
    return d


# ---------------------------------------------------------------- chapter mapping
def map_chapters(ce_adhs, ce_keys_by_adh, ce_kinds_by_adh, SK, SPOS, M, report):
    """Monotone CE adhyaya -> SARIT adhyaya position(s) found by text. Returns ordered groups."""
    G = 6
    post = collections.defaultdict(list)
    for idx, k in enumerate(SK):
        for g in {k[i:i + G] for i in range(max(1, len(k) - G + 1))}:
            post[g].append(idx)

    def hits_for(key):
        grams = {key[i:i + G] for i in range(max(1, len(key) - G + 1))}
        use = [g for g in grams if 0 < len(post.get(g, ())) <= 50]
        if not use:
            return set()
        cnt = collections.Counter()
        for g in use:
            cnt.update(post[g])
        need = min(len(use), max(3, math.ceil(0.3 * len(use))))
        out = set()
        for idx, c in cnt.most_common(8):
            if c >= need and fsim(key, SK[idx]) >= 0.7:
                out.add(SPOS[idx])
        return out

    # evidence: for every CE adhyaya, how many of its lines (all verse lines, else all lines) have a near-copy
    # in each SARIT adhyaya; generic formula lines found in > 3 adhyayas are ignored
    N = len(ce_adhs)
    hist, nlines = [], []
    for ca in ce_adhs:
        keys, kinds = ce_keys_by_adh[ca], ce_kinds_by_adh[ca]
        cand = [k for k, kd in zip(keys, kinds) if kd == "verse" and len(k) >= 8] or [k for k in keys if len(k) >= 8]
        c = collections.Counter()
        for k in cand:
            h = hits_for(k)
            if 0 < len(h) <= 3:
                c.update(h)
        hist.append(c)
        nlines.append(len(cand))
    need = [1 if len(ce_keys_by_adh[ca]) < 5 else 2 for ca in ce_adhs]
    # monotone DP: maximise total hits; CE adhyayas may map to none, SARIT adhyayas may be skipped,
    # several CE adhyayas may share one SARIT adhyaya (non-strict monotone)
    NEG = -1
    g = [[0] * (M + 1) for _ in range(N + 1)]      # g[i][p+1]: best for first i CE with last position <= p
    take = [[None] * M for _ in range(N)]
    for i in range(N):
        for p in range(M):
            w = hist[i].get(p, 0)
            best, how_ = g[i][p + 1], 0                      # CE i unmapped (or mapped earlier than p)
            if w >= need[i] and g[i][p + 1] + w > best:
                best, how_ = g[i][p + 1] + w, 1
            if g[i + 1][p] >= best and p > 0:
                best, how_ = g[i + 1][p], 2                    # carry from p-1
            g[i + 1][p + 1] = best
            take[i][p] = how_
    mapping = [None] * N
    i, p = N, M - 1
    while i > 0 and p >= 0:
        t = take[i - 1][p]
        if t == 2:
            p -= 1
        elif t == 1:
            mapping[i - 1] = p
            i -= 1
        else:
            i -= 1
    # CE adhyayas without evidence: honest 1-1 INFERRED only when the gap between mapped neighbours has exactly
    # as many free southern adhyayas as unmapped CE adhyayas, otherwise CE-only
    inferred = {}
    j = 0
    while j < N:
        if mapping[j] is not None:
            j += 1
            continue
        k = j
        while k < N and mapping[k] is None:
            k += 1
        lo = (mapping[j - 1] + 1) if j > 0 else 0
        hi = mapping[k] if k < N else M
        used = {mapping[x] for x in range(N) if mapping[x] is not None}
        free = [q for q in range(lo, hi) if q not in used]
        if len(free) == k - j and all(not hist[x] for x in range(j, k)):
            for x, q in zip(range(j, k), free):
                inferred[x] = q
        j = k
    groups, claimed = [], set()
    last_g = None
    maplog = {}

    def emit_south_only(upto):
        lo = (max(claimed) + 1) if claimed else 0
        for q in range(lo, upto):
            if q not in claimed:
                groups.append({"ce": [], "south": [q], "how": "southern_only_no_text_match", "hits": 0})
                claimed.add(q)

    for i, ca in enumerate(ce_adhs):
        main = mapping[i] if mapping[i] is not None else inferred.get(i)
        if main is None or (claimed and main < max(claimed) and not (last_g and main in last_g["south"])):
            groups.append({"ce": [ca], "south": [], "how": "ce_only_no_southern_counterpart", "hits": 0})
            maplog[ca] = {"southern_positions": [], "how": "ce_only_no_southern_counterpart"}
            continue
        if mapping[i] is not None:
            nxt = next((mapping[x] for x in range(i + 1, N) if mapping[x] is not None), M)
            thr = max(need[i] + 1, math.ceil(0.2 * max(1, nlines[i])))
            extras = [q for q, n in hist[i].items() if main < q <= main + 6 and q < nxt and n >= thr]
            south = list(range(main, max(extras + [main]) + 1))
            how = f"text_match_{hist[i][main]}_of_{nlines[i]}_lines"
            hits = hist[i][main]
        else:
            south, how, hits = [main], "INFERRED_gap_between_matched_neighbours_no_text_match", 0
            report["problems"].append(f"CE adhyaya {ca}: no text evidence, INFERRED southern position {main}")
        if last_g is not None and last_g["south"] and south[0] == last_g["south"][-1] and last_g["ce"]:
            for q in south:
                if q not in last_g["south"]:
                    last_g["south"].append(q); claimed.add(q)
            last_g["ce"].append(ca)
            last_g["how"] += f"; shared_with_ce_{ca}"
            g_ = last_g
        else:
            emit_south_only(south[0])
            g_ = {"ce": [ca], "south": south, "how": how, "hits": hits}
            groups.append(g_)
            claimed.update(south)
        last_g = g_
        maplog[ca] = {"southern_positions": list(south), "how": how}
    emit_south_only(M)
    report["adhyaya_map"] = maplog
    return groups


# ---------------------------------------------------------------- supplements
PASS_ID = re.compile(r"^(.*)[_=](\d+)$")
REF_RE = re.compile(r"(?<![\w.])(\d{1,2})\.(\d{1,3})\.(\d{1,3})(?![\w.])")


def load_supp(parsed, P):
    p = parsed / f"supp_{P:02d}.json"
    if not p.is_file():
        return None, []
    d = json.loads(p.read_text(encoding="utf-8"))
    ps = collections.OrderedDict()
    for ln in d["lines"]:
        no = ln.get("star_no") if ln["kind"] == "star" else ln.get("app_no")
        suf = ln.get("star_suffix") if ln["kind"] == "star" else ln.get("app_suffix")
        ps.setdefault((ln["kind"], no, suf), []).append(ln)
    out, carry = [], {}
    for (kind, no, suf), lines in ps.items():
        m = PASS_ID.match(lines[0]["id"])
        pid = m.group(1) if m else lines[0]["id"]
        comments = [c for ln in lines for c in ln.get("apparatus_comments", [])]
        ref, how = None, "unplaced"
        for mm in REF_RE.finditer(" ".join(comments)):
            if int(mm.group(1)) == P:
                ref, how = (int(mm.group(2)), int(mm.group(3))), "ref_in_apparatus"
                break
        if ref is None and kind == "star" and carry.get(kind):
            ref, how = carry[kind], "carried_from_previous_star_passage"
        if ref is not None:
            carry[kind] = ref
        out.append({"passage_id": pid, "kind": "star_passage" if kind == "star" else "appendix_1",
                    "apparatus": comments,
                    "lines": [{"id": ln["id"], "text": ln["text"], "uncounted_header_line": ln.get("uncounted_header_line"),
                               "line_no_in_source": ln.get("line_no")} for ln in lines],
                    "ref_adhyaya_verse": list(ref) if ref else None, "placement": how})
    return d, out


# ---------------------------------------------------------------- build
def build_parvan(root, key):
    P = PARVANS.index(key) + 1
    parsed = root / "parsed"
    out_root = root / "unified"
    out = out_root / key
    if out.exists():
        shutil.rmtree(out)
    report = {"parvan": key, "parvan_number": P, "thresholds": {"never_merge_below": MIN, "flag_below": HIGH},
              "problems": [], "low_confidence": [], "unmatched_critical_lines": [], "unmatched_southern_lines": 0}
    smith = json.loads((parsed / f"smith_{P:02d}.json").read_text(encoding="utf-8"))
    sar = find_sarit(parsed, P, report)
    report["critical_source"] = {"file": f"smith_{P:02d}.json", "last_updated": smith.get("last_updated")}
    cel = smith["lines"]
    ce_by_adh = collections.OrderedDict()
    for ln in cel:
        ce_by_adh.setdefault(ln["adhyaya"], []).append(ln)
    ce_adhs = sorted(ce_by_adh)
    sadh = sar["adhyayas"]
    M = len(sadh)
    # flat southern lines
    SFLAT = []  # (pos, unit_idx, line_idx, text)
    units_in = 0
    for pos, a in enumerate(sadh):
        for ui, u in enumerate(a["units"]):
            units_in += 1
            for li, t in enumerate(u["lines"]):
                SFLAT.append((pos, ui, li, t))
    SK = [mk_s(t[3]) for t in SFLAT]
    SPOS = [t[0] for t in SFLAT]
    pos_range = collections.defaultdict(list)
    for gi, t in enumerate(SFLAT):
        pos_range[t[0]].append(gi)
    ce_keys = {a: [mk(l["text"]) for l in ls] for a, ls in ce_by_adh.items()}
    ce_kinds = {a: [l["kind"] for l in ls] for a, ls in ce_by_adh.items()}
    groups = map_chapters(ce_adhs, ce_keys, ce_kinds, SK, SPOS, M, report)

    # -------- per group alignment and doc building
    folders = collections.OrderedDict()   # fk -> meta
    docs = []                             # doc records in creation order
    seqs = collections.Counter()
    ce_doc = {}                           # (adh, verse) -> rec (first)
    sline_doc = {}                        # global southern flat idx -> rec
    sunit_docs = collections.defaultdict(list)  # (pos, ui) -> recs
    totals = collections.Counter()
    sunits_used = set()

    def folder_for(fk):
        if fk not in folders:
            if fk[0] == "ce":
                name, did = f"adhyaya_{fk[1]:03d}", f"{key}-{fk[1]:03d}"
            else:
                n = sadh[fk[1]]["adhyaya"]
                name, did = f"southern_only_adhyaya_{n:03d}", f"{key}-s{n:03d}"
            folders[fk] = {"name": name, "did": did, "docs": [], "meanings": _empty_meanings(),
                           "supplements_unplaced_verse": [], "translation_unit_refs": [],
                           "translations_unplaced_verse": []}
        return folders[fk]

    for g in groups:
        ce_items = [l for a in g["ce"] for l in ce_by_adh[a]]
        s_idx = [gi for p in g["south"] for gi in pos_range[p]]
        g["s_idx"] = s_idx
        a2 = {}
        if ce_items and s_idx:
            a2 = align_keys([mk(l["text"]) for l in ce_items], [SK[gi] for gi in s_idx])
        matched_s = {j for j, _ in a2.values()}
        rows, ptr = [], 0
        for i, l in enumerate(ce_items):
            if i in a2:
                j, sv = a2[i]
                while ptr < j:
                    if ptr not in matched_s:
                        rows.append({"ce": None, "s": s_idx[ptr], "sim": None})
                    ptr += 1
                ptr = max(ptr, j + 1)
                rows.append({"ce": l, "s": s_idx[j], "sim": sv})
            else:
                rows.append({"ce": l, "s": None, "sim": None})
        while ptr < len(s_idx):
            if ptr not in matched_s:
                rows.append({"ce": None, "s": s_idx[ptr], "sim": None})
            ptr += 1
        # group rows into docs
        recs, cur, pending = [], None, []
        first_fk = ("ce", g["ce"][0]) if g["ce"] else None

        def flush_pending(after_rec):
            runs, last = [], None
            for r in pending:
                sk_ = SFLAT[r["s"]][:2]
                if sk_ != last:
                    runs.append([])
                    last = sk_
                runs[-1].append(r)
            for run in runs:
                if after_rec is not None:
                    fk = after_rec["fk"]
                elif first_fk is not None:
                    fk = first_fk
                else:
                    fk = ("s", SFLAT[run[0]["s"]][0])
                recs.append({"cv": None, "rows": run, "fk": fk, "kind": "southern_only",
                             "after": after_rec["cv"] if after_rec is not None else None})
        last_ce_rec = None
        for r in rows:
            if r["ce"] is not None:
                cv = (r["ce"]["adhyaya"], r["ce"]["verse"])
                if pending:
                    if cur is not None and cur["kind"] == "critical" and cur["cv"] == cv:
                        cur["rows"].extend(pending)
                    else:
                        flush_pending(last_ce_rec)
                    pending = []
                if cur is None or cur["cv"] != cv or cur["kind"] != "critical":
                    cur = {"cv": cv, "rows": [], "fk": ("ce", cv[0]), "kind": "critical", "after": None}
                    recs.append(cur)
                    last_ce_rec = cur
                cur["rows"].append(r)
            else:
                pending.append(r)
        if pending:
            flush_pending(last_ce_rec)
        # southern units of this group that have no lines at all -> own docs
        used_units = {SFLAT[r["s"]][:2] for rc in recs for r in rc["rows"] if r["s"] is not None}
        for p in g["south"]:
            for ui, u in enumerate(sadh[p]["units"]):
                if (p, ui) not in used_units and not u["lines"]:
                    fk = first_fk if first_fk else ("s", p)
                    recs.append({"cv": None, "rows": [], "fk": fk, "kind": "southern_only", "after": None,
                                 "empty_unit": (p, ui)})
        for rc in recs:
            fm = folder_for(rc["fk"])
            seqs[rc["fk"]] += 1
            seq = seqs[rc["fk"]]
            rc["seq"], rc["group"] = seq, g
            rc["id"] = f"{fm['did']}-{seq:03d}"
            rc["doc"] = make_doc(rc, key, P, sadh, SFLAT, SK, report, totals, sar)
            fm["docs"].append(rc)
            docs.append(rc)
            if rc["cv"] is not None:
                ce_doc.setdefault(rc["cv"], rc)
            for r in rc["rows"]:
                if r["s"] is not None:
                    sline_doc[r["s"]] = rc
                    sunits_used.add(SFLAT[r["s"]][:2])
                    sunit_docs[SFLAT[r["s"]][:2]].append(rc)
            if rc.get("empty_unit"):
                sunits_used.add(rc["empty_unit"]); sunit_docs[rc["empty_unit"]].append(rc)

    # -------- folder metadata
    group_of_pos, group_of_ce = {}, {}
    for g in groups:
        for p in g["south"]:
            group_of_pos[p] = g
        for a in g["ce"]:
            group_of_ce[a] = g
    for fk, fm in folders.items():
        g = group_of_ce.get(fk[1]) if fk[0] == "ce" else group_of_pos.get(fk[1])
        fm["group"] = g
        fm["southern_chapters"] = [{"position": p, "adhyaya": sadh[p]["adhyaya"], "xml_id": sadh[p].get("xml_id"),
                                    "head": sadh[p].get("head"), "topic": sadh[p].get("topic"),
                                    "footnotes": sadh[p].get("footnotes")} for p in (g["south"] if g else [])]

    # -------- supplements
    sup_raw, passages = load_supp(parsed, P)
    sup_unplaced, sup_place = [], {}
    for ps in passages:
        ent = None
        if ps["ref_adhyaya_verse"]:
            a, v = ps["ref_adhyaya_verse"]
            tgt = ce_doc.get((a, v))
            if tgt:
                tgt["doc"]["supplements"].append(ps)
                sup_place[ps["passage_id"]] = tgt["id"]
                continue
            fk = ("ce", a)
            if fk in folders:
                folders[fk]["supplements_unplaced_verse"].append(ps)
                sup_place[ps["passage_id"]] = f"{folders[fk]['did']} (adhyaya level, verse {v} not in CE)"
                continue
        sup_unplaced.append(ps)
        sup_place[ps["passage_id"]] = "unplaced"
    if sup_raw is not None:
        jdump(out_root / "supplements" / f"{P:02d}.json", {
            "parvan": key, "parvan_number": P, "layer": "supplements (star passages / Appendix I), as printed",
            "header": sup_raw.get("header"), "banners": sup_raw.get("banners"),
            "trailing_comments": sup_raw.get("trailing_comments"), "stats": sup_raw.get("stats"),
            "placement_index": sup_place, "unplaced_passages": sup_unplaced, "licence_note": LICENCE})

    # -------- translations
    trans_in, trans_ids_unplaced = attach_translations(parsed, P, key, sadh, SFLAT, SK, pos_range, groups, group_of_pos,
                                                  group_of_ce, ce_doc, sline_doc, folders, out, report)

    # -------- Gita Press Hindi (optional: nothing happens without parsed/gitapress_hi_vol<N>.json)
    hindi_ok = load_sibling("gitapress_hi_attach").attach(parsed, P, docs, folders, report, mk_s, SPEAKER_RE)

    # -------- write
    for fk, fm in folders.items():
        d = out / fm["name"]
        for rc in fm["docs"]:
            jdump(d / f"verse_{rc['seq']:03d}.json", rc["doc"])
        g = fm.get("group")
        jdump(d / "_adhyaya.json", {
            "parvan": key, "id": fm["did"], "kind": "critical" if fk[0] == "ce" else "southern_only",
            "critical_adhyaya": fk[1] if fk[0] == "ce" else None,
            "southern_chapters": fm["southern_chapters"],
            "mapping": {"how": g["how"] if g else None, "inferred": bool(g and g["how"].startswith("INFERRED")),
                        "critical_adhyayas_in_group": g["ce"] if g else [], "southern_positions": g["south"] if g else []},
            "docs": [rc["id"] for rc in fm["docs"]],
            "meanings": fm["meanings"], "translation_unit_refs": fm["translation_unit_refs"],
            "translations_unplaced_verse": fm["translations_unplaced_verse"],
            "supplements_unplaced_verse": fm["supplements_unplaced_verse"],
            "counts": {"docs": len(fm["docs"])}, "review_status": "unreviewed", "licence_note": LICENCE})

    # -------- audit
    ce_out_ids = collections.Counter()
    s_out = 0
    for rc in docs:
        cs = rc["doc"]["text"]["critical_smith"]
        if cs:
            ce_out_ids.update(cs["smith_ids"])
        ss = rc["doc"]["text"]["southern_sarit"]
        if ss:
            s_out += len(ss["lines"])
    ce_in_ids = collections.Counter(l["id"] for l in cel)
    sup_in_lines = sum(len(p["lines"]) for p in passages)
    sup_out_lines = (sum(len(s["lines"]) for rc in docs for s in rc["doc"]["supplements"])
                     + sum(len(s["lines"]) for fm in folders.values() for s in fm["supplements_unplaced_verse"])
                     + sum(len(s["lines"]) for s in sup_unplaced))
    sup_out = (sum(len(rc["doc"]["supplements"]) for rc in docs)
               + sum(len(fm["supplements_unplaced_verse"]) for fm in folders.values()) + len(sup_unplaced))
    audit = {"ce_lines_in": len(cel), "ce_lines_out": sum(ce_out_ids.values()),
             "ce_ids_identical": ce_in_ids == ce_out_ids,
             "southern_lines_in": len(SFLAT), "southern_lines_out": s_out,
             "southern_units_in": units_in, "southern_units_out": len(sunits_used),
             "supplement_passages_in": len(passages), "supplement_passages_out": sup_out,
             "supplement_lines_in": sup_in_lines, "supplement_lines_out": sup_out_lines,
             "translation_units_in": trans_in, "translation_units_out": len(trans_ids_out_total(docs, folders, trans_ids_unplaced))}
    ok = (audit["ce_lines_in"] == audit["ce_lines_out"] and audit["ce_ids_identical"]
          and audit["southern_lines_in"] == audit["southern_lines_out"]
          and audit["southern_units_in"] == audit["southern_units_out"]
          and audit["supplement_passages_in"] == audit["supplement_passages_out"]
          and audit["supplement_lines_in"] == audit["supplement_lines_out"]
          and audit["translation_units_in"] == audit["translation_units_out"] and hindi_ok)
    report["completeness_audit"] = audit
    report["completeness_ok"] = bool(ok)
    inferred = sum(1 for g in groups if g["how"].startswith("INFERRED"))
    report["totals"] = {
        "docs": len(docs), "critical_docs": sum(1 for r in docs if r["kind"] == "critical"),
        "southern_only_docs": sum(1 for r in docs if r["kind"] == "southern_only"),
        "folders": len(folders), "rows": totals["rows"], "rows_with_all_sources": totals["rows_both"],
        "rows_critical_only": totals["rows_ce_only"], "rows_southern_only": totals["rows_s_only"],
        "low_confidence_rows": totals["low"], "unmatched_critical_lines": len(report["unmatched_critical_lines"]),
        "ce_adhyayas": len(ce_adhs), "southern_adhyayas": M,
        "inferred_adhyaya_mappings": inferred,
        "ce_only_adhyayas": sum(1 for g in groups if g["ce"] and not g["south"]),
        "southern_only_adhyayas": sum(1 for g in groups if not g["ce"]),
        "supplement_passages_unplaced": len(sup_unplaced), "completeness_ok": bool(ok)}
    report["groups"] = [{"critical": g["ce"], "southern_positions": g["south"],
                         "southern_adhyayas": [sadh[p]["adhyaya"] for p in g["south"]], "how": g["how"]} for g in groups]
    jdump(out / "_report.json", report)
    print(json.dumps({"parvan": key, "totals": report["totals"], "audit": audit,
                      "problems": report["problems"][:8]}, ensure_ascii=False, indent=2))
    return report


def trans_ids_out_total(docs, folders, extra):
    ids = set(extra)
    for rc in docs:
        ids.update(r["unit_id"] for r in rc["doc"]["meanings"]["translation_unit_refs"])
    for fm in folders.values():
        ids.update(r["unit_id"] for r in fm["translation_unit_refs"])
    return ids


def _empty_meanings():
    return {"english_translation": None, "hindi_translation": None, "english_word_by_word": None,
            "hindi_word_by_word": None, "word_meanings": None, "translation_unit_refs": []}


def punctuate(lines, kinds):
    vl = [l for l, k in zip(lines, kinds) if k == "verse"]
    if not vl:
        return None, "n/a (prose or speaker lines only)"
    if any(";" in l for l in vl):
        return None, "not generated (semicolon pada split, tristubh or longer metre)"
    if len(vl) == 2:
        return f"{vl[0]} ।\n{vl[1]} ॥", "derived (clean 2-line anushtubh; speaker/prose lines excluded)"
    return None, f"not generated ({len(vl)} verse lines)"


def make_doc(rc, key, P, sadh, SFLAT, SK, report, totals, sar):
    rows_out, ce_lines, ce_ids, ce_kinds, ce_ps = [], [], [], [], []
    s_lines, s_units, flags = [], collections.OrderedDict(), []
    for r in rc["rows"]:
        ce, gi = r["ce"], r["s"]
        st = SFLAT[gi][3] if gi is not None else None
        sims, conf, diffs = {}, "n/a", {}
        if ce is not None:
            ce_lines.append(ce["text"]); ce_ids.append(ce["id"]); ce_kinds.append(ce["kind"])
            if ";" in ce["text"]:
                ce_ps.append({"line_index": len(ce_lines) - 1, "padas": ce.get("pada_split") or ce["text"].split(";")})
        if gi is not None:
            s_lines.append(st)
            pos, ui = SFLAT[gi][:2]
            s_units.setdefault((pos, ui), 0)
            s_units[(pos, ui)] += 1
        if ce is not None and gi is not None:
            sims = {"critical_southern": r["sim"]}
            conf = "high" if r["sim"] >= HIGH else "LOW"
            diffs = {"critical_vs_southern": R.word_diffs(ce["text"], s_plain(st))}
            totals["rows_both"] += 1
            if conf == "LOW":
                totals["low"] += 1
                report["low_confidence"].append({"id": rc.get("id"), "similarity": r["sim"], "critical": ce["text"],
                                                 "southern": st})
        elif ce is not None:
            totals["rows_ce_only"] += 1
            if rc["group"]["south"]:
                report["unmatched_critical_lines"].append({"critical_id": ce["id"], "text": ce["text"]})
        else:
            totals["rows_s_only"] += 1
            report["unmatched_southern_lines"] += 1
        totals["rows"] += 1
        rows_out.append({"critical": ce["text"] if ce else None, "critical_id": ce["id"] if ce else None,
                         "critical_kind": ce["kind"] if ce else None, "southern": st,
                         "southern_unit": sadh[SFLAT[gi][0]]["units"][SFLAT[gi][1]].get("xml_id") if gi is not None else None,
                         "similarity": sims, "confidence": conf, "word_diffs": diffs})
    g = rc["group"]
    if rc.get("empty_unit"):
        s_units.setdefault(rc["empty_unit"], 0)
        flags.append("southern_unit_without_lines")
    if rc["kind"] == "southern_only":
        flags.append("southern_only_no_critical_counterpart")
    elif not g["south"]:
        flags.append("critical_adhyaya_without_southern_counterpart")
    else:
        if any(x["critical"] and not x["southern"] for x in rows_out):
            flags.append("critical_line_without_southern_match")
        if any(x["southern"] and not x["critical"] for x in rows_out):
            flags.append("southern_line_without_critical_match")
    if any(x["confidence"] == "LOW" for x in rows_out):
        flags.append("low_confidence_alignment")
    if g["how"].startswith("INFERRED"):
        flags.append("adhyaya_mapping_inferred")
    if rc["cv"] is not None and rc["cv"][1] == 0:
        flags.append("invocation_verse_000")
    if sar.get("swap_flag") and g["south"]:
        flags.append("southern_xml_parvan_number_swapped_aligned_by_content")
    units_o = []
    for (pos, ui), n in s_units.items():
        u = sadh[pos]["units"][ui]
        units_o.append({"southern_adhyaya": sadh[pos]["adhyaya"], "xml_id": u.get("xml_id"), "kind": u.get("kind"),
                        "verse": u.get("verse"), "verse_label_printed": u.get("verse_label_printed"),
                        "type": u.get("type"), "p_rend": u.get("p_rend"), "line_rend": u.get("line_rend"),
                        "pada_segments": u.get("pada_segments"),
                        "variants_or_parenthesised": u.get("variants_or_parenthesised"), "notes": u.get("notes"),
                        "unit_line_count": len(u["lines"]), "lines_in_this_doc": n,
                        "spans_beyond_this_doc": len(u["lines"]) > n})
    if any(x["spans_beyond_this_doc"] for x in units_o):
        flags.append("southern_unit_spans_multiple_docs")
    pun, pstat = punctuate(ce_lines, ce_kinds) if ce_lines else (None, "n/a")
    cs = None
    if ce_lines:
        cs = {"source": SRC_CE, "smith_ids": ce_ids, "kinds": ce_kinds, "lines": ce_lines, "pada_split": ce_ps or None,
              "punctuated_derived": pun, "punctuation": pstat}
    ss = None
    if s_lines or units_o:
        ss = {"source": SRC_SA, "lines": s_lines, "xml_ids": [u["xml_id"] for u in units_o], "units": units_o}
    cv = rc["cv"]
    sa_nums = sorted({sadh[p]["adhyaya"] for (p, _) in s_units})
    refs = {"critical": {"parvan": P, "adhyaya": cv[0], "verse": cv[1]} if cv else None,
            "southern": {"parvan_xml_n": sar.get("parvan_n_xml"), "adhyaya": sa_nums,
                         "xml_ids": [u["xml_id"] for u in units_o],
                         "verses": [u["verse"] for u in units_o]} if units_o else None}
    if rc["kind"] == "southern_only":
        refs["follows_critical"] = {"adhyaya": rc["after"][0], "verse": rc["after"][1]} if rc["after"] else None
    fk = rc["fk"]
    return {"id": rc["id"], "epic": "mahabharata",
            "parvan": {"number": P, "key": key, "name_en": NAMES[P - 1]},
            "adhyaya": fk[1] if fk[0] == "ce" else None, "seq_in_adhyaya": rc["seq"], "refs": refs,
            "kind": rc["kind"], "text": {"critical_smith": cs, "southern_sarit": ss}, "alignment": rows_out,
            "meanings": _empty_meanings(), "supplements": [], "flags": flags, "review_status": "unreviewed",
            "licence_note": LICENCE}


# ---------------------------------------------------------------- translations (optional plug-in)
def attach_translations(parsed, P, key, sadh, SFLAT, SK, pos_range, groups, group_of_pos, group_of_ce, ce_doc,
                        sline_doc, folders, out, report):
    """Loads parsed/trans_<name>_<NN>.json if present. Unit format:
    {"adhyaya","verse"|null,"granularity":"verse|section","sanskrit_lines"|null,"english"|null,"hindi"|null,
     "word_meanings"|null,"ref","rights"}; file header: {"source","parvan","numbering":"vulgate|ce|unknown"}.
    CE-numbered files (numbering "ce"; trans_els_* always, whatever their header says):
      - a critical row gets a unit only at its own CE (adhyaya, verse) AND with verify_sim >= VERIFY;
      - a southern-only row gets it only if the unit's lines align to it AND verify_sim >= VERIFY on its own text.
    Other files (vulgate/unknown numbering):
      - units are aligned to the southern lines of their chapter by text (similarity >= MIN per line);
      - a unit with no aligned line may use its (adhyaya, verse) number on SARIT only to propose a row, which is
        accepted only if one half-line has similarity >= HIGH. A number alone never attaches.
    Every attached item records source, method (= match) and similarity. Section/chapter-level units and units
    that cannot be placed at verse level go to the chapter meta; units whose chapter cannot be resolved go to
    <key>/_unplaced_translations.json. Returns (units read, ids written to _unplaced_translations.json)."""
    files = sorted(p for p in parsed.glob("trans_*.json") if re.match(rf"^trans_.+_{P:02d}\.json$", p.name))
    pos_of_num = {}
    for p, a in enumerate(sadh):
        pos_of_num.setdefault(a["adhyaya"], p)
    total, unplaced = 0, []
    counts = collections.Counter()
    report["translation_files"] = [p.name for p in files]

    def chapter_folders(group):
        if group is None:
            return None
        fk = ("ce", group["ce"][0]) if group["ce"] else ("s", group["south"][0])
        return folders.get(fk)

    def add(target_meanings, refs_list, unit, uid, fileinfo, match, spans, similarity):
        base = {"unit_id": uid, "source": fileinfo["source"], "ref": unit.get("ref"), "rights": unit.get("rights"),
                "granularity": unit.get("granularity"), "numbering": fileinfo["numbering"], "match": match,
                "method": match, "similarity": None if similarity is None else round(similarity, 4),
                "spans_beyond_this_verse": spans}
        if fileinfo["machine"]:
            base.update(origin="machine", provenance=MACHINE_PROVENANCE, review_status="unreviewed")
        counts[f"{fileinfo['source']} | {match}"] += 1
        for fld, mk_ in (("english", "english_translation"), ("hindi", "hindi_translation")):
            if unit.get(fld):
                target_meanings[mk_] = (target_meanings[mk_] or []) + [{**base, "text": unit[fld]}]
        if unit.get("word_meanings"):
            target_meanings["word_meanings"] = (target_meanings["word_meanings"] or []) + [{**base, "words": unit["word_meanings"]}]
        refs_list.append(base)

    for fp in files:
        try:
            tf = json.loads(fp.read_text(encoding="utf-8"))
        except Exception as e:
            report["problems"].append(f"{fp.name}: unreadable ({e})")
            continue
        els = fp.name.startswith("trans_els_")  # older parsed files wrongly say "vulgate"
        info = {"source": tf.get("source") or fp.stem, "numbering": "ce" if els else tf.get("numbering", "unknown"),
                "machine": els}
        strict = info["numbering"] == "ce"
        units = tf.get("units", [])
        # resolve chapter group per unit
        by_group = collections.defaultdict(list)
        for ui, u in enumerate(units):
            total += 1
            uid = f"{fp.stem}#{ui}"
            u["_uid"] = uid
            a = u.get("adhyaya")
            g = None
            if a is not None:
                if strict:
                    g = group_of_ce.get(a)
                else:
                    g = group_of_pos.get(pos_of_num.get(a, -1))
            if g is None:
                unplaced.append({**{k: v for k, v in u.items() if k != "_uid"}, "unit_id": uid, "file": fp.name,
                                 "why": "adhyaya not found in this build"})
                continue
            by_group[id(g)].append((g, u))
        for items in by_group.values():
            g = items[0][0]
            fm = chapter_folders(g)
            s_idx = g.get("s_idx", [])
            # align all sanskrit lines of the chapter's verse-level units at once
            tl, owner = [], []
            for g_, u in items:
                if u.get("granularity") != "section" and u.get("verse") is not None and u.get("sanskrit_lines"):
                    for l in u["sanskrit_lines"]:
                        k = mk_s(l)
                        if k:
                            tl.append(k); owner.append(u["_uid"])
            matched = collections.defaultdict(dict)  # unit id -> {southern line index: similarity}
            if tl and s_idx:
                a2 = align_keys(tl, [SK[gi] for gi in s_idx])
                for i, (j, sv) in a2.items():
                    matched[owner[i]][s_idx[j]] = max(sv, matched[owner[i]].get(s_idx[j], 0.0))
            for g_, u in items:
                uid = u["_uid"]
                verse_level = u.get("granularity") != "section" and u.get("verse") is not None
                found, tried = [], None  # found: (rec, method, similarity)
                if verse_level:
                    aligned = {}
                    for gi in sorted(matched.get(uid, ())):
                        if gi in sline_doc:
                            rc = sline_doc[gi]
                            sv = max(matched[uid][gi], aligned.get(id(rc), (None, 0.0))[1])
                            aligned[id(rc)] = (rc, sv)
                    us = u.get("sanskrit_lines") or []
                    if strict:
                        r_ = ce_doc.get((u["adhyaya"], u["verse"]))
                        if r_ and us:
                            tried, ign = verify_sim(r_["doc"]["text"]["critical_smith"]["lines"], us)
                            if tried >= VERIFY:
                                found.append((r_, "ce_number_verified" + ("_speaker_lines_ignored" if ign else ""),
                                              tried))
                        for rc, _ in aligned.values():
                            if rc["kind"] != "southern_only" or not us:
                                continue
                            sv, ign = verify_sim(rc["doc"]["text"]["southern_sarit"]["lines"], us)
                            if sv >= VERIFY:
                                found.append((rc, "southern_text_verified" + ("_speaker_lines_ignored" if ign else ""),
                                              sv))
                    elif aligned:
                        found = [(rc, "sanskrit_line_alignment", sv) for rc, sv in aligned.values()]
                    elif us:
                        cands = {}
                        for p in g_["south"]:
                            if sadh[p]["adhyaya"] != u["adhyaya"]:
                                continue
                            for ui2, su in enumerate(sadh[p]["units"]):
                                if su.get("verse") == u["verse"]:
                                    gi0 = next((gi for gi in pos_range[p] if SFLAT[gi][1] == ui2), None)
                                    if gi0 is not None and gi0 in sline_doc:
                                        cands[id(sline_doc[gi0])] = sline_doc[gi0]
                        for rc in cands.values():
                            sv = max(half_line_sim(t["lines"], us) for t in rc["doc"]["text"].values() if t)
                            if sv >= HIGH:
                                found.append((rc, "adhyaya_verse_number_text_verified", sv))
                ufm = folders.get(("ce", u["adhyaya"])) if strict else fm
                if found:
                    for rc, how, sv in found:
                        add(rc["doc"]["meanings"], rc["doc"]["meanings"]["translation_unit_refs"], u, uid, info, how,
                            len(found) > 1, sv)
                        if len(found) > 1 and "translation_unit_spans_multiple_docs" not in rc["doc"]["flags"]:
                            rc["doc"]["flags"].append("translation_unit_spans_multiple_docs")
                elif ufm is not None:
                    add(ufm["meanings"], ufm["translation_unit_refs"], u, uid, info,
                        "chapter_level" if not verse_level else "verse_unplaced_attached_to_chapter", False, tried)
                    if verse_level:
                        ufm["translations_unplaced_verse"].append(uid)
                else:
                    unplaced.append({**{k: v for k, v in u.items() if k != "_uid"}, "unit_id": uid, "file": fp.name,
                                     "why": "no chapter folder"})
    if unplaced:
        jdump(out / "_unplaced_translations.json", {"units": unplaced})
    report["translation_attachment"] = dict(sorted(counts.items()))
    return total, {u["unit_id"] for u in unplaced}


# ---------------------------------------------------------------- Harivamsha
def load_hv_meanings(parsed):
    """parsed/hv_meanings.json = {"verses": {verse_id: {meanings keys}}, "adhyayas": {"N": {meanings keys}}},
    or None when absent. Verse entries are merged into that unit's "meanings"; adhyaya entries (main text only) are
    written as <parvan>/adhyaya_NNN/_adhyaya.json (epics_import copies their "meanings" into the sarga data)."""
    p = parsed / "hv_meanings.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None


def hv_unlabelled(meanings):
    """Keys ("<verses|adhyayas>/<key>/<meaning key>") holding an item the reader could not show with its text,
    source, licence and unreviewed labels. Reported only; nothing is filled in or changed."""
    bad = set()
    for level in ("verses", "adhyayas"):
        for k, entry in meanings.get(level, {}).items():
            for mk_, items in entry.items():
                if not isinstance(items, list) or not items or not all(
                        isinstance(i, dict) and all(i.get(f) for f in ("text", "source", "licence_note"))
                        and i.get("review_status") == "unreviewed" for i in items):
                    bad.add(f"{level}/{k}/{mk_}")
    return sorted(bad)


def build_hv(root):
    parsed = root / "parsed"
    out = root / "unified" / "harivamsha"
    if out.exists():
        shutil.rmtree(out)
    report = {"layer": "harivamsha", "units_in": 0, "units_out": 0, "lines_in": 0, "lines_out": 0, "per_dir": {},
              "note": "Devanagari is machine-transliterated from GRETIL IAST (not an original Devanagari text); "
                      "no alignment is attempted"}
    for fn in ("hv_unparsed.txt",):
        p = parsed / fn
        if p.is_file():
            report["unparsed_notes"] = p.read_text(encoding="utf-8").splitlines()
    meanings = load_hv_meanings(parsed)
    used_verses, adhyaya_dirs = set(), {}
    seqs = collections.Counter()
    for part, fname in (("main", "hv_main.json"), ("appendix_1", "hv_app1.json")):
        p = parsed / fname
        if not p.is_file():
            continue
        units = json.loads(p.read_text(encoding="utf-8"))
        for ui, u in enumerate(units):
            report["units_in"] += 1
            report["lines_in"] += len(u["lines_devanagari"])
            if part == "appendix_1":
                pv = "appendix_1"
            elif u.get("parvan_hv") is not None:
                pv = f"parvan_{u['parvan_hv']}"
            else:
                pv = "front" if u.get("adhyaya") == 0 else "unplaced"
            ad = f"adhyaya_{u['adhyaya']:03d}" if u.get("adhyaya") is not None else "adhyaya_none"
            dk = f"{pv}/{ad}"
            seqs[dk] += 1
            doc = {"id": u.get("id") or f"hv-{part}-unit{ui:05d}",
                   "id_is_source_id": u.get("id") is not None, "layer": "harivamsha", "part": part,
                   "parvan_hv": u.get("parvan_hv"), "adhyaya": u.get("adhyaya"), "verse": u.get("verse"),
                   "kind": u["kind"], "seq_in_dir": seqs[dk], "source_index": ui,
                   "text": {"devanagari_machine_transliterated": u["lines_devanagari"],
                            "padas_devanagari": u.get("padas_devanagari"), "iast_original": u.get("padas_iast"),
                            "raw_source": u.get("raw")},
                   "machine_transliterated": True, "devanagari_origin": u.get("devanagari_origin"),
                   "markers": u.get("markers"), "anchor_verse": u.get("anchor_verse"), "position": u.get("position"),
                   "star": {k: u.get(k) for k in ("star_number_synthetic", "section", "star_passage", "star_line")
                            if u.get(k) is not None} or None,
                   "id_flags": {k: u.get(k) for k in ("id_suspect", "id_repaired", "id_source") if k in u} or None,
                   "source_lines": [u.get("line_start"), u.get("line_end")],
                   "review_status": "unreviewed", "licence_note": LICENCE_HV}
            if meanings is not None:
                add_m = meanings.get("verses", {}).get(doc["id"])
                if add_m and doc["id"] not in used_verses:
                    doc["meanings"] = {**(doc.get("meanings") or {}), **add_m}
                    used_verses.add(doc["id"])
                if part == "main" and u.get("adhyaya") is not None:
                    adhyaya_dirs.setdefault(str(u["adhyaya"]), dk)
            jdump(out / pv / ad / f"unit_{seqs[dk]:04d}.json", doc)
            report["units_out"] += 1
            report["lines_out"] += len(doc["text"]["devanagari_machine_transliterated"])
            report["per_dir"][dk] = seqs[dk]
    report["completeness_ok"] = report["units_in"] == report["units_out"] and report["lines_in"] == report["lines_out"]
    if meanings is not None:
        ad_in = meanings.get("adhyayas", {})
        for num, m_ in ad_in.items():
            if num in adhyaya_dirs:
                jdump(out / adhyaya_dirs[num] / "_adhyaya.json",
                      {"layer": "harivamsha", "adhyaya": int(num), "meanings": m_, "review_status": "unreviewed",
                       "licence_note": LICENCE_HV})
        report["hv_meanings"] = {
            "verse_entries_in": len(meanings.get("verses", {})), "verse_entries_merged": len(used_verses),
            "verse_ids_not_found": sorted(set(meanings.get("verses", {})) - used_verses),
            "adhyaya_entries_in": len(ad_in), "adhyaya_entries_written": len(set(ad_in) & set(adhyaya_dirs)),
            "adhyayas_not_found": sorted(set(ad_in) - set(adhyaya_dirs)),
            "entries_missing_labels": hv_unlabelled(meanings)}
        if report["hv_meanings"]["verse_ids_not_found"] or report["hv_meanings"]["adhyayas_not_found"]:
            report["completeness_ok"] = False
    jdump(out / "_report.json", report)
    print(json.dumps({"harivamsha": {k: report[k] for k in ("units_in", "units_out", "lines_in", "lines_out",
                                                            "completeness_ok")}}, indent=2))


def main():
    global R
    root = Path(sys.argv[1]).resolve()
    arg = sys.argv[2]
    R = load_ram(root)
    R.sim = fsim  # faster drop-in used inside R.align
    if arg == "harivamsha":
        build_hv(root)
        return
    keys = PARVANS if arg == "all" else [resolve_key(arg)]
    for k in keys:
        build_parvan(root, k)
    if arg == "all":
        build_hv(root)


if __name__ == "__main__":
    main()
