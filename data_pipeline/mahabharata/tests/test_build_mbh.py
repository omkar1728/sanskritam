"""Translation attachment tests for build_mbh.py.

FIXTURE DATA ONLY: every "Sanskrit" line below is a random syllable string, not verse text, and every
English string is a placeholder.

Run: uv run pytest data_pipeline/mahabharata/tests -q
"""
import importlib.util
import json
import random
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("build_mbh_under_test", str(HERE.parent / "build_mbh.py"))
B = importlib.util.module_from_spec(spec)
spec.loader.exec_module(B)


def fake_line(seed):
    """FIXTURE half-line: random syllables."""
    rnd = random.Random(seed)
    return " ".join("".join(rnd.choice("कखगघचजटडतदपबयरलवशसह") + rnd.choice(["", "ा", "ि", "ु", "े", "ो"])
                            for _ in range(4)) for _ in range(4))


def verse(n):
    return [fake_line(f"{n}a"), fake_line(f"{n}b")]


CE = {1: verse(1), 2: verse(2), 3: verse(3), 4: verse(4)}
EXTRA = verse("southern-extra")   # exists only in the Southern fixture


def els(v, lines):
    return {"adhyaya": 1, "verse": v, "granularity": "verse", "sanskrit_lines": [lines[0] + " ।", lines[1] + " ॥१॥"],
            "english": f"FIXTURE els {v}", "ref": f"fixture-els-{v}", "rights": "FIXTURE"}


def itihasa(v, lines):
    return {"adhyaya": 1, "verse": v, "granularity": "verse", "sanskrit_lines": [f"{lines[0]}। {lines[1]}॥"],
            "english": f"FIXTURE dutt {v}", "ref": f"fixture-dutt-{v}", "rights": "FIXTURE"}


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("mbh_fixture")
    parsed = root / "parsed"
    parsed.mkdir()

    def dump(name, obj):
        (parsed / name).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")

    dump("smith_01.json", {"lines": [{"id": f"0100100{v}{'ac'[i]}", "adhyaya": 1, "verse": v, "kind": "verse",
                                      "text": t} for v, ls in CE.items() for i, t in enumerate(ls)]})
    # Southern numbering is shifted: its verse 3 is the extra passage, CE 3 and 4 are its verses 4 and 5
    south = [(1, CE[1]), (2, CE[2]), (3, EXTRA), (4, CE[3]), (5, CE[4])]
    dump("sarit_01.json", {"adhyayas": [{"adhyaya": 1, "units": [
        {"verse": n, "xml_id": f"fx{n}", "lines": ls} for n, ls in south]}]})
    dump("trans_els_01.json", {"source": "enjoylearningsanskrit.com (FIXTURE)", "numbering": "vulgate", "units": [
        els(1, CE[1]),                       # verified at its CE number
        els(2, EXTRA),                       # number says CE 2, text is the Southern-only passage
        els(3, verse("unrelated")),          # matches nothing; Southern verse 3 must not receive it
        els(4, [CE[4][0], fake_line("x")]),  # only half of CE 4: below 0.95
        els(9, CE[2]),                       # no CE verse 9: right text under a wrong number stays unattached
    ]})
    dump("trans_itihasa_01.json", {"source": "Itihasa (FIXTURE)", "numbering": "vulgate", "units": [
        itihasa(1, CE[1]),
        itihasa(3, verse("dutt-unrelated")),  # old number fallback would put this on Southern verse 3
    ]})
    B.R = B.load_ram(root)
    B.R.sim = B.fsim
    report = B.build_parvan(root, "adi")
    out = root / "unified" / "adi"
    docs = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(out.glob("*/verse_*.json"))]
    meta = json.loads((out / "adhyaya_001" / "_adhyaya.json").read_text(encoding="utf-8"))
    return report, docs, meta


def english(doc):
    return [e["text"] for e in doc["meanings"]["english_translation"] or []]


def ce_doc(docs, v):
    return next(d for d in docs if d["kind"] == "critical" and d["refs"]["critical"]["verse"] == v)


def test_els_critical_rows_need_ce_number_and_text(built):
    _, docs, _ = built
    assert english(ce_doc(docs, 1)) == ["FIXTURE els 1", "FIXTURE dutt 1"]
    for v in (2, 3, 4):
        assert english(ce_doc(docs, v)) == []


def test_southern_only_row_needs_its_own_text(built):
    _, docs, _ = built
    south = [d for d in docs if d["kind"] == "southern_only"]
    assert len(south) == 1
    assert english(south[0]) == ["FIXTURE els 2"]
    item = south[0]["meanings"]["english_translation"][0]
    assert item["method"] == "southern_text_verified" and item["similarity"] >= 0.95


def test_unverified_units_stay_at_chapter_level(built):
    report, _, meta = built
    texts = [e["text"] for e in meta["meanings"]["english_translation"]]
    assert sorted(texts) == ["FIXTURE dutt 3", "FIXTURE els 3", "FIXTURE els 4", "FIXTURE els 9"]
    assert len(meta["translations_unplaced_verse"]) == 4
    assert report["completeness_ok"]
    assert report["completeness_audit"]["translation_units_out"] == 7


def test_provenance(built):
    _, docs, meta = built
    el, dutt = ce_doc(docs, 1)["meanings"]["english_translation"]
    assert el["numbering"] == "ce" and el["method"] == el["match"] == "ce_number_verified"
    assert el["similarity"] >= 0.95 and el["source"].startswith("enjoylearningsanskrit")
    assert el["origin"] == "machine" and "unverified" in el["provenance"] and el["review_status"] == "unreviewed"
    assert dutt["method"] == "sanskrit_line_alignment" and dutt["similarity"] >= 0.6 and "origin" not in dutt
    assert all(e["origin"] == "machine" for e in meta["meanings"]["english_translation"] if "els" in e["unit_id"])


def test_similarity_normalisation_and_speaker_lines():
    B.R = B.R or B.load_ram(Path("."))
    ls = verse("n")
    assert B.verify_sim(ls, [ls[0] + " ।", ls[1] + " ॥१२॥"]) == (1.0, False)
    sim, ignored = B.verify_sim(["FIXTURE कखग उवाच"] + ls, ls)
    assert sim == 1.0 and ignored
    assert B.verify_sim(ls, verse("m"))[0] < 0.6
    assert B.verify_sim([], ls)[0] == 0.0


def test_number_candidate_needs_a_shared_half_line():
    ls = verse("h")
    assert B.half_line_sim(ls, [f"{fake_line('z')}। {ls[1]}॥"]) == 1.0
    assert B.half_line_sim(ls, [f"{fake_line('z')}। {fake_line('y')}॥"]) < 0.85
    assert B.half_line_sim(["कखग उवाच"], ["कखग उवाच"]) == 0.0
