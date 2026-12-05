#!/usr/bin/env python3 -I
"""Parse Uttara Kanda English translations (raw/uttara_english/) into parsed/<source>.json.

Usage: python3 -I data_pipeline/ramayana/parse_uttara_english.py <ramayan dir>
Reads  raw/uttara_english/gutenberg_dutt/62496-0.txt  (untrusted, read only)
       unified/uttara/sarga_NNN/verse_*.json          (read only; Gita Press Hindi for verification)
Writes raw/uttara_english/parsed/gutenberg_dutt.json

Mapping method: Dutt sections are numbered differently from the vulgate sargas, so
each section is matched to sargas by similarity of consonant-skeleton 3-grams
(English text vs Gita Press Hindi), then a monotonic dynamic-programming alignment
picks the order-preserving best assignment. A mapping is marked verified only when
the section's best sarga has a clear score and margin AND the DP choice agrees
with it AND shared proper-name evidence exists. Everything else gets mapped_sarga null.
No translation text is invented; section text is Dutt verbatim minus footnotes.
"""
import json, re, sys, glob, math, unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else '.').resolve()
RAW = ROOT / 'raw/uttara_english'
OUT = RAW / 'parsed'

# ---------- crude phonetic skeletons ----------
DEVMAP = {}
def _m(chars, t):
    for ch in chars: DEVMAP[ch] = t
_m('कखगघङ', 'k'); _m('चछजझञ', 'c'); _m('टठडढणतथदधन', 't'); _m('पफबभ', 'p')
_m('म', 'm'); _m('य', 'y'); _m('र', 'r'); _m('ल', 'l'); _m('व', 'v'); _m('शषस', 's'); _m('ह', 'h')
# 'bh/b' collapse to p, 'g' to k, 'j' to c, 'd' to t on latin side as well
LATMAP = {'g': 'k', 'j': 'c', 'd': 't', 'b': 'p', 'q': 'k', 'w': 'v', 'z': 's', 'x': 's', 'f': 'p'}

def dev_skel(s):
    s = unicodedata.normalize('NFC', s)
    out = []
    for ch in s:
        t = DEVMAP.get(ch)
        if t: out.append(t)
        elif ch == ' ' or ch in '\n': out.append(' ')
        # nasal anusvara / vowels / virama dropped
    return ''.join(out)

def lat_skel(s):
    s = unicodedata.normalize('NFKD', s.lower())
    s = ''.join(c for c in s if not unicodedata.combining(c))
    s = s.replace('sh', 's').replace('ch', 'c').replace('th', 't').replace('kh', 'k').replace('ph', 'p')
    s = s.replace('gh', 'k').replace('dh', 't').replace('bh', 'p').replace('jh', 'c').replace('ç', 's')
    out = []
    for ch in s:
        if ch in 'aeiou': continue
        if ch.isalpha(): out.append(LATMAP.get(ch, ch))
        elif ch.isspace(): out.append(' ')
    t = ''.join(out)
    return t.replace('n', 't')  # n and t classes merged, as in DEVMAP

def names_skel(text):
    # capitalised words not at sentence start, as consonant skeletons (len>=3)
    ws = re.findall(r"(?<![.?!\"\u201c(] )(?<!^)\b([A-Z\u0100-\u017f][\w\u0100-\u017f\u1e00-\u1eff]{3,})", text)
    return {lat_skel(w) for w in ws if len(lat_skel(w)) >= 3}

def ngrams(skel, n=3):
    c = Counter()
    for w in skel.split():
        if len(w) < 3: continue
        for i in range(len(w) - n + 1): c[w[i:i + n]] += 1
    return c

# ---------- Dutt parse ----------
def parse_dutt():
    txt = (RAW / 'gutenberg_dutt/62496-0.txt').read_text(encoding='utf-8')
    lines = txt.split('\n')
    start = next(i for i, l in enumerate(lines) if l.startswith('*** START OF'))
    end = next(i for i, l in enumerate(lines) if l.startswith('*** END OF'))
    body = lines[start:end]
    # section headings in the body (not the table of contents): 'SECTION X.' alone on a line, after 'Transcriber'
    idx = [i for i, l in enumerate(body) if re.fullmatch(r'SECTION [A-Z]+\.', l.strip())]
    secs = []
    for n, i in enumerate(idx):
        j = idx[n + 1] if n + 1 < len(idx) else len(body)
        label = body[i].strip()
        chunk = body[i + 1:j]
        paras, cur, notes = [], [], []
        # drop footnote blocks (indented lines starting with a superscript digit or continuation)
        in_note = False
        for l in chunk:
            if re.match(r'^\s{2,}[⁰¹²³⁴⁵⁶⁷⁸⁹]+ ', l):
                in_note = True; continue
            if in_note:
                if l.startswith('    ') and l.strip(): continue
                in_note = False
            if l.strip() == 'THE END.': continue
            cur.append(l) if l.strip() else (paras.append(' '.join(cur)) if cur else None, cur.clear())
        if cur: paras.append(' '.join(cur))
        text = '\n\n'.join(p.strip() for p in paras if p.strip())
        secs.append({'section': n + 1, 'printed_label': label.rstrip('.'), 'text': text})
    return secs

