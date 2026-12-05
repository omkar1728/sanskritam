"""Gita Press Hindi parsing/attachment and the Harivamsha meanings hook.

FIXTURE DATA ONLY: every "Sanskrit" line is a random syllable string, not verse text, and every "Hindi" line is a
placeholder sentence about being a fixture.

Run: uv run pytest data_pipeline/mahabharata/tests -q
"""
import importlib.util
import json
import random
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, str(HERE.parent / file))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


B = load("build_mbh_for_hi_test", "build_mbh.py")
G = load("parse_gitapress_hi_under_test", "parse_gitapress_hi.py")


def fake_line(seed):
    rnd = random.Random(seed)
    return " ".join("".join(rnd.choice("गघचजटडतदपबयरलवशष") + rnd.choice(["", "ा", "ि", "ु", "ो"])
                            for _ in range(4)) for _ in range(4))


def verse(n):
    return [fake_line(f"hi-{n}a"), fake_line(f"hi-{n}b")]


def sa(n, lines=None):
    a, b = lines or verse(n)
    return f"{a} ।\n\n{b} ।। {str(n).translate(str.maketrans('0123456789', '०१२३४५६७८९'))} ।।\n\n"


def hindi(tag, marker):
    return (f"यह फिक्सचर पाठ {tag} है और इसमें कोई श्लोक नहीं है, यह केवल परीक्षणके\n"
            f"लिये बनाया गया नमूना है और दूसरी पंक्तियोंमें भी वही बात कही गयी है || {marker} ||\n\n")


CE = {n: verse(n) for n in range(1, 11)}
OCR = (sa(1) + sa(2) + hindi("एकदो", "१-२")                      # one paragraph for two verses
       + "".join(sa(n) + hindi(f"क{'ा' * n}", str(n).translate(str.maketrans("0123456789", "०१२३४५६७८९")))
                 for n in range(3, 9))
       + sa(9) + hindi("बिनासंख्या", "")                            # no readable number
       + sa(10, verse("unrelated")) + hindi("बाहरी", "१०"))        # Sanskrit that is not in the parvan


def test_marker_forms():
    assert G.parse_marker("क ।। ६८--७० ।।") == {"a": 68, "b": 70, "half": False, "raw": "६८--७०"}
    assert G.parse_marker("क || ७४ ३ ||")["half"] is True
    assert G.parse_marker("क ॥। ७३ ।।")["b"] == 73
    assert G.parse_marker("क ।।")["a"] is None
    assert G.parse_marker("क ।") is None
    assert G._unglue_half({"a": 213, "b": 213, "half": False}, {20, 21}) == (21, 21, True)


def test_parse_blocks_and_covered_range():
    blocks, stats = G.parse_volume(OCR, 1)
    assert [b["range_ok"] for b in blocks] == [True] * 7 + [False, True]
    assert (blocks[0]["verse_from"], blocks[0]["verse_to"]) == (1, 2)
    assert [v["num"] for v in blocks[0]["sanskrit"]] == [1, 2]
    assert blocks[7]["flags"] == ["hindi_marker_without_readable_number"]
    assert stats["blocks"] == 9


def test_number_mismatch_is_not_range_ok():
    blocks, _ = G.parse_volume(sa(4) + hindi("गलत", "७"), 1)
    assert not blocks[0]["range_ok"]
    assert blocks[0]["flags"] == ["sanskrit_numbers_do_not_match_hindi_marker"]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("mbh_hi_fixture")
    parsed = root / "parsed"
    parsed.mkdir()

    def dump(name, obj):
        (parsed / name).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")

    dump("smith_01.json", {"lines": [{"id": f"01001{v:03d}{'ac'[i]}", "adhyaya": 1, "verse": v, "kind": "verse",
                                      "text": t} for v, ls in CE.items() for i, t in enumerate(ls)]})
    dump("sarit_01.json", {"adhyayas": [{"adhyaya": 1, "units": [
        {"verse": n, "xml_id": f"fx{n}", "lines": ls} for n, ls in CE.items()]}]})
    blocks, _ = G.parse_volume(OCR, 1)
    dump("gitapress_hi_vol1.json", {"blocks": blocks})
    B.R = B.load_ram(root)
    B.R.sim = B.fsim
    report = B.build_parvan(root, "adi")
    docs = {d["refs"]["critical"]["verse"]: d for d in
            (json.loads(f.read_text(encoding="utf-8")) for f in (root / "unified" / "adi").glob("*/verse_*.json"))}
    return root, report, docs


