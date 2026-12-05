"""M. N. Dutt's 1897 prose Harivamsha (Project Gutenberg 61937): map its chapters to our CE adhyayas.

Dutt prints no Sanskrit and follows a vulgate chapter division, so nothing is attached by chapter or verse number.
Two independent pieces of evidence, both from proper names (compared as consonant skeletons):
  A  Dutt chapter against the IAST text of every CE adhyaya (direct, uses no Gita Press data);
  B  Dutt chapter against the Hindi of every Gita Press scan chapter; the scan chapter is tied to CE adhyayas by
     the Sanskrit line alignment (hv_gitapress), and Dutt's chapter order must also fit a monotone alignment.
A chapter is attached (adhyaya level only) when A and B point to the same CE adhyaya with clear margins.
"""
import collections
import math
import random
import re
import unicodedata

import hv_gitapress as G

SOURCE = "M. N. Dutt, A Prose English Translation of Harivamsha (1897), Project Gutenberg #61937"
LICENCE = "Public domain in the USA (Project Gutenberg #61937; PG terms apply to the PG file)"
# three headings are printed irregularly: "CHAPTER. XII.", "CHAPTER LXXI.<note> ...", "CHAPTER XXXIX TITLE"
CHAPTER_RE = re.compile(r"^CHAPTER\.? ([IVXLC.]+?)(?:\.[⁰¹²³⁴⁵⁶⁷⁸⁹]*|(?= ))\s*(.*)$")
FOOT_RE = re.compile(r"^\s{2,}[⁰¹²³⁴⁵⁶⁷⁸⁹]+ ")
SUPER_RE = re.compile(r"[⁰¹²³⁴⁵⁶⁷⁸⁹]+")

MARGIN_A, MARGIN_B = 1.10, 1.15      # best score / best score of a non-neighbouring rival
MIN_LINES = 8                        # a scan chapter must share this many chained CE lines with the adhyaya
MIN_NAMES = 6
ANCHOR_REACH = 10                    # chapters searched on each side for an anchor of the locked-order tier
ORDER_ONLY = {"name_match_to_scan_disagrees_with_chapter_order", "scan_margin_too_small"}


# ---------------------------------------------------------------- parsing
def parse_dutt(text):
    lines = text.replace("\r", "").split("\n")
    start = next((i for i, x in enumerate(lines) if x.startswith("*** START OF")), -1) + 1
    end = next((i for i, x in enumerate(lines) if x.startswith("*** END OF")), len(lines))
    heads = [i for i in range(start, end) if CHAPTER_RE.match(lines[i])]
    out = []
    for n, i in enumerate(heads):
        j = heads[n + 1] if n + 1 < len(heads) else end
        m = CHAPTER_RE.match(lines[i])
        title, k = [SUPER_RE.sub("", m.group(2)).strip()], i + 1
        while k < j and lines[k].strip():
            title.append(lines[k].strip())
            k += 1
        paras, cur, in_note = [], [], False
        for line in lines[k:j]:
            if FOOT_RE.match(line):
                in_note = True
                continue
            if in_note:
                if not line.strip() or line.startswith("    "):
                    continue
                in_note = False
            if line.strip() in ("THE END.", "THE END"):
                continue
            if line.strip():
                cur.append(line.strip())
            elif cur:
                paras.append(" ".join(cur))
                cur = []
        if cur:
            paras.append(" ".join(cur))
        out.append({"index": n, "printed_label": m.group(1), "title": " ".join(x for x in title if x),
                    "text": SUPER_RE.sub("", "\n\n".join(paras)), "source_line": i + 1})
    return out


# ---------------------------------------------------------------- name skeletons
DEV = {}
for _chars, _t in (("कखगघ", "k"), ("चछजझ", "c"), ("टठडढतथदध", "t"), ("पफबभव", "p"), ("म", "m"), ("य", "y"),
                   ("रऋॠृॄ", "r"), ("लळ", "l"), ("शषस", "s"), ("ह", "h")):
    for _c in _chars:
        DEV[_c] = _t
LAT = {"k": "k", "g": "k", "q": "k", "c": "c", "j": "c", "t": "t", "d": "t", "p": "p", "b": "p", "f": "p",
       "v": "p", "w": "p", "m": "m", "y": "y", "r": "r", "l": "l", "s": "s", "z": "s", "x": "ks", "h": "h"}


def _squeeze(s):
    return re.sub(r"(.)\1+", r"\1", s)


def dev_skel(word):
    return _squeeze("".join(DEV.get(c, "") for c in unicodedata.normalize("NFD", word)))


def lat_skel(word):
    """Latin (Dutt's spelling or IAST) -> the same classes. Nasals other than m are dropped on both sides."""
    s = word.lower().replace("ṃ", "").replace("ṁ", "").replace("ḥ", "")
    s = s.replace("ś", "s").replace("ṣ", "s").replace("ç", "s")
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    s = re.sub(r"([kgcjtdpbs])h+", r"\1", s)
    return _squeeze("".join(LAT.get(c, "") for c in s))


