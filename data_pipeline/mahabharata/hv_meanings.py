#!/usr/bin/env python3
"""Harivamsha meanings: Gita Press Hindi (per verse) and M. N. Dutt 1897 English (per adhyaya).

Usage (from the repo root): python3 -I data_pipeline/mahabharata/hv_meanings.py sources/mahabharata [--samples DIR]
Reads  parsed/hv_main.json, raw/translations/gitapress_hv_hi/harivansh_djvu.txt,
       raw/translations/dutt_hv/61937-0.txt   (downloads: hv_fetch.sh; untrusted, read only)
Writes parsed/hv_meanings.json          {"verses": {id: meanings}, "adhyayas": {"N": meanings}}
       parsed/hv_meanings_report.json
       parsed/hv_dutt_chapters.json     every Dutt chapter with its mapping decision (unmapped ones are kept)
See HARIVAMSHA_MEANINGS.md for the rules.
"""
import argparse
import collections
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))   # -I drops the script directory
import hv_dutt as D          # noqa: E402
import hv_gitapress as G     # noqa: E402

HI_SOURCE = "Gita Press Harivamsha Purana, Hindi (archive.org item harivansh-puran-gita-press, OCR, unverified)"
HI_LICENCE = ("Gita Press translation; the archive.org uploader labels the scan CC BY-NC-ND 4.0, rights holder not "
              "confirmed. Personal use only, do not ship")
LINE_MIN, VERSE_MIN = 0.65, 0.75


def load_verses(parsed):
    units = json.loads((parsed / "hv_main.json").read_text(encoding="utf-8"))
    ce_keys, verses = [], []
    for u in units:
        if u["kind"] != "verse":
            continue
        ids, ks = [], []
        for line in u["lines_devanagari"]:
            ids.append(len(ce_keys))
            ce_keys.append(G.key(line))
            ks.append(ce_keys[-1])
        verses.append({"id": u["id"], "adh": u["adhyaya"], "line_ids": ids, "keys": ks})
    return verses, ce_keys


def gate_verse(v, ce_keys, chain, sa, by_seg):
    """-> (paragraph indices objects, line similarities, scan verse numbers) or (None, reason)."""
    use = [i for i in v["line_ids"] if len(ce_keys[i]) >= G.MIN_KEY]
    if not use:
        return None, "no_line_long_enough_for_evidence"
    if not any(i in chain for i in use):
        return None, "no_sanskrit_match"
    if not all(i in chain for i in use):
        return None, "some_lines_unmatched"
    sims = [chain[i][1] for i in use]
    if min(sims) < LINE_MIN or sum(sims) / len(sims) < VERSE_MIN:
        return None, "below_similarity_threshold"
    paras, nos = [], []
    for i in use:
        s = sa[chain[i][0]]
        if s["no"] is None:
            return None, "scan_verse_number_unreliable"
        found = G.find_paragraphs(by_seg, s["seg"], s["no"], s["line"])
        if not found:
            return None, "no_hindi_paragraph_for_scan_verse"
        if len(found) > 1:
            return None, "ambiguous_hindi_paragraph"
        if found[0]["defects"]:
            return None, "hindi_paragraph_rejected"
        nos.append(s["no"])
        if found[0] not in paras:
            paras.append(found[0])
    if max(nos) - min(nos) > len(use) or len(paras) > 2 or (len(paras) == 2 and paras[0]["b"] + 1 != paras[1]["a"]):
        return None, "lines_spread_over_unrelated_scan_verses"
    return (paras, sims, sorted(set(nos))), None


def has_our_sanskrit(hindi, ce_keys_near):
    """True if a nearby line of our Sanskrit text is (almost) contained in the Hindi paragraph (OCR leftover)."""
    h = G.key(hindi)
    for k in ce_keys_near:
        if len(k) >= 24:
            gs = G.grams(k, 6)
            if gs and sum(x in h for x in gs) / len(gs) > 0.6:
                return True
    return False