def test_attached_by_sanskrit_with_covered_range(built):
    _, report, docs = built
    for v in range(1, 9):
        items = docs[v]["meanings"]["hindi_translation_gitapress"]
        assert len(items) == 1
    first = docs[1]["meanings"]["hindi_translation_gitapress"][0]
    assert docs[2]["meanings"]["hindi_translation_gitapress"][0]["unit_id"] == first["unit_id"]
    assert first["covers_rows"] == [docs[1]["id"], docs[2]["id"]] and first["spans_beyond_this_verse"]
    assert first["covered_verses"]["from"] == 1 and first["covered_verses"]["to"] == 2
    assert first["trust"] == "ok" and first["review_status"] == "unreviewed" and first["volume"] == 1
    assert first["similarity"] >= 0.8 and first["method"] == "sanskrit_line_alignment_monotone"
    assert "Unreviewed OCR" in first["note"] and first["licence_note"] and first["source"]
    assert "\n" in first["text"] and first["text"].startswith("यह फिक्सचर पाठ एकदो")


def test_doubtful_paragraphs_are_not_attached_but_accounted(built):
    root, report, docs = built
    for v in (9, 10):
        assert "hindi_translation_gitapress" not in docs[v]["meanings"]
        assert docs[v]["meanings"]["english_translation"] is None
    placement = json.loads((root / "parsed" / "gitapress_hi_placement_01.json").read_text(encoding="utf-8"))
    outcomes = [p["outcome"] for p in placement["paragraphs"]]
    assert outcomes.count("attached") == 7
    assert report["hindi_gitapress"]["accounted_ok"] and report["completeness_ok"]
    assert report["hindi_gitapress"]["coverage"]["critical_rows_with_hindi"] == 8


def test_quality_gate_rejects_junk_and_colophon():
    quality = load("gitapress_hi_attach_under_test", "gitapress_hi_attach.py").quality
    block = G.parse_volume(sa(1) + hindi("साफ", "१"), 1)[0][0]
    assert quality(block) == []
    assert "latin_letters" in quality({**block, "hindi": "abc " + block["hindi"]})
    assert "chapter_colophon_or_heading" in quality({**block, "hindi": "अध्याय पूरा हुआ\n" + block["hindi"]})
    assert "footnote_like_line" in quality({**block, "hindi": "- यह टिप्पणी है\n" + block["hindi"]})
    assert "footnote_like_line" not in quality({**block, "hindi": "--'यह कथन है\n" + block["hindi"]})


# ---------------------------------------------------------------- Harivamsha meanings hook
def hv_root(tmp_path, meanings):
    (tmp_path / "parsed").mkdir()
    units = [{"id": f"HV_1.{v}", "adhyaya": 1, "verse": v, "parvan_hv": 1, "kind": "verse",
              "lines_devanagari": verse(v)} for v in (1, 2)]
    (tmp_path / "parsed" / "hv_main.json").write_text(json.dumps(units), encoding="utf-8")
    if meanings is not None:
        (tmp_path / "parsed" / "hv_meanings.json").write_text(json.dumps(meanings), encoding="utf-8")
    B.build_hv(tmp_path)
    out = tmp_path / "unified" / "harivamsha"
    docs = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(out.glob("parvan_1/adhyaya_001/unit_*.json"))]
    return out, docs, json.loads((out / "_report.json").read_text(encoding="utf-8"))


def test_hv_without_meanings_file_is_unchanged(tmp_path):
    out, docs, report = hv_root(tmp_path, None)
    assert all("meanings" not in d for d in docs) and "hv_meanings" not in report
    assert not list(out.rglob("_adhyaya.json"))


def test_hv_meanings_are_merged(tmp_path):
    key = {"hindi_translation_gitapress": [{"text": "FIXTURE"}]}
    out, docs, report = hv_root(tmp_path, {"verses": {"HV_1.2": key}, "adhyayas": {"1": key}})
    assert "meanings" not in docs[0] and docs[1]["meanings"] == key
    ad = json.loads((out / "parvan_1" / "adhyaya_001" / "_adhyaya.json").read_text(encoding="utf-8"))
    assert ad["meanings"] == key and ad["adhyaya"] == 1
    assert report["completeness_ok"] and report["hv_meanings"]["verse_entries_merged"] == 1


def test_hv_meanings_for_unknown_ids_fail_completeness(tmp_path):
    _, _, report = hv_root(tmp_path, {"verses": {"HV_9.9": {"x": []}}, "adhyayas": {"7": {"x": []}}})
    assert not report["completeness_ok"]
    assert report["hv_meanings"]["verse_ids_not_found"] == ["HV_9.9"]
    assert report["hv_meanings"]["adhyayas_not_found"] == ["7"]