NOT_NAMES = set("the then thus they there that this those these when where while what which having hearing hear "
                "chapter said saying being after before behold know seeing some such their and but for with from "
                "his her him she you your thou thee thy are was were all one two also again now once god gods lord "
                "king kings sir great holy english sanskrit text word literally means name here other others "
                "therefore however formerly thereupon like even upon unto into who how why not".split())


def dutt_names(text):
    """Distinct skeletons of capitalised words (proper names and Sanskrit terms)."""
    out = set()
    for w in re.findall(r"\b[A-ZĀ-ſ][a-zà-ſḀ-ỿ]{3,}", text):
        if w.lower() not in NOT_NAMES:
            k = lat_skel(w)
            if len(k) >= 3:
                out.add(k)
    return out


def score_matrix(chapter_names, docs):
    """chapter_names: list of sets; docs: {key: skeleton string, words separated by spaces}.
    -> list of {key: score in 0..1}: cosine of the idf-weighted name-presence vectors, so that long documents,
    which contain more names of any chapter, are not favoured."""
    vocab = set().union(*chapter_names) if chapter_names else set()
    where = {n: {k for k, d in docs.items() if n in d} for n in vocab}
    idf = {n: math.log(len(docs) / len(w)) for n, w in where.items() if w}
    weight = collections.defaultdict(float)
    for n, w in idf.items():
        for k in where[n]:
            weight[k] += w * w
    out = []
    for names in chapter_names:
        total = sum(idf.get(n, 0.0) ** 2 for n in names)
        sc = collections.defaultdict(float)
        for n in names:
            for k in where.get(n, ()):
                sc[k] += idf[n] ** 2
        out.append({k: sc.get(k, 0.0) / math.sqrt(total * weight[k]) if total and weight[k] else 0.0 for k in docs})
    return out


def margin(scores, best, same):
    rival = max((v for k, v in scores.items() if not same(k, best)), default=0.0)
    return scores[best] / rival if rival else 99.0


def monotone_assign(matrix, keys):
    """Non-decreasing assignment chapter -> position in keys maximising total score."""
    if not matrix or not keys:
        return []
    m = len(keys)
    prev = [matrix[0][k] for k in keys]
    back = []
    for row in matrix[1:]:
        best, arg, cur, bp = -1.0, 0, [], []
        for j, k in enumerate(keys):
            if prev[j] > best:
                best, arg = prev[j], j
            cur.append(best + row[k])
            bp.append(arg)
        prev = cur
        back.append(bp)
    j = max(range(m), key=prev.__getitem__)
    path = [j]
    for bp in reversed(back):
        j = bp[j]
        path.append(j)
    return [keys[j] for j in reversed(path)]


def segment_links(ctx):
    """scan chapter -> Counter(CE adhyaya -> chained CE lines)."""
    links = collections.defaultdict(collections.Counter)
    for v in ctx["verses"]:
        for i in v["line_ids"]:
            if i in ctx["chain"] and ctx["chain"][i][1] >= 0.75:
                links[ctx["sa"][ctx["chain"][i][0]]["seg"]][v["adh"]] += 1
    return links


def locked(anchors, i, offset):
    """True when a strictly verified chapter on each side, within reach, has the same Dutt-to-scan chapter offset."""
    before = [j for j in anchors if 0 < i - j <= ANCHOR_REACH]
    after = [j for j in anchors if 0 < j - i <= ANCHOR_REACH]
    return bool(before and after) and anchors[max(before)] == offset == anchors[min(after)]


