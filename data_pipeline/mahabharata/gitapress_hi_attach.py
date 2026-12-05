"""Attach Gita Press Hindi paragraphs (parsed/gitapress_hi_vol<N>.json) to Mahabharata rows. Used by build_mbh.py.

Rows are found only by the SANSKRIT: the OCR verse lines are compared with the critical (Smith) lines and, separately,
with the Southern (SARIT) lines of the parvan, and one monotone chain of matches is kept per stream. Printed verse
numbers are used only to decide which OCR Sanskrit a Hindi paragraph translates, never to choose a row.
"""
import collections
import importlib.util
import json
import random
import re
from difflib import SequenceMatcher
from pathlib import Path

_spec = importlib.util.spec_from_file_location("gitapress_hi_parse", str(Path(__file__).resolve().parent /
                                                                        "parse_gitapress_hi.py"))
P_ = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P_)

SOURCE = "Gita Press Hindi translation (Mahabharata, 6 volumes; archive.org OCR)"
LICENCE_HI = ("Gita Press translation scanned on archive.org; the item states no licence and copyright is unconfirmed. "
              "Personal use only; do not ship")
METHOD = "sanskrit_line_alignment_monotone"
FIELD = "hindi_translation_gitapress"   # already listed under "Hindi translation" by the reader

CAND_MIN = 0.70          # a line pair below this is not even a candidate for the chain
LINE_SIM = 0.80          # attach threshold per Sanskrit line (see _report.json calibration)
ROW_COVERAGE = 0.5       # share of the row's verse lines that must be matched at LINE_SIM
BLOCK_FRACTION = 0.5     # share of the paragraph's Sanskrit lines that must be in the chain
MIN_KEY = 14             # shorter keys (speaker lines, fragments) are not evidence
LEN_RATIO = (0.8, 5.0)   # Hindi characters per Sanskrit character
GRAM = 6
CAL_T = (0.70, 0.75, 0.80, 0.85, 0.90)


def quality(block):
    """Reasons why the paragraph is not safe to show as a translation (empty list = passes)."""
    why = [f for f in block["flags"] if f != "some_sanskrit_verse_numbers_unreadable"]
    if not block["range_ok"] and not why:
        why.append("covered_range_not_established")
    hi = block["hindi"]
    lines = hi.split("\n")
    body = [c for c in hi if not c.isspace()]
    letters = [c for c in body if c.isalpha() or "ऀ" <= c <= "ॿ"]
    marker = P_.MARKER.search(lines[-1])        # the closing marker may carry the OCR's half-verse sign ($, &)
    body_text = hi[:len(hi) - len(lines[-1]) + marker.start()] if marker else hi
    if any(not P_.hindi_line(x) and not P_.HI_WEAK.search(x)
           and len(re.findall(r"(?<!अत)(?<!पुन)(?<!प्राय)(?<!स्वत)[ःः:](?=\s|$)", x)) >= 2 for x in lines):
        why.append("sanskrit_leftover_line")
    if re.search(r"[A-Za-z]", hi):
        why.append("latin_letters")
    if re.search(r"[0-9=+<>_~^\\{}@#$%&]", re.sub(r"<(?=[ऀ-ॿ])|(?<=[ऀ-ॿ])[<5]", "", body_text)):
        why.append("junk_characters")
    if letters and sum(1 for c in letters if "ऀ" <= c <= "ॿ") / len(letters) < 0.97:
        why.append("low_devanagari_ratio")
    if len(body) < 15:
        why.append("too_short")
    if sum(1 for x in lines if P_.hindi_line(x)) / len(lines) < 0.5:
        why.append("too_few_hindi_lines")
    if not P_.hindi_line(lines[0]) and P_.END_DANDA.search(lines[0]) and not P_.HI_WEAK.search(lines[0]):
        why.append("starts_with_sanskrit_like_line")
    if any(P_.MARKER.search(x) and P_.parse_marker(x)["a"] is not None for x in lines[:-1]):
        why.append("inner_verse_marker")
    if any(P_.COLOPHON_SA.search(x) or P_.COLOPHON_HI.search(x) or "अध्याय पूरा" in x or re.search(r"[<5ऽ]\s*ध्याय|ध्याय[:ः]\s*$", x)
           for x in lines):
        why.append("chapter_colophon_or_heading")
    if any(P_.FOOTNOTE.search(x) for x in lines):
        why.append("footnote_like_line")
    sa = sum(len(x) for v in block["sanskrit"] for x in v["lines"]) + sum(len(x) for x in block["sanskrit_half_line"])
    if sa and not LEN_RATIO[0] <= len(hi) / sa <= LEN_RATIO[1]:
        why.append("length_ratio_out_of_range")
    return why


