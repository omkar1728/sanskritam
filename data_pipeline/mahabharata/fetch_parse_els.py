#!/usr/bin/env python3
"""Fetch and parse enjoylearningsanskrit.com Mahabharata chapter pages.

Run: python3 -I fetch_parse_els.py [--parse-only] [--books 1,2]
One request per chapter page (each holds all verses), at most 1 req/s,
resumable (cached pages are skipped), stops on 403/429/captcha.
Raw pages are cached gzip-compressed (verbatim bytes).
"""
import gzip
import html
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__import__('os').environ.get('MBH_DIR', 'sources/mahabharata')).resolve()
RAW = ROOT / "raw" / "translations" / "els"
PARSED = ROOT / "parsed"
LOG = RAW / "fetch.log"
BASE = "https://enjoylearningsanskrit.com/scriptures/mahabharata"
UA = "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"
SOURCE = "enjoylearningsanskrit.com (translator not stated)"
RIGHTS = ("All rights reserved by the site; used at the user's explicit instruction "
          "for an internal study app; translator and method unstated, possibly machine-generated")
MIN_INTERVAL = 1.05
_last = [0.0]


def log(msg):
    line = time.strftime("%H:%M:%S ") + msg
    print(line, flush=True)
    RAW.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf8") as f:
        f.write(line + "\n")


class Blocked(Exception):
    pass


def http_get(url):
    wait = MIN_INTERVAL - (time.monotonic() - _last[0])
    if wait > 0:
        time.sleep(wait)
    _last[0] = time.monotonic()
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "text/html,application/xhtml+xml",
        "Accept-Encoding": "gzip", "Accept-Language": "en-US,en;q=0.5"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read()
            if r.headers.get("Content-Encoding") == "gzip":
                data = gzip.decompress(data)
            return r.status, data
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):
            raise Blocked(f"HTTP {e.code} for {url}")
        return e.code, b""


def chapter_path(b, c):
    return RAW / f"book{b:02d}_ch{c:03d}.html.gz"


def fetch_chapter(b, c):
    p = chapter_path(b, c)
    if p.exists():
        return True
    url = f"{BASE}/book-{b}/chapter-{c}/"
    for attempt in range(3):
        try:
            code, data = http_get(url)
        except Blocked:
            raise
        except Exception as e:  # network error
            log(f"ERR {url} {e!r} (attempt {attempt + 1})")
            time.sleep(5 * (attempt + 1))
            continue
        if code == 200:
            text = data.decode("utf8", "replace")
            low = text.lower()
            if "verse-wrapper" not in text:
                if "captcha" in low or "unusual traffic" in low or "cf-challenge" in low:
                    raise Blocked(f"captcha/challenge at {url}")
                log(f"NOVERSES {url}")
                return False
            tmp = p.with_suffix(".tmp")
            tmp.write_bytes(gzip.compress(data, 6))
            tmp.rename(p)
            return True
        if code == 404:
            log(f"404 {url}")
            return False
        log(f"HTTP {code} {url} (attempt {attempt + 1})")
        time.sleep(5 * (attempt + 1))
    return False


def book_chapter_counts(first_html):
    sel = re.search(r'<select id="book-select".*?</select>', first_html, re.S)
    counts = {}
    for m in re.finditer(r'<option value="2,(\d+),(\d+)"', sel.group(0) if sel else ""):
        counts[int(m.group(1))] = int(m.group(2))
    return counts


def get_counts():
    cache = RAW / "book_counts.json"
    if cache.exists():
        return {int(k): v for k, v in json.loads(cache.read_text()).items()}
    if not fetch_chapter(1, 1):
        raise SystemExit("cannot fetch book-1/chapter-1")
    txt = gzip.decompress(chapter_path(1, 1).read_bytes()).decode("utf8")
    counts = book_chapter_counts(txt)
    if len(counts) != 18:
        log(f"WARNING: found {len(counts)} books in selector: {counts}")
    cache.write_text(json.dumps(counts))
    return counts


# ---------------------------------------------------------------- parsing
TAG = re.compile(r"<[^>]+>")
BR = re.compile(r"<br\s*/?>", re.I)


def nfc(s):
    return unicodedata.normalize("NFC", s)


def clean_inline(s):
    s = TAG.sub("", s)
    s = html.unescape(s)
    return nfc(re.sub(r"\s+", " ", s).strip())


