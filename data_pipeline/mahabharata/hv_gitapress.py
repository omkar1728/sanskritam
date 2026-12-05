"""Parse the Gita Press Harivamsha (Hindi) OCR and align it to our CE verses by Sanskrit similarity.

Library used by hv_meanings.py. The OCR is untrusted data: it is only read as text. Nothing is corrected:
stored Hindi is the OCR text with whitespace collapsed and page headers / footnotes / Sanskrit lines removed.
Verse numbers printed in the scan are used only to link a Sanskrit verse of the scan to the Hindi paragraph of
the same scan (same chapter segment, near each other on the page). They never attach anything to our verses.
"""
import collections
import random
import re
import unicodedata
from difflib import SequenceMatcher

DIG = str.maketrans("०१२३४५६७८९", "0123456789")
NUM = r"[०-९0-9]{1,3}"
# Hindi paragraph end: "॥ १२॥", "॥ ८७-८८॥", "॥ २१--२५॥"
HI_END = re.compile(r"(?:॥|\|\|)\s*(%s)(?:\s*[-–—]+\s*(%s))?\s*(?:॥|\|\|)" % (NUM, NUM))
# Sanskrit verse end at end of line: "॥ ८७" (closing danda optional)
SA_END = re.compile(r"(?:॥|\|\|)\s*(%s)\s*(?:॥|\|\|)?\s*[|!।]?\s*$" % NUM)
DEV_WORD = re.compile(r"[ऀ-ॿ‌‍]+")
HINDI_WORDS = set(
    "है हैं था थे थी गया गये गयी किया करते करता करने हो हुआ हुए हुई और में से को का के की ने यह वह वे उन उस इस तो भी कि "
    "नहीं तथा जो जब तब वहाँ यहाँ मैं मुझे तुम तुम्हें हम आप अपने अपना अपनी उनके उनकी उसके उसकी इसके कर रहे रही रहा थीं "
    "तक सहित लिये द्वारा होता होती होते लिया दिया दिये गयीं जाता जाती जाते वाले वाली वाला हूँ गा गे गी".split())
HINDI_SUF = re.compile(r"(?:में|से|को|के|की|का|ने|तक|सहित|द्वारा|लिये|वाला|वाले|वाली|हुए|करके|कर)$")
HEADER = re.compile(r"हरिवंशे\s*\]?\s*$|^\s*\[?\s*(?:हरिवंश|विष्णु|भविष्य)\s*पर्व\s*\]|पर्व\s*\]\s*$|"
                    r"श्रीमहाभारते\s+खिलभागे\s*[*«»#]|^\W*[*«»].{0,60}(?:ध्याय|खिलभागे).{0,12}[*«»]\W*$|^\W*[०-९0-9]+\W*$")
CHAPTER_HEAD = re.compile(r"^\W*\S{0,30}[5ऽउ]\s*ध्याय\s*[:ः]?\s*\W*$")
COLOPHON_SA = re.compile(r"^\W*इति\s+श्री")
COLOPHON_HI = re.compile(r"^\W*इस\s+प्रकार\s+श्री")
FOOTNOTE = re.compile(r"^\s*(?:[*†‡¶§#$+]|।\s+(?=\S)|[१-९]\.\s)")
JUNK_LINE = re.compile(r"_.*[0-9]|[0-9].*_")             # scan watermark lines
HEAD_WORD = re.compile(r"[5ऽउ]\s*ध्याय\s*[:ः]")
SA_ENDING = re.compile(r"(?:ः|[\u0915-\u0939]:|[मनत]\u094d\u200c?|श्च|श्व)$")
SPEAKER = re.compile(r"(?:उवाच|ऊचुः|ऊचु:|ऊचुस्|ऊचतुः)\s*[:ः।॥|]*\s*$")
SPEAKER_HI = re.compile(r"(?:बोले|बोलीं|बोली|कहा|कहते हैं|कहती हैं|उवाच)\s*[-—–]{1,2}")

PROXIMITY = 150      # max physical-line distance between a Sanskrit verse and its Hindi paragraph in the scan
MAX_RANGE = 10       # longest accepted shloka range of one Hindi paragraph
PAIR_MIN = 0.55      # candidate pairs for the monotone chain
MIN_KEY = 14         # shorter CE / OCR keys are never used as evidence


def toint(s):
    return int(s.translate(DIG))


def collapse(s):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", s)).strip()


def key(s):
    """Comparison key only (never stored)."""
    s = unicodedata.normalize("NFC", s)
    s = "".join(c for c in s if "ँ" <= c <= "ॣ" and c not in "ऽ।॥")
    s = re.sub("[ङञणनम]्(?=[क-ह])", "ं", s)
    s = re.sub("म्$", "ं", s)
    return s.replace("ँ", "ं").replace("ळ", "ल")


