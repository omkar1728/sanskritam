"""Split Itihasa (M. N. Dutt) Mahabharata pairs into canonical parvans.

Run: python3 -I data_pipeline/mahabharata/split_itihasa.py
Boundaries: the dataset's chapter counter (cleaned: O->0) restarts at 1 once per
parvan (18 restarts in book order).  Each restart segment is then verified
against the Southern-text SARIT verses by char-trigram retrieval + difflib on
sampled pairs, and the segment's parvan is taken from that vote (not from the
heading).  Segments whose vote is not unanimous-ish or which collide are fatal.
"""
import json, re, sys, unicodedata, difflib
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__import__('os').environ.get('MBH_DIR', 'sources/mahabharata')).resolve()
P = ROOT / "parsed"
SRC = "Itihasa (rahular/itihasa), English by M. N. Dutt"
RIGHTS = ("HF card apache-2.0; repo states no licence; translation by M. N. Dutt (public domain) "
          "but the dataset's own licence is unverified")


def norm(s):
    s = unicodedata.normalize("NFC", s)
    return re.sub(r"[^ऀ-ॿ]|[।॥०-९‌‍]", "", re.sub(r"\s+", "", s)).replace("ँ", "ं")


def tri(s):
    return {s[i:i + 3] for i in range(len(s) - 2)}


def clean_ch(s):
    t = str(s).strip().replace("O", "0").replace("o", "0")
    return int(t) if re.fullmatch(r"\d+", t) else None