def parse_chapter(text, b, c):
    """Return (units, problems)."""
    units, problems = [], []
    parts = re.split(r'<div class="verse-wrapper', text)[1:]
    for blk in parts:
        link = re.search(
            r'href="[^"]*/book-%d/chapter-%d/verse-([^/"]+)/"' % (b, c), blk)
        deva = re.search(r'<div class="verse-devanagari">(.*?)</div>', blk, re.S)
        if not link or not link.group(1).isdigit() or not deva:
            problems.append(f"{BASE}/book-{b}/chapter-{c}/ block without parsable verse number/devanagari")
            continue
        lines = [clean_inline(x) for x in BR.split(deva.group(1))]
        lines = [x for x in lines if x]
        if not lines:
            problems.append(f"{BASE}/book-{b}/chapter-{c}/verse-{link.group(1)}/ empty devanagari")
            continue
        tr = re.search(r'<div class="verse-translations">(.*?)</div>\s*(?=<div class="single-verse|\s*$)',
                       blk, re.S)
        scope = tr.group(1) if tr else blk
        langs = {}
        for m in re.finditer(r'<div class="verse-language lang-(\w+)"[^>]*>(.*?)</div>', blk, re.S):
            body = re.sub(r'^\s*<span class="verse-number">.*?</span>', "", m.group(2), count=1, flags=re.S)
            t = clean_inline(body)
            if t and m.group(1) not in langs:
                langs[m.group(1)] = t
        units.append({
            "adhyaya": c,
            "verse": int(link.group(1)),
            "granularity": "verse",
            "sanskrit_lines": lines,
            "english": langs.get("en"),
            "hindi": langs.get("hi"),
            "word_meanings": None,
            "ref": f"{BASE}/book-{b}/chapter-{c}/verse-{link.group(1)}/",
            "rights": RIGHTS,
        })
    return units, problems


def parse_all(counts, only=None):
    PARSED.mkdir(parents=True, exist_ok=True)
    unparsed = []
    summary = {}
    for b in sorted(counts):
        if only and b not in only:
            continue
        units, nch = [], 0
        for c in range(1, counts[b] + 1):
            p = chapter_path(b, c)
            if not p.exists():
                unparsed.append(f"{BASE}/book-{b}/chapter-{c}/ (not fetched)")
                continue
            text = gzip.decompress(p.read_bytes()).decode("utf8", "replace")
            u, probs = parse_chapter(text, b, c)
            units += u
            unparsed += probs
            nch += 1
            if not u:
                unparsed.append(f"{BASE}/book-{b}/chapter-{c}/ (no verses parsed)")
        out = {"source": SOURCE, "parvan": b, "numbering": "ce", "units": units}
        (PARSED / f"trans_els_{b:02d}.json").write_text(
            json.dumps(out, ensure_ascii=False, indent=1), encoding="utf8")
        summary[b] = (nch, len(units), sum(1 for x in units if x["english"]),
                      sum(1 for x in units if x["hindi"]))
        log(f"PARSED parvan {b}: chapters={nch}/{counts[b]} verses={len(units)} "
            f"english={summary[b][2]} hindi={summary[b][3]}")
    if not only:
        (PARSED / "trans_els_unparsed.txt").write_text("\n".join(unparsed) + ("\n" if unparsed else ""),
                                                       encoding="utf8")
    return summary


def main():
    args = sys.argv[1:]
    only = None
    if "--books" in args:
        only = {int(x) for x in args[args.index("--books") + 1].split(",")}
    RAW.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    if "--parse-only" not in args:
        try:
            counts = get_counts()
            total = sum(n for b, n in counts.items() if not only or b in only)
            done = 0
            for b in sorted(counts):
                if only and b not in only:
                    continue
                for c in range(1, counts[b] + 1):
                    fetch_chapter(b, c)
                    done += 1
                    if done % 50 == 0:
                        log(f"progress {done}/{total} (book {b} ch {c}) elapsed {int(time.time() - t0)}s")
        except Blocked as e:
            log(f"STOPPED: blocked ({e}). Not continuing.")
            sys.exit(2)
        log(f"fetch finished in {int(time.time() - t0)}s")
    parse_all(get_counts(), only)
    log(f"done, total elapsed {int(time.time() - t0)}s")


if __name__ == "__main__":
    main()
