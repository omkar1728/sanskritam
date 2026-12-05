#!/usr/bin/env python3
"""Merge the three Ramayana sources into one JSON file per verse (pilot: Bala Kanda).

Usage: python3 -I build_unified.py <ramayan_dir> <kanda_key>
  kanda_key: baala ayodhya aranya kishkindha sundara yuddha uttara
  (a vulgate source dir that is absent/empty is treated as absent: critical-only output)

Sources (raw files in <ramayan_dir>/raw):
  smith  Baroda critical edition, Devanagari only (bombay.indology.info)
  net    valmikiramayan.net: Devanagari + English word-for-word + English translation
  in     valmikiramayan.in:  Devanagari + Hindi translation + Hindi word table

Verse numbers/boundaries differ between sources, so sources are aligned per sarga at half-verse
(line) level by text similarity. Every alignment row carries its similarity score; rows below
HIGH are flagged for human review, rows below MIN are never merged.
"""
import collections
import html
import json
import re
import sys
import unicodedata
from html.parser import HTMLParser
from pathlib import Path

KANDAS = {
    "baala": dict(number=1, name_sa="बालकाण्ड", name_en="Bala Kanda", smith="Ram01.txt", sargas=77),
    "ayodhya": dict(number=2, name_sa="अयोध्याकाण्ड", name_en="Ayodhya Kanda", smith="Ram02.txt", sargas=119),
    "aranya": dict(number=3, name_sa="अरण्यकाण्ड", name_en="Aranya Kanda", smith="Ram03.txt", sargas=75),
    "kishkindha": dict(number=4, name_sa="किष्किन्धाकाण्ड", name_en="Kishkindha Kanda", smith="Ram04.txt", sargas=67),
    "sundara": dict(number=5, name_sa="सुन्दरकाण्ड", name_en="Sundara Kanda", smith="Ram05.txt", sargas=68),
    "yuddha": dict(number=6, name_sa="युद्धकाण्ड", name_en="Yuddha Kanda", smith="Ram06.txt", sargas=128),
    "uttara": dict(number=7, name_sa="उत्तरकाण्ड", name_en="Uttara Kanda", smith="Ram07.txt", sargas=0),
}
DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


# ---------------------------------------------------------------- helpers
def nfc(s):
    return unicodedata.normalize("NFC", s)


def clean(s):
    return re.sub(r"\s+", " ", nfc(html.unescape(s))).strip()


NASAL = {"क": "ङ", "ख": "ङ", "ग": "ङ", "घ": "ङ", "च": "ञ", "छ": "ञ", "ज": "ञ", "झ": "ञ",
         "ट": "ण", "ठ": "ण", "ड": "ण", "ढ": "ण", "त": "न", "थ": "न", "द": "न", "ध": "न",
         "प": "म", "फ": "म", "ब": "म", "भ": "म"}


def norm_for_compare(s):
    """Comparison key only (never stored as text): drops punctuation, spaces, verse numbers, leading
    om, and treats anusvara before a varga consonant as the matching nasal + virama."""
    s = nfc(s)
    s = re.sub(r"[|।॥\d०-९\.\-–,;:'’\"“”()\[\]]", "", s)
    s = s.replace("ऽ", "").replace("‌", "").replace("‍", "")
    s = re.sub(r"\s+", "", s)
    s = re.sub(r"^ॐ", "", s)
    # orthographic variants of the same sound: anusvara <-> homorganic nasal + virama, final म् <-> ं
    s = re.sub("[ङञणनम]्(?=[क-ह])", "ं", s)
    s = re.sub("म्$", "ं", s)
    s = s.replace("ँ", "ं").replace("ऩ", "न").replace("ऱ", "र").replace("ळ", "ल")
    return s


HINDI_FUNC = {"है", "हैं", "के", "का", "की", "को", "में", "से", "और", "कि", "था", "थे", "ने", "यह", "वह", "जो", "पर", "भी", "तो", "कर"}
TRUST_SIM = 0.70
_VNUM = re.compile(r"[।॥|]{1,2}\s*[0-9०-९]+\s*[।॥|]{1,2}")
_TRAIL = re.compile(r"[।॥|]{1,2}\s*[0-9०-९]+\s*[।॥|]{1,2}\s*$")
_OKCH = re.compile(r"[\u0900-\u097F\s.,;:'\"()\-–?‘’“”\u200c\u200d]")


def sharma_trust(lines, ref_lines):
    """Trust gate for Sharma OCR lines. Returns (trust, match_sim, reason). Text is never altered."""
    if not lines:
        return None
    reasons = []
    msim = None
    if ref_lines:
        rk = [norm_for_compare(x) for x in ref_lines]
        best = []
        for ln in lines:
            k_ = norm_for_compare(ln)
            best.append(max((SequenceMatcher(None, k_, r_, autojunk=False).ratio() for r_ in rk if r_ or k_), default=0.0))
        msim = round(sum(best) / len(best), 3)
        if msim < TRUST_SIM:
            reasons.append(f"low_sim_{msim}")
        if abs(len(lines) - len(ref_lines)) > 1:
            reasons.append("line_count_vs_reference")
    else:
        if len(lines) not in (2, 4):
            reasons.append("line_count_not_2_or_4")
    for ln in lines:
        toks = set(re.findall(r"[\u0900-\u0963\u0966-\u097F]+", ln))
        if toks & HINDI_FUNC:
            reasons.append("hindi_words"); break
    for ln in lines:
        if _VNUM.search(_TRAIL.sub("", ln, count=1)) or (not ref_lines and re.search(r"[0-9]", ln)):
            reasons.append("embedded_verse_number"); break
    if not ref_lines:
        for ln in lines:
            ch = [c for c in ln if not c.isspace()]
            dev = sum(1 for c in ch if "\u0900" <= c <= "\u097F")
            if not ch or dev / len(ch) < 0.85:
                reasons.append("low_devanagari_ratio"); break
        if any(_OKCH.sub("", ln) for ln in lines):
            reasons.append("ocr_junk_chars")
    return ("quarantined" if reasons else "ok"), msim, ",".join(dict.fromkeys(reasons)) or "clean"


def itrans_to_dev(text):
    """Machine conversion of the net site's roman words. Marked machine_converted in the output."""
    from indic_transliteration import sanscript
    t = text.replace("~", "~")  # site uses j~naH for ज्ञ (valid ITRANS)
    t = re.sub(r"\bCha", "chha", t)
    return sanscript.transliterate(t, sanscript.ITRANS, sanscript.DEVANAGARI)


# ---------------------------------------------------------------- smith
def parse_smith(path):
    out = {}
    for line in path.read_text(encoding="utf-8").replace("\r", "").split("\n"):
        if not line or line.startswith("%"):
            continue
        m = re.match(r"^(\d)(\d{3})(\d{3})([a-z]) (.+)$", line)
        if not m:
            raise ValueError(f"smith: unparsable line {line!r}")
        _, sg, vs, pada, txt = m.groups()
        out.setdefault((int(sg), int(vs)), []).append((pada, nfc(txt.strip())))
    return out


def parse_smith_notes(path):
    """Parse the 'Notes on the electronic text' section of Ram00.txt into structured records."""
    lines = path.read_text(encoding="utf-8").replace("\r", "").split("\n")
    start = None
    for i, l in enumerate(lines[:-1]):
        if l.strip() == "Notes on the electronic text" and lines[i + 1].startswith("~"):
            start = i + 2
    if start is None:
        return []
    blocks, cur = [], []
    for l in lines[start:]:
        if not l.strip():
            if cur:
                blocks.append(cur)
            cur = []
        else:
            cur.append(l)
    if cur:
        blocks.append(cur)
    notes = []
    for b in blocks:
        ids = [m.group(1) for l in b if (m := re.match(r"^(\d{7}[a-z])\s", l))]
        if not ids:
            continue
        comment, stars, star = [], [], None
        for l in b:
            if re.match(r"^\d{7}[a-z]\s", l) or not l.startswith(" "):
                continue
            t = nfc(l.strip())
            m = re.search(r"Star passage (\S+) reads:\s*$", t)
            if m:
                comment.append(t)
                star = {"label": m.group(1), "lines": []}
                stars.append(star)
            elif star is not None:
                star["lines"].append(t)
            else:
                comment.append(t)
        notes.append({"smith_ids": ids, "comment": "\n".join(comment), "star_passages": stars})
    return notes


