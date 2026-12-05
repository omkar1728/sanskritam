#!/usr/bin/env python3
"""Fetch and parse K. M. Ganguli's Mahabharata translation from sacred-texts.com.

Run:  python3 -I fetch_parse_ganguli.py [--parvan N ...] [--parse-only]
Stdlib only. 1 request/second, raw pages cached (resumable) in
../raw/translations/ganguli/<book-slug>/<name>.html. Output:
../parsed/trans_ganguli_<NN>.json and ../parsed/trans_ganguli_failed.txt
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser

HOST = "sacred-texts.com"
BASE = "https://" + HOST
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.environ.get("MBH_DIR", "sources/mahabharata"))
RAW = os.path.join(ROOT, "raw", "translations", "ganguli")
OUT = os.path.join(ROOT, "parsed")
UA = "Mozilla/5.0 (X11; Linux x86_64) research-bot (personal study; 1 req/s)"

BOOKS = {
    1: "book-1-adi-parva", 2: "book-2-sabha-parva", 3: "book-3-vana-parva",
    4: "book-4-virata-parva", 5: "book-5-udyoga-parva", 6: "book-6-bhishma-parva",
    7: "book-7-drona-parva", 8: "book-8-karna-parva", 9: "book-9-shalya-parva",
    10: "book-10-sauptika-parva", 11: "book-11-stri-parva", 12: "book-12-santi-parva",
    13: "book-13-anusasana-parva", 14: "book-14-aswamedha-parva",
    15: "book-15-asramavasika-parva", 16: "book-16-mausala-parva",
    17: "book-17-mahaprasthanika-parva", 18: "book-18-svargarohanika-parva",
}
# Expected section counts in Ganguli (for verification only).
EXPECTED = {1: 236, 2: 80, 3: 313, 4: 72, 5: 199, 6: 124, 7: 203, 8: 96, 9: 64,
            10: 18, 11: 27, 12: 353, 13: 168, 14: 92, 15: 47, 16: 8, 17: 3, 18: 6}

_last = [0.0]
FAILED = []


def fetch(url, cache):
    if os.path.exists(cache) and os.path.getsize(cache) > 1000:
        with open(cache, encoding="utf-8") as f:
            return f.read()
    err = None
    for attempt in range(4):
        wait = 1.0 - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=40) as r:
                html = r.read().decode("utf-8", "replace")
            if "Attention Required" in html[:2000] or len(html) < 1000:
                raise RuntimeError("blocked or empty page")
            os.makedirs(os.path.dirname(cache), exist_ok=True)
            with open(cache, "w", encoding="utf-8") as f:
                f.write(html)
            return html
        except (urllib.error.URLError, RuntimeError, TimeoutError, OSError) as e:
            err = e
            time.sleep(5 * (attempt + 1))
    raise RuntimeError("fetch failed %s: %s" % (url, err))


def roman(s):
    vals = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100, "d": 500, "m": 1000}
    s = s.lower()
    if not s or any(c not in vals for c in s):
        return None
    t = 0
    for i, c in enumerate(s):
        v = vals[c]
        t += -v if i + 1 < len(s) and vals[s[i + 1]] > v else v
    return t


def sec_number(label):
    m = re.search(r"Section\s+([A-Za-z0-9]+)", label, re.I)
    if not m:
        return None
    w = m.group(1)
    return int(w) if w.isdigit() else roman(w)


def toc(slug):
    """Return list of (number, href) for all sections of a book."""
    found = {}
    pages_seen = set()
    page = 1
    maxpage = 1
    while page <= maxpage:
        url = BASE + "/book/the-mahabharata-" + slug + ("" if page == 1 else "?chaptersPage=%d" % page)
        html = fetch(url, os.path.join(RAW, slug, "_toc_%d.html" % page))
        pages_seen.add(page)
        for p in re.findall(r"chaptersPage=(\d+)", html):
            maxpage = max(maxpage, int(p))
        for href, txt in re.findall(
                r'<a[^>]*href="(/book/the-mahabharata-%s/[^"?#]+)"[^>]*>(.*?)</a>' % re.escape(slug), html, re.S):
            txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", txt)).strip()
            n = sec_number(txt)
            if n is None or not re.fullmatch(r"section-[a-z0-9]+(-\d+)?|section-[a-z]+-bhagavad-gita-chapter-[a-z]+", href.rsplit("/", 1)[1]):
                # skips non-section pages, e.g. a mislabelled Errata page (section-xxx-section-xxx)
                continue
            found.setdefault(href, (n, txt))
        page += 1
    return found


class Prose(HTMLParser):
    """Extract paragraphs from <div data-slot="reader-prose">."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth = 0
        self.inside = False
        self.blocks = []  # (tag, text)
        self.cur = None
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if not self.inside:
            if tag == "div" and a.get("data-slot") == "reader-prose":
                self.inside = True
                self.depth = 1
            return
        if tag in ("script", "style"):
            self.skip += 1
        if tag == "div":
            self.depth += 1
        if tag in ("p", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "li", "pre"):
            self.flush()
            self.cur = (tag, [])
        elif tag == "br" and self.cur:
            self.cur[1].append("\n")

    def handle_endtag(self, tag):
        if not self.inside:
            return
        if tag in ("script", "style"):
            self.skip -= 1
        if tag == "div":
            self.depth -= 1
            if self.depth == 0:
                self.flush()
                self.inside = False
        elif tag in ("p", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "li", "pre"):
            self.flush()

    def handle_data(self, data):
        if self.inside and not self.skip and self.cur:
            self.cur[1].append(data)

    def flush(self):
        if self.cur:
            t = re.sub(r"[ \t\r\f\v]+", " ", "".join(self.cur[1]))
            t = re.sub(r" ?\n ?", "\n", t).strip()
            if t:
                self.blocks.append((self.cur[0], t))
            self.cur = None


