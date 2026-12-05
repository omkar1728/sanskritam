#!/usr/bin/env python3
"""Convert the unified test_data tree to JobRecord JSONL (stdlib only, standalone).

usage: python epic_json_to_jsonl.py <root> <out.jsonl> [--work ramayana] [--long-out F] [--held-out F]
<root> contains <kanda>/sarga_NNN/verse_NNN.json. Text rule: backend.engine.epic_text tiers (critical_smith, vulgate_net,
vulgate_in, trust-gated OCR tiers; SPEC D23). Recorded in text_variant / text_fallback / text_ocr. Render input and meter come from epic_text.render_padas
('meter' is set only when not anushtubh). Records with more than 4 padas go to --long-out (default
<out stem>_long.jsonl). Files without a 'text' key are skipped; verses with no usable text or an unrecognised meter
are listed on stderr and in --held-out (default <out stem>_held.tsv: verse_id, reason, source path).
Per sarga, epic_text.find_repeats then removes backup-text records that repeat their neighbours ('repeats_neighbour',
'overlap_review', 'far_repeat'); those held rows have a fourth column: '<main overlapping verse_id> <coverage>'.
Exit code 1 when some verse has no usable text (NO_TEXT_REASONS); the other holds do not fail the run.
"""
import argparse
import collections
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from backend.engine.epic_text import find_repeats, is_ocr, render_padas, select_text  # noqa: E402
from backend.engine.meter_detect import ANUSHTUBH  # noqa: E402

KANDA_ORDER = ["baala", "ayodhya", "aranya", "kishkindha", "sundara", "yuddha", "uttara"]
MAX_PADAS = 4
NO_TEXT_REASONS = ("no_text", "needs_text_review", "hindi_in_text", "junk_in_text")


def verse_number(verse_id, fallback):
    m = re.search(r"(\d+)\D*$", str(verse_id))
    return int(m.group(1)) if m else fallback


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("out")
    ap.add_argument("--work", default="ramayana")
    ap.add_argument("--long-out")
    ap.add_argument("--held-out")
    a = ap.parse_args()
    out_path = Path(a.out)
    long_path = Path(a.long_out) if a.long_out else out_path.with_name(out_path.stem + "_long.jsonl")
    held_path = Path(a.held_out) if a.held_out else out_path.with_name(out_path.stem + "_held.tsv")
    root = Path(a.root)
    rank = {n: i for i, n in enumerate(KANDA_ORDER)}
    kandas = sorted((p for p in root.iterdir() if p.is_dir()), key=lambda p: (rank.get(p.name, 99), p.name))
    written = long = skipped = fallback = ocr = 0
    reasons, meters = collections.Counter(), collections.Counter()
    with open(out_path, "w", encoding="utf-8") as out, open(long_path, "w", encoding="utf-8") as long_out, \
            open(held_path, "w", encoding="utf-8") as held:
        for kd in kandas:
            for sd in sorted(p for p in kd.iterdir() if p.is_dir() and re.match(r"sarga_\d+$", p.name)):
                entries = []  # (source path, verse_id, record or None, hold reason or None), in file order
                for vf in sorted(sd.glob("verse_*.json")):
                    d = json.loads(vf.read_text(encoding="utf-8"))
                    if "text" not in d:
                        skipped += 1
                        continue
                    lines, v, _label, reason = select_text(d["text"], d.get("flags"))
                    if not reason:
                        padas, meter, reason = render_padas(lines)
                    if reason:
                        entries.append((vf, d.get("id"), None, reason))
                        continue
                    rec = {"schema": 1, "verse_id": d["id"], "work": a.work, "book": kd.name,
                           "chapter": d.get("sarga", int(sd.name.split("_")[1])), "seq": d.get("seq_in_sarga"),
                           "text_variant": v, "text_fallback": v != "critical_smith", "text_ocr": is_ocr(v),
                           "padas": padas}
                    if meter:
                        rec["meter"] = meter
                    entries.append((vf, d["id"], rec, None))
                renderable = sorted((e for e in entries if e[2]), key=lambda e: verse_number(e[1], 0))
                repeats = find_repeats([(e[1], e[2]["text_variant"], e[2]["padas"]) for e in renderable])
                for vf, vid, rec, reason in entries:
                    note = ""
                    if rec and vid in repeats:
                        reason, other, cov = repeats[vid]
                        note = f"\t{other} {cov:.2f}"
                    if reason:
                        reasons[reason] += 1
                        held.write(f"{vid}\t{reason}\t{vf}{note}\n")
                        print(f"{reason}: {vid} ({vf})", file=sys.stderr)
                        continue
                    meters[rec.get("meter") or ANUSHTUBH] += 1
                    fallback += rec["text_fallback"]
                    ocr += rec["text_ocr"]
                    is_long = len(rec["padas"]) > MAX_PADAS
                    (long_out if is_long else out).write(json.dumps(rec, ensure_ascii=False) + "\n")
                    long += is_long
                    written += not is_long
    fmt = lambda c: ", ".join(f"{k}={n}" for k, n in sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))) or "none"
    print(f"written: {written}  long: {long}  held: {sum(reasons.values())} ({fmt(reasons)})  "
          f"skipped (no text key): {skipped}  fallback: {fallback}  ocr: {ocr}  meters: {fmt(meters)}")
    # not_a_verse (parse artifacts), meter and repeat / overlap / far-repeat holds do not fail the run; missing text does
    return 1 if any(reasons[r] for r in NO_TEXT_REASONS) else 0


if __name__ == "__main__":
    sys.exit(main())