def ocr_stream(blocks, key_fn, speaker_re):
    """[(block index, key)] of every OCR Sanskrit line usable as evidence."""
    out = []
    for bi, b in enumerate(blocks):
        for v in b["sanskrit"]:
            for line in v["lines"]:
                if speaker_re.search(line.strip()):
                    continue
                k = key_fn(line)
                if len(k) >= MIN_KEY:
                    out.append((bi, k))
    return out


def ref_stream(docs, variant, key_fn, speaker_re):
    """[(doc index, key)] in build order, and the number of evidence lines per doc."""
    out, count = [], collections.Counter()
    for di, rc in enumerate(docs):
        t = rc["doc"]["text"][variant]
        if not t:
            continue
        kinds = t.get("kinds") or [None] * len(t["lines"])
        for line, kind in zip(t["lines"], kinds):
            if kind == "speaker" or speaker_re.search(line.strip()):
                continue
            k = key_fn(line)
            if len(k) >= MIN_KEY:
                out.append((di, k))
                count[di] += 1
    return out, count


class Index:
    def __init__(self, ref):
        self.ref = ref
        self.post = collections.defaultdict(list)
        for j, (_, k) in enumerate(ref):
            for g in {k[i:i + GRAM] for i in range(len(k) - GRAM + 1)}:
                self.post[g].append(j)

    def candidates(self, key, top=6):
        grams = {key[i:i + GRAM] for i in range(len(key) - GRAM + 1)}
        cnt = collections.Counter()
        for g in grams:
            p = self.post.get(g)
            if p and len(p) <= 60:
                cnt.update(p)
        need = max(2, len(grams) // 6)
        out = []
        for j, c in cnt.most_common(top):
            if c < need:
                break
            r = self.ref[j][1]
            if 2 * min(len(r), len(key)) / (len(r) + len(key)) < CAND_MIN:
                continue
            m = SequenceMatcher(None, key, r, autojunk=False)
            if m.quick_ratio() >= CAND_MIN:
                s = m.ratio()
                if s >= CAND_MIN:
                    out.append((j, s))
        return out


def chain(cands, n_ref):
    """Best monotone chain: strictly increasing in both OCR and reference position. cands[i] = [(j, sim)]."""
    tree = [(0.0, -1)] * (n_ref + 1)
    nodes = []     # (i, j, sim, previous node)
    best_all = (0.0, -1)
    for i, cs in enumerate(cands):
        new = []
        for j, s in cs:
            best, x = (0.0, -1), j            # best chain ending at a reference position < j
            while x > 0:
                if tree[x][0] > best[0]:
                    best = tree[x]
                x -= x & -x
            nodes.append((i, j, s, best[1]))
            new.append((j, best[0] + s - 0.65, len(nodes) - 1))
        for j, score, node in new:
            if score > best_all[0]:
                best_all = (score, node)
            x = j + 1
            while x <= n_ref:
                if score > tree[x][0]:
                    tree[x] = (score, node)
                x += x & -x
    out, node = [], best_all[1]
    while node >= 0:
        i, j, s, node = nodes[node]
        out.append((i, j, s))
    return out[::-1]


def dense(anchors, window=150, need=5):
    """Drop stray matches (formula lines elsewhere in the volume): keep anchors with enough close neighbours."""
    out = []
    for k, (i, j, s) in enumerate(anchors):
        near = sum(1 for i2, j2, _ in anchors[max(0, k - 40):k + 41] if abs(i2 - i) <= window and abs(j2 - j) <= window)
        if near - 1 >= need:
            out.append((i, j, s))
    return out


def place(blocks, docs, streams, ocr, min_dense=5):
    """Core gate. Returns (outcome per block index, accepted {doc index: {block index: detail}}, chains)."""
    anchors_by_block = collections.defaultdict(list)    # bi -> [(variant, doc, ref j, ocr i, sim)]
    chains = {}
    for variant, (ref, count, index) in streams.items():
        cands = [index.candidates(k) for _, k in ocr]
        ch = dense(chain(cands, len(ref)), need=min_dense)
        chains[variant] = ch
        for i, j, s in ch:
            anchors_by_block[ocr[i][0]].append((variant, ref[j][0], j, i, s))
    lines_in_block = collections.Counter(bi for bi, _ in ocr)
    why = {bi: quality(b) for bi, b in enumerate(blocks)}
    frac = {bi: len({a[3] for a in v}) / lines_in_block[bi] for bi, v in anchors_by_block.items()}
    good = {bi for bi in anchors_by_block if not why[bi] and frac[bi] >= BLOCK_FRACTION}
    # union coverage per row over all acceptable paragraphs (a long verse may be split over two paragraphs)
    cover = collections.defaultdict(dict)                # (doc, variant) -> {ref j: (sim, block)}
    for bi in sorted(good):
        for variant, di, j, _, s in anchors_by_block[bi]:
            if s >= LINE_SIM:
                cover[(di, variant)][j] = (s, bi)
    accepted = collections.defaultdict(dict)
    for (di, variant), js in cover.items():
        count = streams[variant][1][di]
        row_cov = len(js) / count
        if row_cov < ROW_COVERAGE:
            continue
        per_block = collections.defaultdict(list)
        for s, bi in js.values():
            per_block[bi].append(s)
        for bi, sims in per_block.items():
            if (variant == "southern_sarit" and docs[di]["kind"] == "critical"
                    and not any(a[0] == "critical_smith" and a[1] == di for a in anchors_by_block[bi])):
                continue    # only the row's interpolated Southern lines match, none of its critical verse
            d = {"variant": variant, "similarity": sum(sims) / len(sims), "row_line_coverage": row_cov,
                 "lines_matched": len(sims)}
            old = accepted[di].get(bi)
            if old is None or (d["row_line_coverage"], d["similarity"]) > (old["row_line_coverage"], old["similarity"]):
                accepted[di][bi] = d
    accepted = {di: v for di, v in accepted.items() if v}
    return {"anchors": anchors_by_block, "why": why, "fraction": frac, "lines": lines_in_block, "good": good}, \
        accepted, chains


def _share(xs, t):
    return round(sum(1 for x in xs if x >= t) / len(xs), 4) if xs else None


def calibrate(chains, streams, ocr, foreign_ocr, seed=1):
    """Measured similarity of chain matches against two controls."""
    cal = {}
    rnd = random.Random(seed)
    for variant, ch in chains.items():
        ref, _, index = streams[variant]
        sims = [s for _, _, s in ch]
        hist = collections.Counter(f"{min(int(s * 20), 19) / 20:.2f}" for s in sims)
        nxt = [SequenceMatcher(None, ocr[i][1], ref[j + 2][1], autojunk=False).ratio()
               for i, j, _ in ch if j + 2 < len(ref)]
        rand = [max((s for _, s in index.candidates(k)), default=0.0)
                for _, k in rnd.sample(foreign_ocr, min(3000, len(foreign_ocr)))]
        cal[variant] = {"chain_matches": len(sims), "chain_similarity_histogram": dict(sorted(hist.items())),
                        "chain_share_at_least": {str(t): _share(sims, t) for t in CAL_T},
                        "control_next_verse_share_at_least": {str(t): _share(nxt, t) for t in CAL_T},
                        "control_other_volume_best_candidate_share_at_least":
                            {str(t): _share(rand, t) for t in CAL_T},
                        "control_sample_sizes": {"next_verse": len(nxt), "other_volume": len(rand)}}
    return cal


def _item(b, d, rows, matched_lines, total_lines):
    a, z = b["verse_from"], b["verse_to"]
    rng = str(a) if a == z else f"{a}-{z}"
    if b["half"]:
        rng += f" and part of {z + 1}"
    note = (f"Unreviewed OCR. This paragraph translates printed verse(s) {rng} of the Gita Press (vulgate) edition; "
            "it is not necessarily a translation of this verse alone")
    if len(rows) > 1:
        note += f" (shown on {len(rows)} verses)"
    note += ". Licence unconfirmed: personal use only."
    item = {"unit_id": b["id"], "source": SOURCE, "source_url": P_.SOURCE_URL, "volume": b["vol"],
            "source_file_line": b["line_no"], "text": b["hindi"], "verse_ref": f"vol {b['vol']}, printed verses {rng}",
            "covered_verses": {"from": a, "to": z, "part_of_next": b["half"], "numbering": "Gita Press (vulgate)"},
            "covers_rows": rows, "sanskrit_lines_in_paragraph": total_lines,
            "sanskrit_lines_matched_in_parvan": matched_lines,
            "spans_beyond_this_verse": len(rows) > 1 or matched_lines < total_lines or b["half"] or a != z,
            "granularity": "paragraph", "method": d["method"], "match": d["method"],
            "similarity": round(d["similarity"], 4), "trust": "ok", "origin": "ocr", "review_status": "unreviewed",
            "ocr_note": "unreviewed OCR, not corrected", "ocr_flags": b["flags"], "note": note,
            "rights": LICENCE_HI, "licence_note": LICENCE_HI}
    for k in ("matched_text", "row_line_coverage"):
        if k in d:
            item[k] = d[k] if isinstance(d[k], str) else round(d[k], 4)
    return item


def _add(meanings, item):
    meanings[FIELD] = (meanings.get(FIELD) or []) + [item]


def attach(parsed, P, docs, folders, report, key_fn, speaker_re):
    """Mutates docs' and folders' meanings; writes parsed/gitapress_hi_placement_NN.json.
    Returns False if a paragraph in this parvan's region is unaccounted for. No input file = no change."""
    vol = next(v for v, ps in P_.VOLUME_PARVANS.items() if P in ps)
    path = parsed / f"gitapress_hi_vol{vol}.json"
    if not path.is_file():
        return True
    blocks = json.loads(path.read_text(encoding="utf-8"))["blocks"]
    streams = {}
    for variant in ("critical_smith", "southern_sarit"):
        ref, count = ref_stream(docs, variant, key_fn, speaker_re)
        streams[variant] = (ref, count, Index(ref))
    ocr = ocr_stream(blocks, key_fn, speaker_re)
    info, accepted, chains = place(blocks, docs, streams, ocr)
    summary = {"input": path.name, "thresholds": {"candidate": CAND_MIN, "line_similarity": LINE_SIM,
                                                  "row_line_coverage": ROW_COVERAGE,
                                                  "paragraph_line_fraction": BLOCK_FRACTION,
                                                  "hindi_per_sanskrit_chars": list(LEN_RATIO)}}
    other = vol % 6 + 1
    other_path = parsed / f"gitapress_hi_vol{other}.json"
    if other_path.is_file():
        ob = json.loads(other_path.read_text(encoding="utf-8"))["blocks"]
        foreign = ocr_stream(ob, key_fn, speaker_re)
        summary["calibration"] = calibrate(chains, streams, ocr, foreign)
        _, wrong, wrong_chains = place(ob, docs, streams, foreign)
        summary["control_wrong_volume_end_to_end"] = {
            "volume": other, "rows_that_would_get_hindi": len(wrong),
            "chain_matches": {k: len(v) for k, v in wrong_chains.items()}}

    # the region of the volume that belongs to this parvan
    anchored = sorted(info["anchors"])
    region = range(anchored[0], anchored[-1] + 1) if anchored else range(0)
    rows_of = collections.defaultdict(list)
    for di in sorted(accepted):
        for bi in accepted[di]:
            rows_of[bi].append(di)
    for di in sorted(accepted):
        rc = docs[di]
        for bi in sorted(accepted[di]):
            d = {**accepted[di][bi], "method": METHOD}
            d["matched_text"] = d.pop("variant")
            _add(rc["doc"]["meanings"], _item(blocks[bi], d, [docs[x]["id"] for x in rows_of[bi]],
                                              len({a[3] for a in info["anchors"][bi]}), info["lines"][bi]))
    placement, outcomes, reasons = [], collections.Counter(), collections.Counter()
    for bi in region:
        b = blocks[bi]
        rec = {"id": b["id"], "line_no": b["line_no"], "verse_from": b["verse_from"], "verse_to": b["verse_to"]}
        why = info["why"][bi]
        strong = [a for a in info["anchors"].get(bi, []) if a[4] >= LINE_SIM]
        if bi in rows_of:
            rec.update(outcome="attached", rows=[docs[x]["id"] for x in rows_of[bi]])
        elif why:
            rec.update(outcome="quarantined", reasons=why)
            reasons.update(why)
        elif bi in info["good"] and strong:
            fk = collections.Counter(docs[a[1]]["fk"] for a in strong).most_common(1)[0][0]
            fm = folders[fk]
            d = {"method": "chapter_level_row_gate_not_met", "similarity": sum(a[4] for a in strong) / len(strong)}
            _add(fm["meanings"], _item(b, d, [], len({a[3] for a in info["anchors"][bi]}), info["lines"][bi]))
            rec.update(outcome="chapter_level", folder=fm["did"])
        else:
            rec.update(outcome="unplaced", reasons=["sanskrit_match_too_weak"])
        outcomes[rec["outcome"]] += 1
        placement.append(rec)

    crit = [rc for rc in docs if rc["kind"] == "critical"]
    south = [rc for rc in docs if rc["kind"] != "critical"]
    has = lambda rc: bool(rc["doc"]["meanings"].get(FIELD))  # noqa: E731
    out_ids = {i["unit_id"] for rc in docs for i in rc["doc"]["meanings"].get(FIELD) or []}
    chap_ids = {i["unit_id"] for fm in folders.values() for i in fm["meanings"].get(FIELD) or []}
    ok = (len(placement) == len(region) == sum(outcomes.values()) and len(out_ids) == outcomes["attached"]
          and len(chap_ids) == outcomes["chapter_level"])
    summary.update(paragraphs_in_region=len(region), outcomes=dict(sorted(outcomes.items())),
                   quarantine_reasons=dict(reasons.most_common()),
                   coverage={"critical_rows_with_hindi": sum(map(has, crit)), "critical_rows": len(crit),
                             "southern_only_rows_with_hindi": sum(map(has, south)), "southern_only_rows": len(south)},
                   placement_file=f"gitapress_hi_placement_{P:02d}.json",
                   region_volume_lines=[blocks[region[0]]["line_no"], blocks[region[-1]]["line_no"]] if region else None,
                   accounted_ok=bool(ok), licence_note=LICENCE_HI)
    (parsed / f"gitapress_hi_placement_{P:02d}.json").write_text(
        json.dumps({"parvan_number": P, "volume": vol, "paragraphs": placement}, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8")
    report["hindi_gitapress"] = summary
    return bool(ok)