# ---------------------------------------------------------------- net
def parse_net_sarga(path, sarga):
    t = path.read_text(encoding="utf-8", errors="replace")
    title = re.search(r"<title>(.*?)</title>", t, re.S)
    intro_m = re.search(r"Introduction</?[^>]*>(.*?)(?=<p\s+class=\"verloc\">)", t, re.S)
    intro = clean(re.sub(r"<[^>]+>", " ", intro_m.group(1))) if intro_m else None
    groups = list(re.finditer(r'(?:<a\s+name\s*=\s*"Verse\d+"[^>]*>\s*</a>\s*)+', t))
    verses, skipped, page_kandas = {}, [], set()
    if not groups:  # some pages have no Verse anchors: one group per Sanskrit paragraph
        class _G:
            def __init__(self, m, n):
                self._m, self._n = m, n
            def start(self):
                return self._m.start()
            def group(self, _=0):
                return f'<a name="Verse{self._n}"></a>'
        groups = [_G(m, n + 1) for n, m in enumerate(re.finditer(r'<p\s+class="SanSloka">', t))]
    for gi, g in enumerate(groups):
        end = groups[gi + 1].start() if gi + 1 < len(groups) else len(t)
        part = t[g.start():end]
        anchors = [int(x) for x in re.findall(r'name\s*=\s*"Verse(\d+)"', g.group(0))]
        anchor = anchors[0]
        slokas = re.findall(r'<p\s+class="(?:SanSloka|ItrSloka)">(.*?)</p>', part, re.S)
        dev = next((s for s in slokas if "audio" not in s and re.search(r"[\u0900-\u097F]", s)), None)
        if dev is None:
            skipped.append(anchor)
            continue
        dev_txt = re.sub(r"<br\s*/?>", "\n", dev)
        dev_txt = re.sub(r"<[^>]+>", "", dev_txt)
        dev_txt = html.unescape(dev_txt)
        LOC = r"[|॥]+\s*([०-९0-9]+)\s*[-–.]\s*([०-९0-9]+)\s*[-–.]\s*([०-९0-9]+)"
        locs = re.findall(LOC, dev_txt)
        locator = ", ".join(f"{a}-{b}-{c}".translate(DEV_DIGITS) for a, b, c in locs) or None
        page_kandas.update(int(a.translate(DEV_DIGITS)) for a, _, _ in locs)
        body = re.sub(LOC, "", dev_txt)
        lines = [clean(x) for x in re.split(r"\n|\|(?=\s*$)", body) if clean(x)]
        prat = re.search(r'<p\s+class="pratipada">(.*?)</p>', part, re.S)
        words = []
        if prat:
            ph = prat.group(1)
            ph = re.sub(r"^\s*(<em>)?\s*\d+\.\s*", r"\1", ph)  # leading "1. "
            for em, mean in re.findall(r"<em>(.*?)</em>\s*=\s*(.*?)(?=<em>|$)", ph, re.S):
                roman = clean(re.sub(r"<[^>]+>", "", em))
                roman = re.sub(r"^\d+\.\s*", "", roman)
                words.append({"roman_itrans": roman,
                              "devanagari_machine_converted": itrans_to_dev(roman),
                              "english": clean(re.sub(r"<[^>]+>", "", mean)).rstrip(";").strip()})
        tat = re.search(r'<p\s+class="tat">(.*?)</p>', part, re.S)
        com = re.search(r'<p\s+class="comment">(.*?)</p>', part, re.S)
        verses[anchor] = {
            "anchor": anchor,
            "anchors": anchors,
            "locator": locator,
            "lines": lines,
            "english_translation": clean(re.sub(r"<[^>]+>", "", tat.group(1))) if tat else None,
            "english_word_by_word": words if prat else None,
            "english_word_by_word_raw": clean(re.sub(r"<[^>]+>", "", prat.group(1))) if prat else None,
            "commentary_en": clean(re.sub(r"<[^>]+>", "", com.group(1))) if com else None,
        }
    return {"title": clean(title.group(1)) if title else None, "intro": intro, "verses": verses,
            "kanda_from_page": sorted(page_kandas), "skipped_anchors_no_devanagari": skipped}


# ---------------------------------------------------------------- in
class InParser(HTMLParser):
    """Walks the .in page: one div.shloka-card per verse."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.cards = []
        self.cur = None
        self.depth = 0
        self.capture = None
        self.buf = []
        self.in_row = False
        self.cells = []
        self.header = {"title": None, "title_en": None, "count": None}
        self.hdr_i = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class", "")
        if tag == "div" and "shloka-card" in cls.split():
            self.cur = {"verse_number": a.get("data-verse-number"), "id": a.get("id"),
                        "sanskrit_attr": a.get("data-sanskrit"), "hindi_attr": a.get("data-hindi"),
                        "locator": None, "dev_lines": [], "hindi": None, "words": []}
            self.cards.append(self.cur)
            self.depth = 1
            return
        if self.cur is not None and tag == "div":
            self.depth += 1
            if "shloka-sanskrit" in cls.split():
                self.capture = "dev"
                self.buf = []
        if self.cur is not None and tag == "br" and self.capture == "dev":
            self.buf.append("\n")
        if self.cur is not None and tag == "tr":
            self.in_row, self.cells = True, []
        if self.cur is not None and tag == "td" and self.in_row:
            self.capture, self.buf = "td", []
        if self.cur is not None and tag == "span" and self.capture is None:
            self.capture, self.buf = "span", []
        if self.cur is not None and tag == "span" and self.capture == "dev":
            pass

    def handle_endtag(self, tag):
        if self.cur is None:
            return
        if tag == "td" and self.capture == "td":
            self.cells.append(clean("".join(self.buf)))
            self.capture = None
        elif tag == "tr" and self.in_row:
            if len(self.cells) >= 2:
                self.cur["words"].append({"sanskrit": self.cells[0], "hindi": " ".join(self.cells[1:])})
            self.in_row = False
        elif tag == "span" and self.capture == "span":
            txt = clean("".join(self.buf))
            m = re.search(r"॥\s*(\d+\.\d+\.\d+[^॥]*)॥", txt)
            if m and not self.cur["locator"]:
                self.cur["locator"] = m.group(1).strip()
            elif self.cur["hindi"] is None and len(txt) > 12 and self.cur["locator"] is not None:
                self.cur["hindi"] = txt
            self.capture = None
        elif tag == "div":
            if self.capture == "dev":
                self.cur["dev_lines"] = [clean(x) for x in "".join(self.buf).split("\n") if clean(x)]
                self.capture = None
            self.depth -= 1
            if self.depth <= 0:
                self.cur = None

    def handle_data(self, data):
        if self.capture:
            self.buf.append(data)


def parse_in_sarga(path):
    t = path.read_text(encoding="utf-8", errors="replace")
    p = InParser()
    p.feed(t)
    head = re.search(r"(?:सर्ग|सर्ग)\s*\d+\s*:\s*([^<]+)</div>\s*<div[^>]*>([^<]+)</div>", html.unescape(t))
    cnt = re.search(r"कुल श्लोक:\s*(\d+)", html.unescape(t))
    verses = {}
    for c in p.cards:
        n = int(c["verse_number"])
        # the hindi translation is the data-hindi attribute (clean, single string)
        verses[n] = {
            "verse_number": n,
            "locator": c["locator"],
            "lines": c["dev_lines"],
            "hindi_translation": clean(c["hindi_attr"] or c["hindi"] or ""),
            "hindi_word_by_word": [w for w in c["words"] if w["sanskrit"]],
        }
    return {"title_hi": clean(head.group(1)) if head else None,
            "title_en": clean(head.group(2)) if head else None,
            "declared_verse_count": int(cnt.group(1)) if cnt else None,
            "verses": verses}


# ---------------------------------------------------------------- merge
def punctuate_critical(lines):
    """Derived: danda after the first half-verse, double danda at the end. Only for 2-line verses."""
    if len(lines) == 2:
        return f"{lines[0]} ।\n{lines[1]} ॥"
    return None


from difflib import SequenceMatcher

MIN, HIGH = 0.60, 0.85  # similarity thresholds (flag-for-review / never-merge)
BAND = 80


def sim(a, b):
    if a == b:
        return 1.0
    sm = SequenceMatcher(None, a, b, autojunk=False)
    if sm.real_quick_ratio() < MIN or sm.quick_ratio() < MIN:
        return 0.0
    return sm.ratio()


def align(a_keys, b_keys):
    """Monotonic max-similarity alignment. Returns dict a_index -> (b_index, similarity)."""
    n, m = len(a_keys), len(b_keys)
    score = [[0.0] * (m + 1) for _ in range(n + 1)]
    back = [[0] * (m + 1) for _ in range(n + 1)]  # 1 diag, 2 up(skip a), 3 left(skip b)
    sims = {}
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            best, bk = score[i - 1][j], 2
            if score[i][j - 1] > best:
                best, bk = score[i][j - 1], 3
            if abs(i - j) <= BAND:
                sv = sim(a_keys[i - 1], b_keys[j - 1])
                if sv >= MIN and score[i - 1][j - 1] + sv >= best:
                    best, bk = score[i - 1][j - 1] + sv, 1
                    sims[(i - 1, j - 1)] = sv
            score[i][j], back[i][j] = best, bk
    out, i, j = {}, n, m
    while i > 0 and j > 0:
        if back[i][j] == 1:
            out[i - 1] = (j - 1, sims[(i - 1, j - 1)])
            i, j = i - 1, j - 1
        elif back[i][j] == 2:
            i -= 1
        else:
            j -= 1
    return out


def word_diffs(a, b):
    """Token-level differences between two raw lines, for human review."""
    aw, bw = a.replace("|", "").replace("।", "").replace(";", "").split(), b.replace("|", "").replace("।", "").replace(";", "").split()
    sm = SequenceMatcher(None, aw, bw, autojunk=False)
    return [{"a": " ".join(aw[i1:i2]), "b": " ".join(bw[j1:j2])}
            for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != "equal"]


def strip_punct(line):
    return clean(re.sub(r"[|।॥]+\s*$", "", line))


GP_NUM_TAIL = re.compile(r"\s*[।॥|]*\s*[०-९0-9][०-९0-9\s\-–,.]*[।॥|]*\s*$")


def gp_clean_line(line):
    """Gita Press line: drop the printed verse number (e.g. '॥ ५१॥') and danda marks at the end."""
    return strip_punct(GP_NUM_TAIL.sub("", clean(line)))


def load_gp(path):
    """Gita Press parsed units grouped by (vulgate) sarga. Null sarga -> previous unit's sarga."""
    units = json.loads(path.read_text(encoding="utf-8"))
    by, cur = {}, None
    nxt = [None] * len(units)
    later = None
    for i in range(len(units) - 1, -1, -1):
        if units[i].get("sarga") is not None:
            later = units[i]["sarga"]
        nxt[i] = later
    for i, u in enumerate(units):
        u = dict(u)
        u["_inferred"] = u.get("sarga") is None
        if u["sarga"] is None:
            u["sarga"] = cur if cur is not None else (nxt[i] if nxt[i] is not None else 1)
        cur = u["sarga"]
        by.setdefault(int(u["sarga"]), []).append(u)
    return by, len(units)