def parse_section(html, num):
    p = Prose()
    p.feed(html)
    p.flush()
    blocks = [b for b in p.blocks if not (b[0] == "h1" and re.fullmatch(r"Section\s+\S+", b[1]))]
    # leading bare number paragraph (e.g. "2" or "I")
    if blocks and re.fullmatch(r"[0-9IVXLCDMivxlcdm]+\.?", blocks[0][1]):
        blocks = blocks[1:]
    title = None
    if blocks and blocks[0][0] in ("h2", "h3", "h4", "h5", "h6") and not re.match(r"SECTION\b", blocks[0][1], re.I):
        title = blocks[0][1]
        blocks = blocks[1:]
    text = "\n\n".join(t for _, t in blocks)
    return title, text


def slug_sort_key(item):
    return item[1][0]


def process(n, parse_only=False):
    slug = BOOKS[n]
    nn = "%02d" % n
    sec = toc(slug)
    items = sorted(sec.items(), key=slug_sort_key)
    nums = [v[0] for _, v in items]
    dup = sorted({x for x in nums if nums.count(x) > 1})  # fixed up below for -N slugs
    units, failed = [], []
    for href, (num, label) in items:
        url = BASE + href
        name = href.rsplit("/", 1)[1]
        try:
            html = fetch(url, os.path.join(RAW, slug, name + ".html"))
            title, text = parse_section(html, num)
            ambiguous = False
            if re.fullmatch(r"section-[a-z]+-\d+", name):
                # site de-duplicated a repeated label (e.g. section-xxii-2). Take the next free
                # number if the sequence has a gap there; otherwise keep the label and flag it.
                prev = num
                if prev + 1 not in nums:
                    num = prev + 1
                else:
                    ambiguous = True
            if len(text) < 20:
                raise RuntimeError("empty text")
        except Exception as e:  # noqa
            failed.append("%s\t%s\t%s" % (nn, url, e))
            continue
        u = {"adhyaya": num, "verse": None, "granularity": "section",
             "sanskrit_lines": None, "english": text, "hindi": None,
             "word_meanings": None, "ref": url,
             "rights": "public domain (Ganguli d. 1908); transcription via " + HOST}
        if title and not re.match(r"SECTION\b", title, re.I):
            u["title"] = title
        if ambiguous:
            u["numbering_note"] = "site label duplicates the previous section and no free number fits; adhyaya is the site label"
        g = re.search(r"bhagavad-gita-chapter-([a-z]+)$", name)
        if g:  # site labels these Bhishma sections as Gita chapters
            u["sub_parva"] = "Bhagavad Gita"
            u["gita_chapter"] = roman(g.group(1))
        units.append(u)
    units.sort(key=lambda u: u["adhyaya"])
    have = {u["adhyaya"] for u in units}
    for k in range(1, max(have) + 1):
        if k not in have and not any("section %d " % k in f for f in failed):
            failed.append("%s\tsection %d \tnot listed in the site's table of contents (gap in site numbering)" % (nn, k))
    # sub_parva: from in-section headings only (never invented)
    for u in units:
        if u.get("title"):
            u["sub_parva"] = u["title"]
        if u.get("sub_parva") == "Bhagavad Gita":
            continue
        m = re.search(r"^\(([^()\n]*?Parva)[^()\n]*\)\s*$", u["english"][:300], re.M | re.I)
        if m:  # marker printed in the text itself, e.g. "(Chaitraratha Parva continued)"
            u["sub_parva"] = re.sub(r"\s+", " ", m.group(1)).strip()
    doc = {"source": "K. M. Ganguli, The Mahabharata (1883-96), via " + HOST,
           "parvan": n, "numbering": "vulgate", "book_slug": slug, "units": units}
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "trans_ganguli_%s.json" % nn), "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    chars = sum(len(u["english"]) for u in units)
    print("parvan %s: %d sections (expected %d), %d chars, %d failed, dup nums %s" % (
        nn, len(units), EXPECTED[n], chars, len(failed), dup), flush=True)
    return failed


def main():
    args = sys.argv[1:]
    only = []
    if "--parvan" in args:
        i = args.index("--parvan")
        only = [int(x) for x in args[i + 1:] if x.isdigit()]
    todo = only or sorted(BOOKS)
    allfailed = []
    for n in todo:
        allfailed += process(n)
    os.makedirs(OUT, exist_ok=True)
    fp = os.path.join(OUT, "trans_ganguli_failed.txt")
    if not only or allfailed:
        with open(fp, "w", encoding="utf-8") as f:
            f.write("\n".join(allfailed) + ("\n" if allfailed else ""))


if __name__ == "__main__":
    main()
