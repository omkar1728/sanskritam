"""Parse Itihasa res/mahabharata.json (ordered, with volume/chapter ids) into flat pairs. Run: python3 -I parse_itihasa.py"""
import json, os
B = os.path.abspath(os.environ.get("MBH_DIR", "sources/mahabharata"))
d = json.load(open(os.path.join(B, "raw/translations/itihasa/mahabharata.json"), encoding="utf-8"))
pairs = []
vols = {}
for vol, chs in d.items():
    vols[vol] = 0
    for c in chs:
        assert len(c["sn"]) == len(c["en"])
        for j, (s, e) in enumerate(zip(c["sn"], c["en"]), 1):
            pairs.append({"index": len(pairs), "split": None, "volume": vol,
                          "chapter": c.get("chapter"), "parva_heading_raw": c.get("parva"),
                          "verse_in_chapter": j, "sanskrit": s, "english": e,
                          "source_part": "mahabharata"})
            vols[vol] += 1
out = os.path.join(B, "parsed")
os.makedirs(out, exist_ok=True)
json.dump(pairs, open(os.path.join(out, "trans_itihasa_pairs.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
info = {"source": "https://github.com/rahular/itihasa (gh-pages/res/mahabharata.json); HF rahular/itihasa is the shuffled train/dev/test copy of both epics without ids",
        "licence": "HF dataset card: apache-2.0; GitHub repo has no LICENSE file; README states no licence. Underlying translation is M. N. Dutt (19th c.)",
        "translator": "Manmatha Nath Dutt (M. N. Dutt), per README",
        "ids": "volume (vol-i..vol-ix), chapter number (string, sometimes noisy), noisy parva heading; verse order within chapter preserved; no split in this file",
        "pair_count": len(pairs), "pairs_per_volume": vols, "chapters": sum(len(v) for v in d.values())}
json.dump(info, open(os.path.join(out, "trans_itihasa_info.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(info["pair_count"])