def gp_flatten(units):
    out = []
    for ui, u in enumerate(units):
        for l in u.get("sanskrit_lines") or []:
            c = gp_clean_line(l)
            if c:
                out.append((ui, c))
    return out


def sharma_ref_lines(smith, net, gps, csgs, split_assign, vsg):
    """Reference vulgate lines of a sarga in document order, for locating Sharma text (net, else Gita Press, else critical)."""
    if net:
        return [strip_punct(l) for a in sorted(net["verses"]) for l in net["verses"][a]["lines"] if strip_punct(l)]
    if gps:
        return [t for _, t in gp_flatten(gps)]
    return [t for cs_ in (csgs or []) for (s_, v), ls in sorted(smith.items()) if s_ == cs_ and split_assign.get((s_, v), vsg) == vsg for _, t in ls]


_HW = set("है हैं था थे थी गया गये गयी किया करते करता करने हुआ हुए हुई और में से नहीं ओर वहाँ यहाँ मैं मुझे हम आप अपने अपना अपनी उनके उनकी उसके उसकी इसके रहे रही रहा थीं लिये द्वारा ने भी कौन कोन उन्हें इन्हें".split())


def sharma_plausible(lines):
    """True when the lines look like Sanskrit verse text (not Hindi prose, a stray fragment or a header)."""
    if sum(len(l) for l in lines) < 30:
        return False
    for l in lines:
        ws = re.findall(r"[\u0900-\u097F]+", l)
        if sum(1 for w in ws if w in _HW) > 0:
            return False
    return True


SHARMA_SRC = "Chaturvedi Dwarka Prasad Sharma via archive.org OCR (unverified)"


def load_sharma(path):
    """Ordered stream of Sharma records (parse_sharma.py output) and a flat half-line list with a trigram index."""
    import bisect
    recs = json.loads(path.read_text(encoding="utf-8"))
    SL = []  # (record index, raw line, comparison key)
    for ri, r in enumerate(recs):
        for l in r["lines"]:
            SL.append((ri, l, norm_for_compare(l)))
    post = collections.defaultdict(list)
    tris = []
    for g, (_, _, x) in enumerate(SL):
        t = {x[i:i + 3] for i in range(max(1, len(x) - 2))}
        tris.append(t)
        for tg in t:
            post[tg].append(g)
    return recs, SL, tris, post


def sharma_chain(R, SL, tris, post, p, W=1500):
    """Monotone anchors (ref index, stream line index, sim) of ref lines R in stream lines p..p+W (trigram prefilter + sim)."""
    import bisect
    hi = min(len(SL), p + W)
    hits = []
    for i, x in enumerate(R):
        if len(x) < 8:
            continue
        lt = {x[a:a + 3] for a in range(max(1, len(x) - 2))}
        cnt = collections.Counter()
        for tg in lt:
            ps = post.get(tg)
            if not ps:
                continue
            a = bisect.bisect_left(ps, p)
            b = bisect.bisect_left(ps, hi)
            for g in ps[a:b]:
                cnt[g] += 1
        cands = []
        for g, c in cnt.most_common(6):
            jac = c / max(1, len(lt | tris[g]))
            if jac >= 0.3:
                sv = sim(x, SL[g][2])
                if sv >= 0.7:
                    cands.append((g, sv))
        hits += [(i, g, sv) for g, sv in cands]
    hits.sort()
    n = len(hits)
    best, prv = [h[2] for h in hits], [-1] * n
    for a in range(n):
        for b in range(a):
            if hits[b][0] < hits[a][0] and hits[b][1] < hits[a][1] and hits[a][1] - hits[b][1] < 400 \
                    and best[b] + hits[a][2] > best[a]:
                best[a], prv[a] = best[b] + hits[a][2], b
    if not n:
        return []
    e = max(range(n), key=lambda a: best[a])
    chain = []
    while e != -1:
        chain.append(hits[e]); e = prv[e]
    return chain[::-1]

GP2_SRC = "Gita Press via archive.org item 0076-0077 OCR (unverified, second scan)"


def load_gp2(path):
    """Second Gita Press scan: ordered record stream; half-lines cleaned like the first scan (verse number and danda
    marks at the end dropped); same (record, line, key) shape as the Sharma stream so sharma_chain can be reused."""
    import bisect
    recs = json.loads(path.read_text(encoding="utf-8"))
    SL2 = []
    for ri, r in enumerate(recs):
        for l in r["sanskrit_lines"]:
            c = gp_clean_line(l)
            if c:
                SL2.append((ri, c, norm_for_compare(c)))
    post = collections.defaultdict(list)
    tris = []
    for g, (_, _, x) in enumerate(SL2):
        t = {x[i:i + 3] for i in range(max(1, len(x) - 2))}
        tris.append(t)
        for tg in t:
            post[tg].append(g)
    return recs, SL2, tris, post


def gp2_vn(rec):
    try:
        return int(re.findall(r"\d+", rec["verse_ref"])[-1])
    except (KeyError, IndexError, ValueError):
        return None


def gp2_trust(lines, strong_ref, weak_ref, placement):
    """Trust gate for second-scan Gita Press lines. Same philosophy as sharma_trust. With a strong reference (critical,
    net, first-scan GP) the sharma_trust rules apply. Without one the strict no-reference rules apply (2 or 4 lines, >=85%
    Devanagari, no digits/junk); a weak reference (quarantined Sharma lines) additionally needs sim>=TRUST_SIM unless the
    lines were placed by neighbouring anchors on both sides ('gap_unambiguous')."""
    if not lines:
        return None
    if strong_ref:
        t, m, r = sharma_trust(lines, strong_ref)
        return t, m, r, "ref_anchored"
    t, m, r = sharma_trust(lines, None)
    reasons = [] if r == "clean" else r.split(",")
    if weak_ref and placement != "gap_unambiguous":
        rk = [norm_for_compare(x) for x in weak_ref]
        best = [max((SequenceMatcher(None, norm_for_compare(ln), r_, autojunk=False).ratio() for r_ in rk), default=0.0) for ln in lines]
        m = round(sum(best) / len(best), 3)
        if m < TRUST_SIM:
            reasons.append(f"low_sim_weak_ref_{m}")
    if reasons:
        return "quarantined", m, ",".join(dict.fromkeys(reasons)), placement
    return "ok", m, "clean_" + placement, placement