def hindi_score(t):
    n = 0
    for w in DEV_WORD.findall(t):
        w = w.rstrip("‌‍")
        if w.rstrip("‌‍") in HINDI_WORDS or (len(w) > 3 and HINDI_SUF.search(w)):
            n += 1
    return n


def looks_sanskrit(t):
    return hindi_score(t) == 0 and bool(SA_END.search(t) or re.search(r"[।:]\s*[|!]?\s*$", t) and len(t) >= 18)


def line_key(t):
    m = SA_END.search(t)
    return key(t[:m.start()] if m else t)


def ce_matcher(ce_keys, minimum=0.75):
    """-> f(text): True when a scan line is a near-copy of one of our Sanskrit lines (so it is Sanskrit even if the
    Hindi heuristics say otherwise, e.g. 'को' in a Sanskrit line)."""
    post = collections.defaultdict(list)
    for i, k in enumerate(ce_keys):
        if len(k) >= MIN_KEY:
            for g in grams(k):
                post[g].append(i)

    def match(t):
        k = line_key(t)
        if len(k) < MIN_KEY:
            return False
        cnt = collections.Counter()
        for g in grams(k):
            hit = post.get(g, ())
            if len(hit) <= 80:
                cnt.update(hit)
        return any(c >= 4 and ratio(ce_keys[i], k) >= minimum for i, c in cnt.most_common(4))
    return match


def sanskritish(t):
    """A scan line with no Hindi word but with Sanskrit word endings (e.g. a pada line without a danda)."""
    words = DEV_WORD.findall(t)
    return bool(words) and hindi_score(t) == 0 and any(SA_ENDING.search(w) for w in re.split(r"[\s।॥\-]+", t))


def split_columns(t, is_ce):
    """A physical line may hold a Sanskrit half-line and Hindi text of the other column."""
    for m in re.finditer(r"\s*[|]\s*|(?:॥\s*%s|।)\s+(?=\S)" % NUM, t):
        sep_pipe = "|" in m.group(0)
        left = t[:m.start()] if sep_pipe else t[:m.end()].strip()
        right = t[m.end():].strip(" ,|")
        if len(left) >= 14 and len(right) >= 6 and (looks_sanskrit(left) or is_ce(left)) and hindi_score(right) >= 1:
            return [left.strip(), right]
    return [t]


def parse_ocr(lines, is_ce=lambda t: False):
    """-> (sanskrit_lines, hindi_paragraphs, stats). Segments are separated by chapter colophons."""
    sa, paras = [], []
    stats = collections.Counter()
    seg = 0
    buf, buf_lines = [], []
    leftovers = 0           # Sanskrit-looking lines that ended up in the current Hindi buffer
    footnote = False
    in_colophon = None      # lines left in a colophon that wraps
    after_head = False

    def drop(why):
        nonlocal buf, buf_lines, leftovers
        leftovers = 0
        if buf:
            stats["hindi_lines_dropped_" + why] += len(buf)
        buf, buf_lines = [], []

    def feed_hindi(text, ln):
        nonlocal buf, buf_lines, leftovers
        if sanskritish(text):
            leftovers += 1
        while True:
            m = HI_END.search(text)
            if not m:
                break
            head, text = text[:m.end()], text[m.end():].strip()
            body = collapse(" ".join(buf + [head]))
            a = toint(m.group(1))
            b = toint(m.group(2)) if m.group(2) else a
            paras.append({"seg": seg, "a": a, "b": b, "text": body, "line_start": buf_lines[0] if buf_lines else ln,
                          "line_end": ln,
                          "sanskrit_lines_inside": leftovers})
            buf, buf_lines, leftovers = [], [], 0
        if text and len(DEV_WORD.findall(text)):
            buf.append(text)
            buf_lines.append(ln)

    for i, raw in enumerate(lines):
        ln = i + 1
        t = collapse(raw)
        if not t:
            continue
        if in_colophon:
            in_colophon -= 1
            if re.search(r"(?:॥|\|)\s*%s?\s*(?:॥|\|)\s*$" % NUM, t) or "हुआ" in t:
                in_colophon = None
            stats["colophon_lines"] += 1
            continue
        if COLOPHON_SA.search(t) and re.search(r"हरिव|खिलभाग", t):
            drop("before_colophon")
            seg += 1
            footnote = False
            stats["sanskrit_colophons"] += 1
            if not re.search(r"ध्याय", t):
                in_colophon = 2
            continue
        if COLOPHON_HI.search(t):
            footnote = False
            stats["hindi_colophons"] += 1
            if not ("हुआ" in t and "॥" in t):
                in_colophon = 3
            continue
        if HEADER.search(t) and not HI_END.search(t):
            stats["header_lines"] += 1
            footnote = False
            continue
        if JUNK_LINE.search(t):
            stats["noise_lines"] += 1
            continue
        if CHAPTER_HEAD.search(t) or (len(t) < 60 and HEAD_WORD.search(t) and hindi_score(t) == 0):
            drop("before_chapter_heading")
            footnote, after_head = False, True
            stats["chapter_headings"] += 1
            continue
        if len(DEV_WORD.findall(t)) == 0:
            stats["noise_lines"] += 1
            continue
        if SPEAKER.search(t) and len(t) < 45 and hindi_score(t) == 0:
            if after_head:          # the Hindi chapter title / summary stands between heading and first speaker
                drop("chapter_summary")
                after_head = False
            footnote = False
            stats["speaker_lines"] += 1
            continue
        if footnote:
            if (looks_sanskrit(t) and len(t) >= 25) or is_ce(t):
                footnote = False
            else:
                stats["footnote_lines"] += 1
                continue
        if FOOTNOTE.search(t) and not is_ce(t):
            footnote = True
            stats["footnote_lines"] += 1
            continue
        for part in split_columns(t, is_ce):
            if looks_sanskrit(part) or is_ce(part):
                m = SA_END.search(part)
                sa.append({"seg": seg, "line": ln, "text": part, "key": line_key(part),
                           "end": bool(m) or bool(re.search(r"॥\s*[|!]?\s*$", part)),
                           "raw_no": toint(m.group(1)) if m else None})
            else:
                feed_hindi(part, ln)
    number_sanskrit(sa, stats)
    trust_paragraphs(paras, stats)
    return sa, paras, stats