def hindi_meanings(parsed, ocr_path, report):
    verses, ce_keys = load_verses(parsed)
    lines = ocr_path.read_text(encoding="utf-8").split("\n")
    sa, paras, stats = G.parse_ocr(lines, G.ce_matcher(ce_keys))
    ocr_keys = [s["key"] for s in sa]
    chain = G.monotone_chain(G.candidate_pairs(ce_keys, ocr_keys))
    by_seg = collections.defaultdict(list)
    for p in paras:
        by_seg[p["seg"]].append(p)
    got, rejected = {}, collections.Counter()
    for n, v in enumerate(verses):
        res, why = gate_verse(v, ce_keys, chain, sa, by_seg)
        if res:
            near = [k for w in verses[max(0, n - 2):n + 3] for k in w["keys"]]
            if any(has_our_sanskrit(p["text"], near) for p in res[0]):
                res, why = None, "sanskrit_leftover_in_hindi"
        if res:
            got[v["id"]] = res
        else:
            rejected[why] += 1
    users = collections.Counter(id(p) for ps, _, _ in got.values() for p in ps)
    out = {}
    for v in verses:
        if v["id"] not in got:
            continue
        ps, sims, nos = got[v["id"]]
        score = round(sum(sims) / len(sims), 3)
        items = []
        for p in ps:
            rng = str(p["a"]) if p["a"] == p["b"] else f"{p['a']}-{p['b']}"
            wider = users[id(p)] > 1 or p["a"] < min(nos) or p["b"] > max(nos)
            items.append({
                "source": HI_SOURCE, "text": p["text"], "verse_ref": f"scan shloka {rng}",
                "scan_shloka_range": [p["a"], p["b"]], "scan_shlokas_matched": nos,
                "scan_lines": [p["line_start"], p["line_end"]], "spans_beyond_this_verse": bool(wider),
                "method": "sanskrit_line_alignment_monotone", "match": "sanskrit_line_alignment_monotone",
                "similarity": score, "line_similarities": [round(x, 3) for x in sims],
                "trust": "ok_sanskrit_gate", "review_status": "unreviewed",
                "provenance": "OCR, unverified and unreviewed; uncorrected", "licence_note": HI_LICENCE})
        out[v["id"]] = {"hindi_translation": items}

    # independent measurement of the Sanskrit -> Hindi paragraph link (not used by the gate)
    good = [p for p in paras if not p["defects"]]
    index = {id(p): i for i, p in enumerate(good)}
    rng_ = random.Random(11)
    wins, ov = collections.Counter(), collections.defaultdict(float)
    ids = rng_.sample(sorted(got), min(1500, len(got)))
    vmap = {v["id"]: v for v in verses}
    for vid in ids:
        ps = got[vid][0]
        own = G.name_overlap(vmap[vid]["keys"], " ".join(p["text"] for p in ps))
        ov["attached"] += own
        i = index[id(ps[-1])]
        others = {"next_paragraph": good[min(i + 1, len(good) - 1)], "previous_paragraph": good[max(index[id(ps[0])] - 1, 0)],
                  "paragraph_5_later": good[min(i + 5, len(good) - 1)], "random_paragraph": rng_.choice(good)}
        for name, p in others.items():
            o = G.name_overlap(vmap[vid]["keys"], p["text"])
            ov[name] += o
            wins[name + "_beats_or_ties_attached_nonzero"] += bool(o >= own and o > 0)
            wins[name + "_strictly_beats_attached"] += o > own
    n = len(ids) or 1
    adh_total = collections.Counter(v["adh"] for v in verses)
    adh_got = collections.Counter(vmap[i]["adh"] for i in got)
    report["hindi"] = {
        "thresholds": {"line_min": LINE_MIN, "verse_mean_min": VERSE_MIN, "candidate_pair_min": G.PAIR_MIN},
        "verse_rows": len(verses), "rows_with_hindi": len(got), "rejected_by_reason": dict(rejected),
        "adhyayas": len(adh_total), "adhyayas_with_hindi": len(adh_got),
        "per_adhyaya": {str(a): [adh_got[a], adh_total[a]] for a in sorted(adh_total)},
        "parse_stats": dict(stats), "scan_sanskrit_lines": len(sa), "chained_ce_lines": len(chain),
        "ce_lines": len(ce_keys),
        "chained_line_similarity": G.percentile_report([r for _, r in chain.values()]),
        "similarity_controls": G.controls(verses, chain, ocr_keys),
        "pairing_check_shared_sanskrit_stems": {
            "sample": len(ids), "mean_share": {k: round(x / n, 4) for k, x in ov.items()},
            "control_rates": {k: round(x / n, 4) for k, x in sorted(wins.items())}}}
    ctx = {"verses": verses, "chain": chain, "sa": sa, "paras": paras, "by_seg": by_seg, "got": got,
           "lines": lines}
    return out, ctx


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path)
    ap.add_argument("--samples", type=Path, help="directory for a human-readable sample file")
    a = ap.parse_args(argv)
    root = a.root.resolve()
    parsed = root / "parsed"
    tr = root / "raw" / "translations"
    report = {}
    verses_out, ctx = hindi_meanings(parsed, tr / "gitapress_hv_hi" / "harivansh_djvu.txt", report)
    adhyayas_out, chapters = {}, None
    dutt = tr / "dutt_hv" / "61937-0.txt"
    if dutt.is_file():
        units = json.loads((parsed / "hv_main.json").read_text(encoding="utf-8"))
        adhyayas_out, chapters = D.map_dutt(dutt.read_text(encoding="utf-8"), units, ctx, report)
        (parsed / "hv_dutt_chapters.json").write_text(
            json.dumps(chapters, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (parsed / "hv_meanings.json").write_text(
        json.dumps({"verses": verses_out, "adhyayas": adhyayas_out}, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8")
    (parsed / "hv_meanings_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if a.samples:
        write_samples(a.samples, verses_out, adhyayas_out, parsed, chapters)
    brief = {k: {x: y for x, y in v.items() if x not in ("per_adhyaya", "parse_stats", "mapping")}
             for k, v in report.items()}
    print(json.dumps(brief, ensure_ascii=False, indent=1))


def write_samples(out_dir, verses_out, adhyayas_out, parsed, chapters, n=40):
    units = {u["id"]: u for u in json.loads((parsed / "hv_main.json").read_text(encoding="utf-8"))
             if u["kind"] == "verse"}
    r = random.Random(3)
    txt = [f"HINDI: {n} random attached verses (our CE Sanskrit, then attached OCR Hindi)", ""]
    for vid in r.sample(sorted(verses_out), min(n, len(verses_out))):
        txt += [vid] + ["  " + x for x in units[vid]["lines_devanagari"]]
        for m in verses_out[vid]["hindi_translation"]:
            txt.append(f"  HI [{m['verse_ref']} sim={m['similarity']} spans={m['spans_beyond_this_verse']}] {m['text']}")
        txt.append("")
    txt += ["", "ENGLISH: attached adhyayas (opening of the attached Dutt chapter vs our first verses, IAST)", ""]
    for adh in sorted(adhyayas_out, key=int):
        first = [u for u in units.values() if str(u["adhyaya"]) == adh][:4]
        txt.append(f"CE adhyaya {adh}")
        txt += ["  " + " / ".join(u["padas_iast"]) for u in first]
        for m in adhyayas_out[adh]["english_translation"]:
            txt.append(f"  EN [{m['verse_ref']} score={m['similarity']}] {m['text'][:700]}")
        txt.append("")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "hv_meaning_samples.txt").write_text("\n".join(txt), encoding="utf-8")


if __name__ == "__main__":
    main()