def main():
    root = Path(sys.argv[1])
    kkey = sys.argv[2]
    k = KANDAS[kkey]
    raw, out = root / "raw", root / "unified" / kkey
    smith = parse_smith(raw / "smith" / k["smith"])
    smith_sargas = {s for s, _ in smith}
    NS = k["sargas"]
    net_dir, in_dir = raw / "net" / kkey, raw / "in" / kkey
    has_net = NS > 0 and net_dir.is_dir() and any(net_dir.glob("sans*.htm"))
    has_in = in_dir.is_dir() and any(in_dir.glob("sarga*.html"))
    GP, gp_total = {}, 0
    gp_path = raw / "gitapress" / "parsed" / f"{kkey}.json"
    if gp_path.is_file():
        GP, gp_total = load_gp(gp_path)
    has_gp = bool(GP)
    SH_RECS, SL, SH_TRIS, SH_POST = [], [], [], {}
    sh_path = raw / "sharma" / "parsed" / f"{kkey}.json"
    if sh_path.is_file():
        SH_RECS, SL, SH_TRIS, SH_POST = load_sharma(sh_path)
    has_sharma = bool(SL)
    G2_RECS, SL2, G2_TRIS, G2_POST = [], [], [], {}
    g2_path = raw / "gitapress2" / "parsed" / f"{kkey}.json"
    if g2_path.is_file():
        G2_RECS, SL2, G2_TRIS, G2_POST = load_gp2(g2_path)
    has_gp2 = bool(SL2)
    sh_unplaced = []
    NSN = NS if has_net else 0  # sargas that have net pages
    has_vulgate = has_net or has_gp
    NS = max(NSN, max(GP) if GP else 0) if has_vulgate else 0
    gp_unparsed = gp_skipped = None
    for nm in ("unparsed", "skipped"):
        fp = raw / "gitapress" / "parsed" / f"{kkey}_{nm}.txt"
        v = len(fp.read_text(encoding="utf-8", errors="replace").splitlines()) if fp.is_file() else None
        if nm == "unparsed":
            gp_unparsed = v
        else:
            gp_skipped = v
    notes_all = [n for n in parse_smith_notes(raw / "smith" / "Ram00.txt") if int(n["smith_ids"][0][0]) == k["number"]]
    notes_by_first = {n["smith_ids"][0]: n for n in notes_all}
    attached_notes = set()
    report = {"kanda": kkey, "thresholds": {"never_merge_below": MIN, "flag_below": HIGH},
              "per_sarga": {}, "problems": [], "net_locator_anomalies": [], "low_confidence": [], "unmatched": [],
              "sources_present": {"smith": True, "net": has_net, "in": has_in, "gp": has_gp, "sharma": has_sharma, "gp2": has_gp2},
              "gitapress_unparsed_lines": gp_unparsed, "gitapress_skipped_lines": gp_skipped, "unattached_notes": [],
              "critical_only_sargas": []}
    totals = dict(docs=0, critical_docs=0, vulgate_only_docs=0, rows=0,
                  rows_all_three=0, rows_smith_only=0, rows_vulgate_only=0, low_conf_rows=0, docs_with_gp=0,
                  docs_with_sharma=0, docs_no_usable_sanskrit_incl_sharma_gp=0, docs_no_critical_or_net=0)

    audit = collections.Counter()
    used_net_units, used_in_units, used_gp_units = set(), set(), set()
    NET, IND = {}, {}
    sh_placed, sh_end = set(), -1
    g2_placed, g2_end = set(), -1
    for vs in range(1, NSN + 1):
        try:
            NET[vs] = parse_net_sarga(net_dir / f"sans{vs}.htm", vs)
            kp = NET[vs]["kanda_from_page"]
            if kp and kp != [k["number"]]:
                report["net_locator_anomalies"].append(f"sarga {vs}: net page locators name kanda(s) {kp}, expected {k['number']}")
            if NET[vs]["skipped_anchors_no_devanagari"]:
                report["problems"].append(f"sarga {vs}: net anchors without devanagari verse skipped: {NET[vs]['skipped_anchors_no_devanagari']}")
        except FileNotFoundError:
            report["problems"].append(f"sarga {vs}: net file missing")
        except Exception as e:  # never crash on odd markup
            report["problems"].append(f"sarga {vs}: net parse error {type(e).__name__}: {e}")
        if has_in:
            try:
                IND[vs] = parse_in_sarga(in_dir / f"sarga{vs}.html")
            except FileNotFoundError:
                report["problems"].append(f"sarga {vs}: in file missing")
            except Exception as e:
                report["problems"].append(f"sarga {vs}: in parse error {type(e).__name__}: {e}")

    # critical sarga -> vulgate sarga, found by text (the two editions number sargas differently)
    if has_net:
        vkeys = {vs: [norm_for_compare(l) for a_ in sorted(n["verses"]) for l in n["verses"][a_]["lines"]]
                 for vs, n in NET.items()}
    else:  # no net: gp is the vulgate reference for mapping critical sargas
        vkeys = {vs: [norm_for_compare(t) for _, t in gp_flatten(us)] for vs, us in GP.items()}
    cmap, prev, last_off, crit_only = {}, 1, 0, []
    extra_c = collections.defaultdict(list)  # vulgate sarga -> further critical sargas (many-to-one)
    report["sarga_map_critical_to_vulgate"] = {}

    def _tri(x):
        return {x[i:i + 3] for i in range(max(1, len(x) - 2))}
    vtri = {vs: [(x, _tri(x)) for x in xs] for vs, xs in vkeys.items()}

    def _hit(ln, lt, vs):
        for x, xt in vtri.get(vs, []):
            if x == ln:
                return True
            if len(lt & xt) / max(1, len(lt | xt)) >= 0.4 and sim(ln, x) >= 0.8:
                return True
        return False
    vlist, inferred, crit_only_why = {}, set(), {}
    sample_cache = {}

    def _sample(cs):
        if cs not in sample_cache:
            allv = [norm_for_compare(t) for (s_, v), ls in sorted(smith.items()) if s_ == cs for _, t in ls]
            allv = [x for x in allv if x]
            step = max(1, len(allv) / 15)
            sample_cache[cs] = ([allv[int(i * step)] for i in range(min(15, len(allv)))], 1 if len(allv) < 5 else 2)
        return sample_cache[cs]

    def _hist(cs, vrange):
        sample, need = _sample(cs)
        hist = {}
        for v_ in vrange:
            h = sum(1 for ln in sample if _hit(ln, _tri(ln), v_))
            if h >= need:
                hist[v_] = h
        return hist
    for cs in (sorted(smith_sargas) if has_vulgate else []):
        sample, need = _sample(cs)
        hist = _hist(cs, range(prev, min(prev + 26, NS + 1)))
        extras = []
        if hist:
            mx = max(hist.values())
            vs = min(v for v, h in hist.items() if h == mx)  # earliest best (monotone)
            how = f"text_match_{hist[vs]}_of_{len(sample)}_sampled_lines"
            # one critical sarga that the vulgate splits over several sargas: later sargas with substantial hits
            thr = max(need, 0.2 * len(sample))
            taken_v = {x for xs in vlist.values() for x in xs}
            extras = []
            while (vs + len(extras) + 1) in hist and hist[vs + len(extras) + 1] >= thr and (vs + len(extras) + 1) not in taken_v:
                extras.append(vs + len(extras) + 1)  # only directly consecutive vulgate sargas
            if extras:
                how += "; ONE_TO_MANY_also_vulgate_sargas_" + "_".join(map(str, extras)) + "_" + "_".join(str(hist[v]) for v in extras) + "_hits"
        else:
            vs = min(cs + last_off, NS)
            how = "INFERRED_from_previous_offset_no_text_match"
            if vs in cmap.values() or vs not in vkeys or vs < prev:
                crit_only_why[cs] = "no text match and inferred vulgate sarga taken/absent"
                continue
            report["problems"].append(f"critical sarga {cs}: no text match, inferred vulgate sarga {vs}")
            inferred.add(cs)
        holder = [c_ for c_, v_ in cmap.items() if v_ == vs]
        if holder and how.startswith("text_match") and holder[0] in inferred:
            h_ = holder[0]  # an inferred (unevidenced) mapping gives way to a text match
            del cmap[h_]; vlist.pop(h_, None); inferred.discard(h_)
            report["sarga_map_critical_to_vulgate"].pop(h_, None)
            report["problems"].append(f"critical sarga {h_}: inferred vulgate sarga {vs} withdrawn, taken by text match of critical sarga {cs}")
            crit_only_why[h_] = f"inferred vulgate sarga {vs} withdrawn: a text match of critical sarga {cs} holds it"
            holder = []
        if holder:
            if how.startswith("text_match") and vs == prev:
                # the critical edition split one vulgate sarga in two: attach after the earlier critical sarga(s)
                extra_c[vs].append(cs)
                report["sarga_map_critical_to_vulgate"][cs] = {"vulgate_sarga": vs, "how": how + "; MANY_TO_ONE_extra_critical_sarga",
                                                               "shares_vulgate_sarga_with_critical": [c_ for c_, v_ in cmap.items() if v_ == vs] + extra_c[vs][:-1]}
                continue
            crit_only_why[cs] = f"vulgate sarga {vs} already matched by an earlier critical sarga"
            continue
        cmap[cs] = vs
        vlist[cs] = [vs] + extras
        prev, last_off = max(vlist[cs]), vs - cs
        report["sarga_map_critical_to_vulgate"][cs] = {"vulgate_sarga": vs, "how": how}
        if extras:
            report["sarga_map_critical_to_vulgate"][cs]["vulgate_sargas"] = vlist[cs]
    # critical sargas still unplaced: look for a free vulgate sarga anywhere (the editions also reorder sargas)
    if has_vulgate:
        for cs in sorted(crit_only_why):
            sample, need = _sample(cs)
            taken = {x for xs in vlist.values() for x in xs} | set(extra_c)
            hist = _hist(cs, [v_ for v_ in range(1, NS + 1) if v_ not in taken and v_ in vkeys])
            hist = {v_: h for v_, h in hist.items() if h >= max(need, 0.4 * len(sample))}
            if hist:
                mx = max(hist.values())
                vs = min(v for v, h in hist.items() if h == mx)
                cmap[cs] = vs; vlist[cs] = [vs]
                report["sarga_map_critical_to_vulgate"][cs] = {"vulgate_sarga": vs, "how": f"text_match_{hist[vs]}_of_{len(sample)}_sampled_lines; OUT_OF_ORDER_free_vulgate_sarga"}
                report["problems"].append(f"critical sarga {cs}: placed in free vulgate sarga {vs} by text match, out of monotone order (was: {crit_only_why[cs]})")
                del crit_only_why[cs]
    crit_only = sorted(crit_only_why)
    report["critical_only_sargas"] = [{"critical_sarga": c_, "why": crit_only_why[c_]} for c_ in crit_only]
    # a critical sarga spread over several vulgate sargas: assign each verse (monotone) by which sarga its lines match
    split_assign = {}
    for cs, vl in vlist.items():
        if len(vl) < 2:
            continue
        cur, seen = 0, {}
        for (s_, v), ls in sorted(smith.items()):
            if s_ != cs:
                continue
            idx = None
            for _, t in ls:
                ln = norm_for_compare(t)
                if not ln:
                    continue
                for i_ in range(cur, len(vl)):
                    if _hit(ln, _tri(ln), vl[i_]):
                        idx = i_; break
                if idx is not None:
                    break
            if idx is not None:
                cur = idx
            split_assign[(cs, v)] = vl[cur]
        used_v = {x for (c_, v), x in split_assign.items() if c_ == cs}
        vlist[cs] = [v_ for v_ in vl if v_ in used_v]  # a vulgate sarga that received no verse is not claimed
        report["sarga_map_critical_to_vulgate"][cs]["vulgate_sargas"] = vlist[cs]
        report["sarga_map_critical_to_vulgate"][cs]["verse_assignment"] = {
            str(v_): [v for (c_, v), x in split_assign.items() if c_ == cs and x == v_] and
            [min(v for (c_, v), x in split_assign.items() if c_ == cs and x == v_), max(v for (c_, v), x in split_assign.items() if c_ == cs and x == v_)]
            for v_ in vl if any(c_ == cs and x == v_ for (c_, v), x in split_assign.items())}

    by_v = collections.defaultdict(list)
    for c_, vl in vlist.items():
        for v_ in vl:
            by_v[v_].append(c_)
    for v_, cs_ in extra_c.items():
        by_v[v_] += cs_
    inv = {v: min(c) for v, c in by_v.items()}
    report["many_to_one_critical_sargas"] = {str(v): sorted(c) for v, c in by_v.items() if len(c) > 1}
    report["vulgate_sargas_without_critical_counterpart"] = [v for v in range(1, NS + 1) if v not in inv]

    if has_vulgate:
        plan = [(vs, sorted(by_v[vs]) if vs in by_v else None, vs) for vs in range(1, NS + 1)] + [(NS + cs, [cs], None) for cs in crit_only]
    else:
        plan = [(cs, [cs], None) for cs in sorted(smith_sargas)]

    # ---- Sharma: ordered stream, located per sarga by monotone text anchoring (never by Sharma's own sarga numbers)
    SHP = {}  # plan position -> dict(lo, hi, ext_hi)
    if has_sharma:
        pos_p, anch = 0, []
        for pi_, (sg_, csgs_, vsg_) in enumerate(plan):
            if vsg_ is None:
                continue
            Rk = []
            for ref in sharma_ref_lines(smith, NET.get(vsg_), GP.get(vsg_), csgs_, split_assign, vsg_):
                Rk.append(norm_for_compare(ref))
            ch = sharma_chain(Rk, SL, SH_TRIS, SH_POST, pos_p)
            if len(ch) < max(3, 0.1 * len(Rk)):
                ch = sharma_chain(Rk, SL, SH_TRIS, SH_POST, pos_p, W=8000)
            if len(ch) >= max(3, 0.1 * len(Rk)):
                anch.append((pi_, SL[ch[0][1]][0], SL[ch[-1][1]][0], ch[-1][1]))
                pos_p = ch[-1][1] + 1
                report["per_sharma_anchor"] = report.get("per_sharma_anchor", {})
                report["per_sharma_anchor"][sg_] = {"anchors": len(ch), "ref_lines": len(Rk), "first_record": anch[-1][1], "last_record": anch[-1][2]}
            else:
                report["problems"].append(f"sarga {sg_}: Sharma text not located ({len(ch)} anchors for {len(Rk)} reference lines)")
        for ai, (pi_, r0, r1, _) in enumerate(anch):
            nxt = anch[ai + 1][1] if ai + 1 < len(anch) else len(SH_RECS)
            ext, last_vn = r1, (SH_RECS[r1]["verse_nos"] or [0])[-1]
            while ext + 1 < nxt:
                vn = SH_RECS[ext + 1]["verse_nos"]
                if vn and last_vn < vn[0] <= last_vn + 6:
                    ext += 1; last_vn = vn[-1]
                else:
                    break
            SHP[pi_] = dict(r0=r0, r1=ext)

    # ---- second Gita Press scan: ordered stream, located per sarga by monotone anchoring (same approach as Sharma)
    G2P = {}
    if has_gp2:
        pos_p, anch2 = 0, []
        for pi_, (sg_, csgs_, vsg_) in enumerate(plan):
            if vsg_ is None:
                continue
            Rk = [norm_for_compare(ref) for ref in sharma_ref_lines(smith, NET.get(vsg_), GP.get(vsg_), csgs_, split_assign, vsg_)]
            ch = sharma_chain(Rk, SL2, G2_TRIS, G2_POST, pos_p)
            if len(ch) < max(3, 0.1 * len(Rk)):
                ch = sharma_chain(Rk, SL2, G2_TRIS, G2_POST, pos_p, W=8000)
            if len(ch) >= max(3, 0.1 * len(Rk)):
                anch2.append((pi_, SL2[ch[0][1]][0], SL2[ch[-1][1]][0]))
                pos_p = ch[-1][1] + 1
                report.setdefault("per_gp2_anchor", {})[sg_] = {"anchors": len(ch), "ref_lines": len(Rk)}
            else:
                report["problems"].append(f"sarga {sg_}: gp2 text not located ({len(ch)} anchors for {len(Rk)} reference lines)")
        prev_end = -1
        for ai, (pi_, r0, r1) in enumerate(anch2):
            nxt = anch2[ai + 1][1] if ai + 1 < len(anch2) else len(G2_RECS)
            ext, last_vn = r1, gp2_vn(G2_RECS[r1]) or 0
            while ext + 1 < nxt:  # forward: verse numbers keep rising by at most 6
                vn = gp2_vn(G2_RECS[ext + 1])
                if vn and last_vn < vn <= last_vn + 6:
                    ext += 1; last_vn = vn
                else:
                    break
            beg, first_vn = r0, gp2_vn(G2_RECS[r0]) or 0
            while beg - 1 > prev_end:  # backward: earlier verses of the same sarga that did not anchor
                vn = gp2_vn(G2_RECS[beg - 1])
                if vn and first_vn - 6 <= vn < first_vn:
                    beg -= 1; first_vn = vn
                else:
                    break
            prev_end = ext
            G2P[pi_] = dict(g0=next(g for g, x in enumerate(SL2) if x[0] >= beg), g1=max(g for g, x in enumerate(SL2) if x[0] <= ext))
    for pi_, (sg, csgs, vsg) in enumerate(plan):
        csg = csgs[0] if csgs else None  # first critical sarga; extra ones (many-to-one) follow in S, each line carries its own
        net, ind = NET.get(vsg), IND.get(vsg)
        gps = GP.get(vsg) if vsg is not None else None

        # ---- flatten each source to half-lines with a pointer to its meaning unit
        S = [(v, p, t, s_) for cs_ in (csgs or []) for (s_, v), ls in sorted(smith.items())
             if s_ == cs_ and split_assign.get((s_, v), vsg) == vsg for p, t in ls]
        N, I = [], []
        net_units = []
        if net:
            seen = set()
            for a in sorted(net["verses"]):
                u = net["verses"][a]
                ui = len(net_units)
                net_units.append(u)
                N += [(ui, strip_punct(l)) for l in u["lines"] if strip_punct(l)]
        in_units = []
        if ind:
            for n_ in sorted(ind["verses"]):
                u = ind["verses"][n_]
                ui = len(in_units)
                in_units.append(u)
                I += [(ui, strip_punct(re.sub(r"^ॐ\s*", "", l))) for l in u["lines"] if strip_punct(re.sub(r"^ॐ\s*", "", l))]
        gp_units = gps or []
        G = gp_flatten(gp_units)
        keys = {"smith": [norm_for_compare(t) for _, _, t, _ in S], "net": [norm_for_compare(t) for _, t in N],
                "in": [norm_for_compare(t) for _, t in I], "gp": [norm_for_compare(t) for _, t in G]}

        # ---- build rows in order; hub = net lines, or the critical (smith) lines when net is empty
        hub = "net" if N else "smith"
        hk = keys[hub]
        others = [n_ for n_ in ("smith", "in", "gp") if n_ != hub]
        o2h = {n_: align(keys[n_], hk) for n_ in others}
        h2o = {n_: {j: (i, sv) for i, (j, sv) in o2h[n_].items()} for n_ in others}
        ptr = {n_: 0 for n_ in others}
        used = {n_: set() for n_ in ("smith", "in", "gp")}

        def blank():
            return {"smith": None, "net": None, "in": None, "gp": None}
        rows = []
        for j in range(len(hk)):
            row = blank()
            row[hub] = j
            for n_ in others:
                m = h2o[n_].get(j)
                if m:
                    while ptr[n_] < m[0]:
                        x = ptr[n_]
                        if x not in used[n_] and x not in o2h[n_]:
                            r_ = blank(); r_[n_] = x; rows.append(r_); used[n_].add(x)
                        ptr[n_] += 1
                    ptr[n_] = max(ptr[n_], m[0] + 1)
                    row[n_] = m[0]
                    row[f"sim_{n_}_{hub}"] = m[1]
                    used[n_].add(m[0])
            rows.append(row)
        for n_, cnt in (("smith", len(S)), ("in", len(I)), ("gp", len(G))):
            if n_ == hub:
                continue
            for x in range(cnt):
                if x not in used[n_]:
                    r_ = blank(); r_[n_] = x; rows.append(r_)
        vk = "net" if N else "gp"  # which source counts as "the vulgate match" for critical lines

        # ---- group rows into docs: by smith verse; others become vulgate-only docs after prior verse
        docs, cur, last_cv = [], None, None
        for r in rows:
            if r["smith"] is not None:
                cv = (S[r["smith"]][3], S[r["smith"]][0])
                if cur is None or cur["cv"] != cv or cur["vulgate_only"]:
                    cur = {"cv": cv, "vulgate_only": False, "rows": [], "after": None}
                    docs.append(cur)
                last_cv = cv
            else:
                gu_r = G[r["gp"]][0] if r["gp"] is not None and r["net"] is None else None
                if (cur is None or not cur["vulgate_only"] or cur["after"] != last_cv
                        or (gu_r is not None and cur.get("last_gu") not in (None, gu_r))):
                    cur = {"cv": None, "vulgate_only": True, "rows": [], "after": last_cv}
                    docs.append(cur)
                if gu_r is not None:
                    cur["last_gu"] = gu_r
            cur["rows"].append(r)

        used_nu = {N[r["net"]][0] for r in rows if r["net"] is not None}
        used_iu = {I[r["in"]][0] for r in rows if r["in"] is not None}
        used_gu = {G[r["gp"]][0] for r in rows if r["gp"] is not None}
        for ui in range(len(net_units)):
            if ui not in used_nu:
                docs.append({"cv": None, "vulgate_only": True, "rows": [], "after": None, "extra_nu": [ui], "extra_iu": [], "extra_gu": []})
        for ui in range(len(in_units)):
            if ui not in used_iu:
                docs.append({"cv": None, "vulgate_only": True, "rows": [], "after": None, "extra_nu": [], "extra_iu": [ui], "extra_gu": []})
        for ui in range(len(gp_units)):
            if ui not in used_gu:
                docs.append({"cv": None, "vulgate_only": True, "rows": [], "after": None, "extra_nu": [], "extra_iu": [], "extra_gu": [ui]})


        # ---- attach Sharma lines (appended docs go at the END so existing verse ids never move)
        if pi_ in SHP:
            gl0 = next(g for g, x in enumerate(SL) if x[0] >= SHP[pi_]["r0"])
            gl1 = max(g for g, x in enumerate(SL) if x[0] <= SHP[pi_]["r1"])
            gl0 = max(gl0, sh_end + 1)
            sh_end = max(sh_end, gl1)
            Rd = []  # (doc index, key)
            for di_, d_ in enumerate(docs):
                for r_ in d_["rows"]:
                    ref = N[r_["net"]][1] if r_["net"] is not None else (G[r_["gp"]][1] if r_["gp"] is not None else
                          (S[r_["smith"]][2].replace(";", "") if r_["smith"] is not None else None))
                    if ref:
                        Rd.append((di_, norm_for_compare(ref)))
            Wk = [SL[g][2] for g in range(gl0, gl1 + 1)]
            am = align([x for _, x in Rd], Wk)
            got = collections.defaultdict(list)
            matched = set()
            for i_, (j_, sv_) in am.items():
                got[Rd[i_][0]].append((gl0 + j_, sv_))
                matched.add(gl0 + j_)
            for di_, items in got.items():
                docs[di_]["sh"] = sorted(items)
            left = collections.defaultdict(list)
            for g in range(gl0, gl1 + 1):
                if g not in matched:
                    left[SL[g][0]].append(g)
            rec_matched = {SL[g][0] for g in matched}
            placed_here = set(matched)
            for ri_ in sorted(left):
                gl = left[ri_]
                # a Sharma-only verse needs a wholly unmatched record of plausible Sanskrit; scraps stay unplaced (logged)
                if ri_ in rec_matched or not sharma_plausible([SL[g][1] for g in gl]):
                    continue
                docs.append({"cv": None, "vulgate_only": True, "rows": [], "after": None, "extra_nu": [], "extra_iu": [],
                             "extra_gu": [], "sh": [(g, None) for g in gl]})
                placed_here.update(gl)
                report.setdefault("sharma_new_docs", []).append({"sarga": sg, "record": ri_, "lines": len(gl)})
            sh_placed.update(placed_here)

        # ---- attach second-scan Gita Press lines (never creates verse files; unplaced lines are listed in the report)
        if pi_ in G2P:
            gl0 = max(G2P[pi_]["g0"], g2_end + 1)
            gl1 = G2P[pi_]["g1"]
            g2_end = max(g2_end, gl1)
            Rd2 = []  # (doc index, key, weak)
            for di_, d_ in enumerate(docs):
                had = False
                for r_ in d_["rows"]:
                    ref = N[r_["net"]][1] if r_["net"] is not None else (G[r_["gp"]][1] if r_["gp"] is not None else
                          (S[r_["smith"]][2].replace(";", "") if r_["smith"] is not None else None))
                    if ref:
                        Rd2.append((di_, norm_for_compare(ref), False)); had = True
                if not had:
                    for g_, _ in d_.get("sh", []):
                        Rd2.append((di_, SL[g_][2], True))
            Wk2 = [SL2[g][2] for g in range(gl0, gl1 + 1)]
            am2 = align([x for _, x, _ in Rd2], Wk2) if Rd2 and Wk2 else {}
            used2 = set()
            for i_, (j_, sv_) in am2.items():
                d_ = docs[Rd2[i_][0]]
                d_.setdefault("g2", []).append((gl0 + j_, sv_))
                used2.add(gl0 + j_)
            for d_ in docs:
                if "g2" in d_:
                    d_["g2"].sort()
                    d_["g2_place"] = "ref_anchored" if d_["rows"] else "weak_ref_anchored"
            # unanchored runs bracketed by anchored docs on both sides: records in the gap in order, one per doc
            di_ = 0
            while di_ < len(docs):
                if "g2" in docs[di_]:
                    di_ += 1; continue
                dj_ = di_
                while dj_ < len(docs) and "g2" not in docs[dj_]:
                    dj_ += 1
                if di_ > 0 and dj_ < len(docs):
                    lo_, hi_ = docs[di_ - 1]["g2"][-1][0] + 1, docs[dj_]["g2"][0][0] - 1
                    gap = [g for g in range(max(lo_, gl0), min(hi_, gl1) + 1) if g not in used2]
                    by_rec = collections.OrderedDict()
                    for g in gap:
                        by_rec.setdefault(SL2[g][0], []).append(g)
                    recs_ = list(by_rec.values())
                    if len(recs_) > dj_ - di_:
                        recs_ = [x for x in recs_ if sharma_plausible([SL2[g][1] for g in x])]
                    if len(recs_) == dj_ - di_:
                        for dk_, gl in zip(range(di_, dj_), recs_):
                            docs[dk_]["g2"] = [(g, None) for g in gl]
                            docs[dk_]["g2_place"] = "gap_unambiguous"
                            used2.update(gl)
                di_ = dj_
            g2_placed.update(used2)

        sdir = out / f"sarga_{sg:03d}"
        sdir.mkdir(parents=True, exist_ok=True)
        for old_f in sdir.glob("verse_*.json"):  # drop files left by an earlier build with a different plan
            old_f.unlink()
        counts = dict(smith_lines=len(S), net_lines=len(N), in_lines=len(I),
                      smith_verses=len({(c_, v) for v, _, _, c_ in S}), net_blocks=len(net_units),
                      in_verses=len(in_units), gp_lines=len(G), gp_units=len(gp_units), in_declared=ind["declared_verse_count"] if ind else None,
                      docs=len(docs))
        report["per_sarga"][sg] = counts
        (sdir / "_sarga.json").write_text(json.dumps({
            "kanda": k["number"], "sarga": sg, "critical_sarga": csg, "critical_sargas": csgs, "vulgate_sarga": vsg,
            "critical_only_sarga": vsg is None,
            "title_hi_from_in": ind["title_hi"] if ind else None,
            "title_en_from_in": ind["title_en"] if ind else None,
            "intro_en_from_net": net["intro"] if net else None,
            "counts": counts}, ensure_ascii=False, indent=2), encoding="utf-8")

        audit["smith_lines_in"] += len(S); audit["net_lines_in"] += len(N); audit["in_lines_in"] += len(I)
        audit["gp_lines_in"] += len(G); audit["gp_units_in"] += len(gp_units)
        audit["net_units_in"] += len(net_units); audit["in_units_in"] += len(in_units)
        for seq, d in enumerate(docs, 1):
            did = f"{kkey}-{sg:03d}-{seq:03d}"
            fname = f"verse_{seq:03d}.json"
            lines_s, lines_n, lines_i, lines_g, align_rows, flags = [], [], [], [], [], []
            nu = {u: True for u in d.get("extra_nu", [])}
            iu = {u: True for u in d.get("extra_iu", [])}
            gu = {u: True for u in d.get("extra_gu", [])}
            for r in d["rows"]:
                ls = S[r["smith"]][2] if r["smith"] is not None else None
                ln = N[r["net"]][1] if r["net"] is not None else None
                li = I[r["in"]][1] if r["in"] is not None else None
                lg = G[r["gp"]][1] if r["gp"] is not None else None
                if lg: lines_g.append(lg)
                if r["gp"] is not None: gu.setdefault(G[r["gp"]][0], True)
                if ls: lines_s.append(ls)
                if ln: lines_n.append(ln)
                if li: lines_i.append(li)
                if r["net"] is not None: nu.setdefault(N[r["net"]][0], True)
                if r["in"] is not None: iu.setdefault(I[r["in"]][0], True)
                sims = {kk: r.get(kk) for kk in ("sim_smith_net", "sim_in_net", "sim_gp_net", "sim_in_smith", "sim_gp_smith") if r.get(kk) is not None}
                conf = "n/a"
                if r["smith"] is not None and r["net"] is not None and r["in"] is not None:
                    totals["rows_all_three"] += 1
                if sims:
                    conf = "high" if min(sims.values()) >= HIGH else "LOW"
                    if conf == "LOW":
                        totals["low_conf_rows"] += 1
                        report["low_confidence"].append({"id": did, "sims": sims, "smith": ls, "net": ln, "in": li, "gp": lg})
                if r["smith"] is not None and r[vk] is None and vsg is not None:
                    totals["rows_smith_only"] += 1
                    report["unmatched"].append({"id": did, "only_in": "smith", "text": ls})
                if r["smith"] is None:
                    totals["rows_vulgate_only"] += 1
                diffs = {}
                if ls and ln and ls.replace(";", "") != ln: diffs["smith_vs_net"] = word_diffs(ls, ln)
                if ln and li and ln != li: diffs["net_vs_in"] = word_diffs(ln, li)
                if lg and ln and lg != ln: diffs["net_vs_gp"] = word_diffs(ln, lg)
                if lg and ls and not ln and ls.replace(";", "") != lg: diffs["smith_vs_gp"] = word_diffs(ls, lg)
                align_rows.append({"smith": ls, "net": ln, "in": li, "gp": lg, "similarity": sims,
                                   "confidence": conf, "word_diffs": diffs})
                totals["rows"] += 1
            lines_sh, sh_recs, sh_sims = [], collections.OrderedDict(), []
            for g, sv_ in d.get("sh", []):
                ri_ = SL[g][0]
                lines_sh.append(SL[g][1])
                sh_recs[ri_] = sh_recs.get(ri_, 0) + 1
                if sv_ is not None:
                    sh_sims.append(sv_)
            hi_sh = []
            for ri_, cnt_ in sh_recs.items():
                r_ = SH_RECS[ri_]
                hi_sh.append({"source": SHARMA_SRC, "provenance": "OCR, unverified; Hindi paragraph may be misattached or truncated by OCR",
                              "record": ri_, "verse_nos": r_["verse_nos"], "ocr_flags": r_["ocr_flags"],
                              "spans_beyond_this_verse": len(r_["verse_nos"]) > 1 or len(r_["lines"]) > cnt_,
                              "text": (r_["hindi"] or "").strip() or None})
            if lines_sh:
                if any(x < HIGH for x in sh_sims):
                    flags.append("sharma_low_confidence_alignment")
                if any(not x for x in sh_sims) and not d["rows"]:
                    flags.append("sharma_only_verse_no_other_source_text")
                if any(h_["spans_beyond_this_verse"] for h_ in hi_sh):
                    flags.append("sharma_hindi_spans_multiple_verses")
                if any(h_["ocr_flags"] for h_ in hi_sh):
                    flags.append("sharma_ocr_flags")
                totals["docs_with_sharma"] += 1
                audit["sharma_lines_out"] += len(lines_sh)
            sh_trust = None
            if lines_sh:
                sh_trust = sharma_trust(lines_sh, lines_s or lines_n or lines_g)
                if sh_trust[0] == "quarantined":
                    flags.append("sharma_quarantined")
                    for h_ in hi_sh:
                        h_["flag"] = "text_quarantined"
                    if not (lines_s or lines_n or lines_g):
                        flags.append("needs_text_review")
                        report.setdefault("trust_quarantined_new_ids", []).append(did)
                tr_ = report.setdefault("sharma_trust", {"ok": 0, "quarantined": 0, "reasons": {}})
                tr_[sh_trust[0]] += 1
                if sh_trust[0] == "quarantined":
                    for r__ in sh_trust[2].split(","):
                        r__ = re.sub(r"^low_sim_.*", "low_sim", r__)
                        tr_["reasons"][r__] = tr_["reasons"].get(r__, 0) + 1
            lines_g2, g2_recs, g2_sims = [], collections.OrderedDict(), []
            for g, sv_ in d.get("g2", []):
                lines_g2.append(SL2[g][1])
                g2_recs[SL2[g][0]] = g2_recs.get(SL2[g][0], 0) + 1
                if sv_ is not None:
                    g2_sims.append(sv_)
            g2_trust = None
            if lines_g2:
                g2_trust = gp2_trust(lines_g2, lines_s or lines_n or lines_g, None if (lines_s or lines_n or lines_g) else lines_sh,
                                     d.get("g2_place", "ref_anchored"))
                tr2 = report.setdefault("gp2_trust", {"ok": 0, "quarantined": 0, "reasons": {}, "placement": {}, "ok_by_placement": {},
                                                      "ok_no_other_trusted_text": 0})
                tr2[g2_trust[0]] += 1
                tr2["placement"][g2_trust[3]] = tr2["placement"].get(g2_trust[3], 0) + 1
                if g2_trust[0] == "ok":
                    tr2["ok_by_placement"][g2_trust[3]] = tr2["ok_by_placement"].get(g2_trust[3], 0) + 1
                    if not (lines_s or lines_n or lines_g or (lines_sh and sh_trust and sh_trust[0] == "ok")):
                        tr2["ok_no_other_trusted_text"] += 1
                        report.setdefault("gp2_ok_new_text_ids", []).append(did)
                else:
                    for r__ in g2_trust[2].split(","):
                        r__ = re.sub(r"^low_sim.*", "low_sim", r__)
                        tr2["reasons"][r__] = tr2["reasons"].get(r__, 0) + 1
                audit["gp2_lines_out"] += len(lines_g2)
            if not (lines_s or lines_n or lines_sh or lines_g):
                totals["docs_no_usable_sanskrit_incl_sharma_gp"] += 1
            if not (lines_s or lines_n):
                totals["docs_no_critical_or_net"] += 1
            if d["vulgate_only"]:
                flags.append("vulgate_only_no_critical_edition_counterpart")
            if not d["rows"] and not lines_sh:
                flags.append("meaning_only_unit_no_verse_text_in_that_source")
            if any(a_["confidence"] == "LOW" for a_ in align_rows):
                flags.append("low_confidence_alignment")
            if vsg is None:
                flags.append("critical_sarga_without_vulgate_counterpart")
            elif any(a_["smith"] and not a_[vk] for a_ in align_rows):
                flags.append("critical_line_without_vulgate_match")
            if any(a_["net"] and not a_["smith"] and not d["vulgate_only"] for a_ in align_rows):
                flags.append("vulgate_net_line_without_critical_match")
            if vk == "gp" and any(a_["gp"] and not a_["smith"] and not d["vulgate_only"] for a_ in align_rows):
                flags.append("vulgate_gp_line_without_critical_match")
            if any(gp_units[u]["_inferred"] for u in gu):
                flags.append("gp_sarga_inferred")
            if any(a_["in"] and not a_["net"] for a_ in align_rows) or any(a_["net"] and not a_["in"] for a_ in align_rows):
                flags.append("net_in_line_mismatch")

            def net_meta(ui):
                u = net_units[ui]
                spill = len(u["lines"]) > sum(1 for r in d["rows"] if r["net"] is not None and N[r["net"]][0] == ui)
                return u, spill
            en_tr, en_ww, en_cm, hi_tr, hi_ww = [], [], [], [], []
            for ui in nu:
                u, spill = net_meta(ui)
                base = {"source": "valmikiramayan.net", "net_locator": u["locator"], "spans_beyond_this_verse": spill}
                en_tr.append({**base, "translator": "K. M. K. Murthy / Desiraju Hanumanta Rao", "text": u["english_translation"]})
                if u["english_word_by_word"] is not None:
                    en_ww.append({**base, "note": "devanagari_machine_converted is our ITRANS->Devanagari conversion, unchecked",
                                  "words": u["english_word_by_word"]})
                if u["commentary_en"]:
                    en_cm.append({**base, "text": u["commentary_en"]})
            for ui in iu:
                u = in_units[ui]
                spill = len(u["lines"]) > sum(1 for r in d["rows"] if r["in"] is not None and I[r["in"]][0] == ui)
                base = {"source": "valmikiramayan.in", "in_locator": u["locator"], "spans_beyond_this_verse": spill,
                        "provenance": "unverified: site states no translator/author"}
                hi_tr.append({**base, "text": u["hindi_translation"]})
                hi_ww.append({**base, "words": u["hindi_word_by_word"]})
            hi_gp, gp_refs, gp_ocr = [], [], set()
            for ui in gu:
                u = gp_units[ui]
                spill = len(u["sanskrit_lines"]) > sum(1 for r in d["rows"] if r["gp"] is not None and G[r["gp"]][0] == ui)
                gp_refs.append(u.get("verse_ref") or "?")
                gp_ocr.update(u.get("ocr_flags") or [])
                hi_gp.append({"source": "Gita Press, Gorakhpur via archive.org OCR",
                              "provenance": "OCR, unverified; rights: uploader label CC0, original copyright may remain",
                              "verse_ref": u.get("verse_ref"), "ocr_flags": u.get("ocr_flags") or [],
                              "spans_beyond_this_verse": spill, "text": (u.get("hindi") or "").strip() or None})
            if any(x["spans_beyond_this_verse"] for x in en_tr + hi_tr + hi_gp):
                flags.append("meaning_unit_spans_multiple_verses")
            if g2_trust:
                if g2_trust[0] == "quarantined":
                    flags.append("gp2_quarantined")
                if g2_trust[3] == "gap_unambiguous":
                    flags.append("gp2_placed_by_neighbours")
            doc = {
                "id": did,
                "kanda": {"number": k["number"], "name_sa": k["name_sa"], "name_en": k["name_en"]},
                "sarga": sg,
                "seq_in_sarga": seq,
                "refs": {
                    "critical_smith": None if d["cv"] is None and not any(r["smith"] is not None for r in d["rows"]) else {
                        "sarga": d["cv"][0] if d["cv"] else csg, "verse": d["cv"][1] if d["cv"] else None},
                    "vulgate_sarga": vsg,
                    "vulgate_net_locators": sorted({net_units[u]["locator"] or "?" for u in nu}),
                    "vulgate_in_locators": sorted({in_units[u]["locator"] or "?" for u in iu}),
                    "vulgate_gitapress_refs": sorted(set(gp_refs)),
                },
                "kind": "vulgate_only" if d["vulgate_only"] else "critical",
                "text": {
                    "critical_smith": None if not lines_s else {
                        "source": "Baroda Critical Edition, typed Tokunaga, standardised Smith (bombay.indology.info)",
                        "smith_ids": [f"{k['number']}{S[r['smith']][3]:03d}{S[r['smith']][0]:03d}{S[r['smith']][1]}" for r in d["rows"] if r["smith"] is not None],
                        "lines": lines_s,
                        "punctuated_derived": punctuate_critical(lines_s)},
                    "vulgate_net": None if not lines_n else {
                        "source": "valmikiramayan.net (edition not named)", "lines": lines_n,
                        "locators": sorted({net_units[u]["locator"] or "?" for u in nu})},
                    "vulgate_in": None if not lines_i else {
                        "source": "valmikiramayan.in (edition not named)", "lines": lines_i,
                        "locators": sorted({in_units[u]["locator"] or "?" for u in iu})},
                    "vulgate_sharma": None if not lines_sh else {
                        "source": SHARMA_SRC, "lines": lines_sh,
                        "verse_nos": sorted({x for ri_ in sh_recs for x in SH_RECS[ri_]["verse_nos"]}),
                        "ocr_flags": sorted({x for ri_ in sh_recs for x in SH_RECS[ri_]["ocr_flags"]}),
                        "line_similarity_to_reference": [round(x, 3) if x is not None else None for _, x in d.get("sh", [])],
                        "trust": sh_trust[0], "match_sim": sh_trust[1], "trust_reason": sh_trust[2]},
                    "vulgate_gitapress2": None if not lines_g2 else {
                        "source": GP2_SRC, "lines": lines_g2,
                        "refs": sorted({G2_RECS[ri_]["verse_ref"] for ri_ in g2_recs}),
                        "ocr_flags": sorted({x for ri_ in g2_recs for x in G2_RECS[ri_]["ocr_flags"]}),
                        "line_similarity_to_reference": [round(x, 3) if x is not None else None for _, x in d.get("g2", [])],
                        "placement": g2_trust[3],
                        "trust": g2_trust[0], "match_sim": g2_trust[1], "trust_reason": g2_trust[2]},
                    "vulgate_gitapress": None if not lines_g else {
                        "source": "Gita Press, Gorakhpur via archive.org OCR (unverified)", "lines": lines_g,
                        "ocr_flags": sorted(gp_ocr), "refs": sorted(set(gp_refs))},
                },
                "alignment": align_rows,
                "meanings": {
                    "english_translation": en_tr or None,
                    "english_word_by_word": en_ww or None,
                    "english_commentary": en_cm or None,
                    "hindi_translation": hi_tr or None,
                    "hindi_word_by_word": hi_ww or None,
                    "hindi_translation_gitapress": hi_gp or None,
                    "hindi_translation_sharma": hi_sh or None,
                },
                "flags": flags,
                "review_status": "unreviewed",
            }
            # Artifact rows: vulgate-only with no usable text (only quarantined Sharma/GP2 text, or none). Text kept verbatim.
            _t = doc["text"]
            if (doc["kind"] == "vulgate_only" and not _t["critical_smith"] and not _t["vulgate_net"] and not _t["vulgate_in"]
                    and not _t["vulgate_gitapress"]
                    and not any(_t[x_] and _t[x_]["trust"] == "ok" for x_ in ("vulgate_sharma", "vulgate_gitapress2"))):
                doc["flags"].append("not_a_verse")
                doc["not_a_verse_reason"] = ("vulgate-only unit with no trusted text: only quarantined Sharma/GP2 OCR text"
                                             if (_t["vulgate_sharma"] or _t["vulgate_gitapress2"]) else
                                             "vulgate-only unit with no verse text in any source")
                report.setdefault("not_a_verse_ids", []).append(did)
            if any(";" in x for x in lines_s):
                doc["text"]["critical_smith"]["pada_split"] = [
                    {"line_index": i, "padas": x.split(";")} for i, x in enumerate(lines_s) if ";" in x]
            nts = [notes_by_first[i] for i in doc["text"]["critical_smith"]["smith_ids"] if i in notes_by_first] \
                if doc["text"]["critical_smith"] else []
            if nts:
                doc["critical_edition_notes"] = nts
                attached_notes.update(n["smith_ids"][0] for n in nts)
            (sdir / fname).write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            totals["docs"] += 1
            audit["smith_lines_out"] += len(lines_s); audit["net_lines_out"] += len(lines_n); audit["in_lines_out"] += len(lines_i)
            audit["gp_lines_out"] += len(lines_g)
            used_gp_units.update((sg, u) for u in gu)
            if lines_g: totals["docs_with_gp"] += 1
            used_net_units.update((sg, u) for u in nu); used_in_units.update((sg, u) for u in iu)
            totals["vulgate_only_docs" if d["vulgate_only"] else "critical_docs"] += 1

    import shutil
    keep = {f"sarga_{p_[0]:03d}" for p_ in plan}
    for d_ in out.glob("sarga_*"):  # sarga dirs from an earlier plan (e.g. a critical-only sarga now merged)
        if d_.name not in keep:
            shutil.rmtree(d_)
    audit["smith_lines_source"] = sum(len(v) for v in smith.values())
    audit["sharma_lines_in"] = len(sh_placed)
    audit["gp2_lines_in"] = len(g2_placed)
    audit["gp2_lines_source"] = len(SL2)
    audit["gp2_lines_unplaced"] = len(SL2) - len(g2_placed)
    report["gp2_unplaced_lines"] = [[SL2[g][0], SL2[g][1]] for g in range(len(SL2)) if g not in g2_placed]
    audit["sharma_lines_source"] = len(SL)
    audit["sharma_lines_unplaced"] = len(SL) - len(sh_placed)
    report["sharma_unplaced_lines"] = [[SL[g][0], SL[g][1]] for g in range(len(SL)) if g not in sh_placed]
    report["unattached_notes"] = [n for n in notes_all if n["smith_ids"][0] not in attached_notes]
    audit["net_units_out"], audit["in_units_out"] = len(used_net_units), len(used_in_units)
    audit["gp_units_out"], audit["gp_units_source"] = len(used_gp_units), gp_total
    report["completeness_audit"] = dict(audit)
    report["completeness_ok"] = all(audit[k_ + "_in"] == audit[k_ + "_out"] for k_ in
                                    ("smith_lines", "net_lines", "in_lines", "net_units", "in_units", "gp_lines", "gp_units", "sharma_lines")) \
        and audit["sharma_lines_in"] + audit["sharma_lines_unplaced"] == audit["sharma_lines_source"] \
        and audit["gp2_lines_in"] == audit["gp2_lines_out"] \
        and audit["gp2_lines_in"] + audit["gp2_lines_unplaced"] == audit["gp2_lines_source"] \
        and audit["gp_units_in"] == audit["gp_units_source"] \
        and audit["smith_lines_in"] == audit["smith_lines_source"]
    totals["completeness_ok"] = report["completeness_ok"]
    totals.update(kanda=kkey, sargas_output=len(plan), critical_only_sargas=len(plan) - sum(1 for p in plan if p[2] is not None) if has_vulgate else len(plan),
                  notes_attached=len(attached_notes), notes_unattached=len(report["unattached_notes"]),
                  smith_lines=audit["smith_lines_in"], net_lines=audit["net_lines_in"], in_lines=audit["in_lines_in"], gp_lines=audit["gp_lines_in"])
    report["not_a_verse_ids"] = report.get("not_a_verse_ids", [])
    report["not_a_verse_count"] = len(report["not_a_verse_ids"])
    totals["not_a_verse"] = report["not_a_verse_count"]
    report["totals"] = totals
    (out / "_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"totals": totals, "problems": report["problems"][:10],
                      "low_confidence": len(report["low_confidence"]),
                      "unmatched_smith_lines": len(report["unmatched"])}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