def main():
    pairs = json.load(open(P / "trans_itihasa_pairs.json"))
    # ---- SARIT index
    verses = []  # (parvan, adhyaya, normtext)
    for n in range(1, 19):
        d = json.load(open(P / f"sarit_{n:02d}.json"))
        canon = d.get("parvan_by_content_n", d["parvan_n_xml"])
        for a in d["adhyayas"]:
            for u in a["units"]:
                if u.get("kind") == "verse":
                    t = norm(" ".join(u["lines"]))
                    if len(t) > 12:
                        verses.append((canon, a["adhyaya"], t))
    post = defaultdict(list)
    vt = []
    for i, (_, _, t) in enumerate(verses):
        ts = tri(t)
        vt.append(ts)
        for g in ts:
            post[g].append(i)
    post = {g: l for g, l in post.items() if len(l) <= 1500}

    def match(text):
        t = norm(text)
        ts = tri(t)
        if len(t) < 15:
            return None
        c = Counter()
        for g in ts:
            for i in post.get(g, ()):
                c[i] += 1
        best = None
        for i, _ in c.most_common(5):
            r = difflib.SequenceMatcher(None, t, verses[i][2], autojunk=False).ratio()
            if best is None or r > best[0]:
                best = (r, verses[i][0], verses[i][1])
        return best

    # ---- segments by chapter restart
    unplaced = []
    segs, prev = [], None
    for k, x in enumerate(pairs):
        c = clean_ch(x["chapter"])
        if c is None or not x.get("sanskrit") or not x.get("english"):
            unplaced.append({"index": x["index"], "volume": x["volume"], "chapter": x["chapter"],
                             "reason": "unparseable chapter" if c is None else "empty sanskrit/english"})
            continue
        if prev is None or c < prev:
            segs.append([])
        segs[-1].append(k)
        prev = c
    print("segments:", len(segs), [len(s) for s in segs])
    if len(segs) != 18:
        sys.exit("expected 18 chapter-restart segments")

    # ---- verify each segment by sampling its interior (>=60 pairs from each edge excluded)
    W = 60
    seg_parvan = []
    for si, s in enumerate(segs):
        inner = s[W:-W] if len(s) > 3 * W else s
        sample = inner[::max(1, len(inner) // 60)]
        votes, sims = Counter(), []
        for k in sample:
            m = match(pairs[k]["sanskrit"])
            if m and m[0] >= 0.6:
                votes[m[1]] += 1
                sims.append(m[0])
        top, cnt = votes.most_common(1)[0]
        frac = cnt / max(1, sum(votes.values()))
        print(f"seg {si+1}: pairs={len(s)} votes={dict(votes)} sampled={len(sample)} agree={frac:.2f} "
              f"median_sim={sorted(sims)[len(sims)//2]:.2f}")
        if frac < 0.85 or cnt < 0.5 * len(sample):
            sys.exit(f"segment {si+1} not verified")
        seg_parvan.append(top)
    if sorted(seg_parvan) != list(range(1, 19)) or seg_parvan != sorted(seg_parvan):
        sys.exit(f"parvan assignment not 1..18 in book order: {seg_parvan}")

    # ---- boundary refinement: Dutt's chapter restarts do not coincide exactly with
    # the Southern-text parvan edges, so re-place pairs near each boundary one by one.
    final = {}  # pair list position -> (parvan, moved)
    for si, s in enumerate(segs):
        for k in s:
            final[k] = (seg_parvan[si], False)
    for si in range(17):
        L, R = segs[si][-W:], segs[si + 1][:W]
        pl, pr = seg_parvan[si], seg_parvan[si + 1]
        win = L + R
        lab = []
        for k in win:
            m = match(pairs[k]["sanskrit"])
            lab.append(m[1] if m and m[0] >= 0.6 else None)
        # cut c: window[:c] -> pl, window[c:] -> pr ; minimise labelled conflicts
        best = min(range(len(win) + 1), key=lambda c: (
            sum(1 for j in range(c) if lab[j] not in (None, pl)) +
            sum(1 for j in range(c, len(win)) if lab[j] not in (None, pr)), abs(c - W)))
        for j, k in enumerate(win):
            side = pl if j < best else pr
            if lab[j] is not None and lab[j] != side:
                unplaced.append({"index": pairs[k]["index"], "volume": pairs[k]["volume"],
                                 "chapter": pairs[k]["chapter"],
                                 "reason": f"boundary window: matches parvan {lab[j]} but sits on parvan {side} side of cut"})
                final[k] = (None, False)
                continue
            if lab[j] is None:
                prv = next((lab[t] for t in range(j - 1, -1, -1) if lab[t] is not None), None)
                nxt = next((lab[t] for t in range(j + 1, len(win)) if lab[t] is not None), None)
                if not (prv == nxt == side):
                    unplaced.append({"index": pairs[k]["index"], "volume": pairs[k]["volume"],
                                     "chapter": pairs[k]["chapter"],
                                     "reason": "boundary window: no Sanskrit match >=0.6 and neighbours disagree"})
                    final[k] = (None, False)
                    continue
            final[k] = (side, side != seg_parvan[next(i for i, g in enumerate(segs) if k in set(g))] if False else (j < best) != (k in set(L)))
        print(f"boundary {pl}|{pr}: cut shifted by {best - W} pairs from chapter restart")
    # ---- write
    out = defaultdict(list)
    for k in sorted(final):
        par, moved = final[k]
        if par is None:
            continue
        x = pairs[k]
        out[par].append({
            "adhyaya": None if moved else clean_ch(x["chapter"]),
            "verse": None if moved else x.get("verse_in_chapter"),
            "granularity": "verse", "sanskrit_lines": [x["sanskrit"]], "english": x["english"],
            "hindi": None, "word_meanings": None,
            "ref": f"itihasa {x['volume']} chapter-{x['chapter']} index-{x['index']}",
            "rights": RIGHTS})
    for n in range(1, 19):
        json.dump({"source": SRC, "parvan": n, "numbering": "vulgate", "units": out[n]},
                  open(P / f"trans_itihasa_{n:02d}.json", "w"), ensure_ascii=False, indent=1)
    json.dump(unplaced, open(P / "trans_itihasa_unplaced.json", "w"), ensure_ascii=False, indent=1)
    print("placed per parvan:", {n: len(out[n]) for n in range(1, 19)}, "unplaced:", len(unplaced))


main()