def map_dutt(text, units, ctx, report):
    chapters = parse_dutt(text)
    names = [dutt_names(c["title"] + " " + c["text"]) for c in chapters]
    ce_docs = collections.defaultdict(list)
    for u in units:
        if u["kind"] == "verse" and u["adhyaya"]:
            for p in u["padas_iast"]:
                ce_docs[u["adhyaya"]].extend(lat_skel(w) for w in p.split())
    ce_docs = {a: " ".join(w) for a, w in ce_docs.items()}
    seg_docs = {s: " ".join(dev_skel(w) for p in ps for w in G.DEV_WORD.findall(p["text"]))
                for s, ps in ctx["by_seg"].items() if sum(len(p["text"]) for p in ps) >= 800}
    seg_keys = sorted(seg_docs)
    A = score_matrix(names, ce_docs)
    B = score_matrix(names, seg_docs)
    path = monotone_assign(B, seg_keys)
    links = segment_links(ctx)
    adh_lines = collections.Counter()
    for v in ctx["verses"]:
        adh_lines[v["adh"]] += sum(len(k) >= G.MIN_KEY for k in v["keys"])

    out, accepted = collections.defaultdict(list), []
    rows = []
    for i, ch in enumerate(chapters):
        row = {**ch, "names_used": len(names[i]), "mapped_adhyayas": [], "decision": "unmapped", "why": []}
        rows.append(row)
        if not seg_keys:
            row["why"].append("no_scan_chapters")
            continue
        a_best = max(A[i], key=A[i].get)
        b_best = max(B[i], key=B[i].get)
        g = path[i]
        link = links.get(g, collections.Counter())
        targets = [a for a, n in link.most_common() if n >= MIN_LINES and a]
        row["evidence"] = {
            "direct_best_adhyaya": a_best, "direct_score": round(A[i][a_best], 3),
            "direct_margin": round(margin(A[i], a_best, lambda x, y: x == y), 3),
            "scan_best_chapter": b_best, "scan_monotone_chapter": g, "scan_score": round(B[i][g], 3),
            "scan_margin": round(margin(B[i], g, lambda x, y: x == y), 3),
            "scan_chapter_ce_lines": {str(a): n for a, n in link.most_common(4)}}
        if len(names[i]) < MIN_NAMES:
            row["why"].append("too_few_names")
        if b_best != g:
            row["why"].append("name_match_to_scan_disagrees_with_chapter_order")
        elif row["evidence"]["scan_margin"] < MARGIN_B:
            row["why"].append("scan_margin_too_small")
        if not targets:
            row["why"].append("scan_chapter_has_no_sanskrit_link_to_ce")
        elif a_best not in targets:
            row["why"].append("direct_ce_match_disagrees")
        elif row["evidence"]["direct_margin"] < MARGIN_A:
            row["why"].append("direct_margin_too_small")

    anchors = {r["index"]: r["evidence"]["scan_monotone_chapter"] - r["index"]
               for r in rows if "evidence" in r and not r["why"]}
    for i, row in enumerate(rows):
        if "evidence" not in row:
            continue
        ev, tier = row["evidence"], "two_independent_name_routes"
        if row["why"]:
            offset = ev["scan_monotone_chapter"] - i
            if not (set(row["why"]) <= ORDER_ONLY and locked(anchors, i, offset)):
                continue
            a_best = ev["direct_best_adhyaya"]
            link = links.get(ev["scan_monotone_chapter"], collections.Counter())
            if link.get(a_best, 0) < MIN_LINES or ev["direct_margin"] < MARGIN_A:
                continue
            tier = "direct_names_plus_locked_chapter_order"
        a_best = ev["direct_best_adhyaya"]
        link = links.get(ev["scan_monotone_chapter"], collections.Counter())
        targets = [a for a, n in link.most_common() if n >= MIN_LINES and a]
        # attach to the adhyaya both routes name, plus a further one only if most of that adhyaya sits in this chapter
        mapped = [a_best] + [a for a in targets if a != a_best and link[a] >= 0.6 * adh_lines[a]]
        ch = chapters[i]
        row.update(decision="mapped", mapped_adhyayas=sorted(mapped), tier=tier, strict_route_failures=row["why"],
                   why=[])
        accepted.append((i, a_best, tier))
        for a in mapped:
            share = round(min(1.0, link[a] / (adh_lines[a] or 1)), 3)
            out[str(a)].append({
                "source": SOURCE, "text": ch["text"], "title": ch["title"],
                "verse_ref": f"Dutt chapter {ch['printed_label']} (file chapter {i + 1}); whole vulgate chapter, "
                             f"its scan counterpart holds about {round(share * 100)}% of this adhyaya's lines",
                "granularity": "adhyaya", "match": tier, "method": tier, "similarity": ev["direct_score"],
                "evidence": ev, "ce_lines_of_this_adhyaya_in_scan_chapter": share,
                "chapter_also_covers_adhyayas": sorted(set(targets) - {a}),
                "trust": tier, "review_status": "unreviewed",
                "provenance": "vulgate chapter: may contain passages absent from the Critical Edition and may not "
                              "cover the whole CE adhyaya", "licence_note": LICENCE})

    rng = random.Random(5)
    adhs = sorted(ce_docs)
    ctrl = collections.defaultdict(list)
    for i, a, _ in accepted:
        ctrl["mapped"].append(A[i][a])
        ctrl["next_adhyaya"].append(A[i].get(a + 1, 0.0))
        ctrl["previous_adhyaya"].append(A[i].get(a - 1, 0.0))
        ctrl["random_adhyaya"].append(A[i][rng.choice([x for x in adhs if x != a])])
    order = [a for _, a, _ in accepted]
    report["dutt"] = {
        "chapters_in_file": len(chapters), "chapters_mapped": len(accepted),
        "chapters_by_tier": dict(collections.Counter(t for _, _, t in accepted)),
        "adhyayas_with_english": len(out), "ce_adhyayas": len(adhs),
        "thresholds": {"direct_margin": MARGIN_A, "scan_margin": MARGIN_B, "min_chained_lines": MIN_LINES},
        "unmapped_reasons": dict(collections.Counter(w for r in rows for w in r["why"])),
        "direct_name_score_means": {k: round(sum(v) / len(v), 3) for k, v in ctrl.items()},
        "mapped_order_inversions": sum(1 for x, y in zip(order, order[1:]) if y < x),
        "mapping": {str(r["index"] + 1): r["mapped_adhyayas"] for r in rows if r["mapped_adhyayas"]}}
    return {k: {"english_translation": out[k]} for k in sorted(out, key=int)}, rows
