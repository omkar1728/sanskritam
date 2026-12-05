"""build_hv + hv_meanings.json integration. FIXTURE DATA ONLY: placeholder strings, no real verse or translation text."""
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("build_mbh_hv_under_test", str(HERE.parent / "build_mbh.py"))
B = importlib.util.module_from_spec(spec)
spec.loader.exec_module(B)


def unit(uid, adhyaya, verse):
    return {"id": uid, "parvan_hv": 1, "adhyaya": adhyaya, "verse": verse, "kind": "verse",
            "lines_devanagari": [f"FIXTURE line {uid}"]}


def item(**kw):
    return {"source": "FIXTURE source", "text": "FIXTURE text", "licence_note": "FIXTURE licence",
            "review_status": "unreviewed", **kw}


def build(root, meanings):
    parsed = root / "parsed"
    parsed.mkdir(parents=True, exist_ok=True)
    (parsed / "hv_main.json").write_text(json.dumps([unit("FIX_1.1", 1, 1), unit("FIX_1.2", 1, 2), unit("FIX_2.1", 2, 1)]))
    if meanings is not None:
        (parsed / "hv_meanings.json").write_text(json.dumps(meanings))
    B.build_hv(root)
    out = root / "unified" / "harivamsha"
    return {str(p.relative_to(out)): json.loads(p.read_text()) for p in sorted(out.rglob("*.json"))}


def test_meanings_only_add(tmp_path):
    plain = build(tmp_path / "a", None)
    m = {"verses": {"FIX_1.2": {"hindi_translation": [item()]}},
         "adhyayas": {"1": {"english_translation": [item()]}}}
    got = build(tmp_path / "b", m)
    assert set(got) - set(plain) == {"parvan_1/adhyaya_001/_adhyaya.json"}
    ch = got["parvan_1/adhyaya_001/_adhyaya.json"]
    assert ch["adhyaya"] == 1 and ch["meanings"] == m["adhyayas"]["1"]
    for name, doc in plain.items():
        if name != "_report.json":
            assert {k: v for k, v in got[name].items() if k != "meanings"} == doc
    assert got["parvan_1/adhyaya_001/unit_0002.json"]["meanings"] == m["verses"]["FIX_1.2"]
    assert got["_report.json"]["completeness_ok"] is True
    assert got["_report.json"]["hv_meanings"]["entries_missing_labels"] == []


def test_unknown_ids_fail_completeness_and_unlabelled_items_are_reported(tmp_path):
    m = {"verses": {"FIX_9.9": {"hindi_translation": [item()]}},
         "adhyayas": {"1": {"english_translation": [item(licence_note="")]},
                      "9": {"english_translation": [item()]}}}
    r = build(tmp_path, m)["_report.json"]
    assert r["completeness_ok"] is False
    assert r["hv_meanings"]["verse_ids_not_found"] == ["FIX_9.9"]
    assert r["hv_meanings"]["adhyayas_not_found"] == ["9"]
    assert r["hv_meanings"]["entries_missing_labels"] == ["adhyayas/1/english_translation"]