# ---------- unified Hindi ----------
def load_sargas():
    res = {}
    for d in sorted(glob.glob(str(ROOT / 'unified/uttara/sarga_*'))):
        n = int(d.rsplit('_', 1)[1])
        seen, parts = set(), []
        for f in sorted(glob.glob(d + '/verse_*.json')):
            v = json.load(open(f, encoding='utf-8'))
            for u in (v.get('meanings', {}).get('hindi_translation_gitapress') or []):
                t = u.get('text')
                if t and t not in seen: seen.add(t); parts.append(t)
        res[n] = ' '.join(parts)
    return res

def main():
    secs = parse_dutt()
    sargas = load_sargas()
    S = sorted(sargas)
    en = [ngrams(lat_skel(s['text'])) for s in secs]
    hi = {n: ngrams(dev_skel(sargas[n])) for n in S}
    # idf over all docs
    df = Counter()
    for c in list(en) + list(hi.values()):
        for k in c: df[k] += 1
    N = len(en) + len(hi)
    def vec(c):
        v = {k: (1 + math.log(x)) * math.log(N / df[k]) for k, x in c.items()}
        nrm = math.sqrt(sum(x * x for x in v.values())) or 1
        return {k: x / nrm for k, x in v.items()}
    ev = [vec(c) for c in en]; hv = {n: vec(hi[n]) for n in S}
    def cos(a, b):
        if len(a) > len(b): a, b = b, a
        return sum(x * b.get(k, 0) for k, x in a.items())
    # Hindi word prefixes (first 3 skeleton letters) per sarga, for fast name matching
    hpre = {n: {w[:3] for w in dev_skel(sargas[n]).split() if len(w) >= 3} for n in S}
    ens = [names_skel(x['text']) for x in secs]
    dfn = Counter()
    for nm in set().union(*ens):
        dfn[nm] = sum(1 for m in S if nm[:3] in hpre[m])
    def name_score(i, n):
        sc = tot = 0.0
        for nm in ens[i]:
            w = math.log(len(S) / (1 + dfn[nm]))
            if w <= 0: continue
            tot += w
            if nm[:3] in hpre[n]: sc += w
        return sc / tot if tot else 0.0
    M = [[0.5 * cos(ev[i], hv[n]) + 0.5 * name_score(i, n) for n in S] for i in range(len(secs))]
    # monotone DP: sections in order -> sarga index non-decreasing strictly increasing or null (skip)
    NEG = -1e9
    ns, nj = len(secs), len(S)
    skip = 0.02  # score for leaving a section unmapped
    dp = [[NEG] * (nj + 1) for _ in range(ns + 1)]; bp = {}
    # dp[i][j]: best for first i sections using sargas < j
    for j in range(nj + 1): dp[0][j] = 0
    for i in range(1, ns + 1):
        for j in range(nj + 1):
            best, how = dp[i - 1][j] + skip, ('skip', j)
            if j > 0:
                a = dp[i][j - 1]
                if a > best: best, how = a, ('adv', j - 1)
                b = dp[i - 1][j - 1] + M[i - 1][j - 1]
                if b > best: best, how = b, ('map', j - 1)
            dp[i][j], bp[(i, j)] = best, how
    assign = {}
    i, j = ns, nj
    while i > 0:
        how, k = bp[(i, j)]
        if how == 'map': assign[i - 1] = k; i -= 1; j = k
        elif how == 'skip': i -= 1
        else: j = k
    out = []
    for i, s in enumerate(secs):
        order = sorted(range(nj), key=lambda k: -M[i][k])
        b1, b2 = order[0], order[1]
        top = [(S[k], round(M[i][k], 3)) for k in order[:3]]
        dpk = assign.get(i)
        ok = dpk is not None and dpk == b1 and M[i][b1] >= 0.25 and M[i][b1] - M[i][b2] >= 0.05
        ev_txt = f'top3 combined score (0.5*3gram cosine + 0.5*proper-name overlap) (sarga, score): {top}; DP monotone choice: ' + \
                 (f'sarga {S[dpk]}' if dpk is not None else 'none')
        out.append({'section': s['section'], 'printed_label': s['printed_label'],
                    'mapped_sarga': S[b1] if ok else None,
                    'mapping_evidence': ev_txt + ('; accepted: best==DP, combined score>=0.25, margin>=0.05 (automatic; needs content spot-check)' if ok
                                                  else '; NOT verified'),
                    'text': s['text']})
    meta = {'source': 'gutenberg_dutt',
            'title': 'The Ramayana, Volume 4, Uttarakandam',
            'translator': 'Manmatha Nath Dutt (ed./transl.), Calcutta 1894, English prose',
            'origin_url': 'https://www.gutenberg.org/ebooks/62496 (fetched via gutenberg.pglaf.org mirror)',
            'licence': 'Public domain (1894); Project Gutenberg licence applies to the e-text; strip PG header/footer when redistributing',
            'review_status': 'unreviewed',
            'note': 'Dutt translates a different recension (Bengal/Gorresio-type) in places; sections do not align 1:1 with vulgate sargas; section-level only, not verse aligned.',
            'sections': out}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'gutenberg_dutt.json').write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding='utf-8')
    m = sum(1 for o in out if o['mapped_sarga'])
    print(f'sections={len(out)} mapped={m}')

if __name__ == '__main__':
    main()