def number_sanskrit(sa, stats):
    """Assign the scan's own verse number to every Sanskrit line. A printed number is kept only if a neighbouring
    verse-end number in the same segment is consecutive with it; a single misread between n-1 and n+1 is n."""
    ends = [i for i, s in enumerate(sa) if s["end"]]
    nos = [sa[i]["raw_no"] for i in ends]
    final = [None] * len(ends)
    for k, i in enumerate(ends):
        def nb(d):
            j = k + d
            return nos[j] if 0 <= j < len(ends) and sa[ends[j]]["seg"] == sa[i]["seg"] else None
        p, n, q = nb(-1), nos[k], nb(1)
        if p is not None and q is not None and q - p == 2:
            final[k] = p + 1
        elif n is not None and ((p is not None and p + 1 == n) or (q is not None and n + 1 == q)):
            final[k] = n
    prev = -1
    for k, i in enumerate(ends):
        for j in range(prev + 1, i + 1):
            sa[j]["no"] = final[k] if sa[j]["seg"] == sa[i]["seg"] else None
        prev = i
        stats["sa_verse_ends"] += 1
        stats["sa_verse_ends_numbered"] += final[k] is not None
    for s in sa[prev + 1:]:
        s["no"] = None


def para_defects(p):
    """Reasons a Hindi paragraph is rejected."""
    out = []
    n = p["b"] - p["a"] + 1
    if n < 1 or n > MAX_RANGE:
        return ["bad_range"]
    body = HI_END.sub("", p["text"]).strip()
    words = DEV_WORD.findall(body)
    chars = [c for c in body if not c.isspace()]
    if len(body) < 20 * min(n, 3) or len(words) < 4:
        out.append("too_short")
    if len(body) > 650 * n + 250:
        out.append("too_long_for_range")
    if words and hindi_score(body) / len(words) < 0.12:
        out.append("low_hindi_share")
    if chars and sum("ऀ" <= c <= "ॿ" for c in chars) / len(chars) < 0.85:
        out.append("low_devanagari_ratio")
    if len(re.findall(r"[A-Za-z]", body)) > 2:
        out.append("latin_junk")
    if re.search(r"खिलभागे\s|इस प्रकार श्रीमहाभारत|हरिवंशे\s*\]|पर्व\s*\]", body):
        out.append("header_or_colophon_leftover")
    if re.search(r"॥\s*[०-९0-9]+\s+[ऀ-ॿ]", body):
        out.append("sanskrit_or_marker_leftover")
    if p.get("sanskrit_lines_inside"):
        out.append("sanskrit_line_inside")
    if HEAD_WORD.search(body) or "_" in body:
        out.append("chapter_heading_or_junk_inside")
    return out


def trust_paragraphs(paras, stats):
    """A paragraph is trusted only if its range follows on from the previous marker (so no marker was lost and no
    other verse's Hindi is merged into it) or it opens a chapter at 1."""
    prev = None
    for p in paras:
        d = para_defects(p)
        same = prev is not None and prev["seg"] == p["seg"]
        if not ((same and prev["b"] + 1 == p["a"]) or (p["a"] == 1 and not same)):
            d.append("range_not_contiguous_with_previous_marker")
        p["defects"] = d
        prev = p
        stats["hindi_paragraphs"] += 1
        stats["hindi_paragraphs_trusted"] += not d
        for x in d:
            stats["para_defect_" + x] += 1


# ---------------------------------------------------------------- alignment
def ratio(a, b):
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def grams(s, n=4):
    return {s[i:i + n] for i in range(len(s) - n + 1)}


def candidate_pairs(ce_keys, ocr_keys, top=6):
    post = collections.defaultdict(list)
    for i, k in enumerate(ce_keys):
        if len(k) >= MIN_KEY:
            for g in grams(k):
                post[g].append(i)
    pairs = []
    for j, k in enumerate(ocr_keys):
        if len(k) < MIN_KEY:
            continue
        cnt = collections.Counter()
        for g in grams(k):
            hit = post.get(g, ())
            if len(hit) <= 80:
                cnt.update(hit)
        for i, c in cnt.most_common(top):
            if c < 3:
                continue
            la, lb = len(ce_keys[i]), len(k)
            if 2 * min(la, lb) / (la + lb) < PAIR_MIN:
                continue
            r = ratio(ce_keys[i], k)
            if r >= PAIR_MIN:
                pairs.append((i, j, r))
    return pairs


def monotone_chain(pairs):
    """Maximum-weight chain strictly increasing in both indices -> {ce index: (ocr index, similarity)}."""
    if not pairs:
        return {}
    pairs = sorted(pairs, key=lambda p: (p[0], -p[1]))
    size = max(p[1] for p in pairs) + 2
    tree = [(0.0, -1)] * (size + 1)
    back, best = [], (0.0, -1)
    for n, (i, j, r) in enumerate(pairs):
        w = (r - PAIR_MIN + 0.01) ** 2
        x, m = j, (0.0, -1)
        while x > 0:
            m = max(m, tree[x])
            x -= x & -x
        total = m[0] + w
        back.append(m[1])
        best = max(best, (total, n))
        x = j + 1
        while x <= size:
            tree[x] = max(tree[x], (total, n))
            x += x & -x
    out, n = {}, best[1]
    while n >= 0:
        i, j, r = pairs[n]
        out[i] = (j, r)
        n = back[n]
    return out


def percentile_report(values, thresholds=(0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9)):
    n = len(values) or 1
    return {"n": len(values), **{f">={t}": round(sum(v >= t for v in values) / n, 4) for t in thresholds}}


def controls(verses, chain, ocr_keys, seed=7, sample=700, window=400):
    """Next-verse and random-window controls for the per-verse score (mean of best line similarities)."""
    rng = random.Random(seed)

    def score(ce, ocr_idx):
        ks = [k for k in ce if len(k) >= MIN_KEY]
        if not ks or not ocr_idx:
            return None
        return sum(max(ratio(k, ocr_keys[j]) for j in ocr_idx) for k in ks) / len(ks)

    matched = []
    for n, v in enumerate(verses):
        idx = [chain[i][0] for i in v["line_ids"] if i in chain]
        if idx:
            matched.append((n, idx))
    pick = rng.sample(matched, min(sample, len(matched)))
    nxt, rnd = [], []
    for n, idx in pick:
        if n + 1 < len(verses):
            s = score(verses[n + 1]["keys"], idx)
            if s is not None:
                nxt.append(s)
        # random control: best match of this verse inside a window far from its true position
        while True:
            a = rng.randrange(0, max(1, len(ocr_keys) - window))
            if abs(a - idx[0]) > 3 * window:
                break
        s = score(verses[n]["keys"], range(a, a + window))
        if s is not None:
            rnd.append(s)
    return {"next_verse_control": percentile_report(nxt),
            "random_window_control": {**percentile_report(rnd), "window_lines": window}}


def find_paragraphs(paras_by_seg, seg, no, line):
    return [p for p in paras_by_seg.get(seg, ()) if p["a"] <= no <= p["b"]
            and min(abs(p["line_start"] - line), abs(p["line_end"] - line)) <= PROXIMITY]


def name_overlap(verse_keys, hindi):
    """Share of the verse's distinct 4-character Sanskrit stems that also occur in a Hindi text (the translation
    repeats names and many Sanskrit words). Used only as an independent measurement of the pairing."""
    g = set()
    for k in verse_keys:
        g |= grams(k)
    h = key(hindi)
    return sum(x in h for x in g) / len(g) if g else 0.0
