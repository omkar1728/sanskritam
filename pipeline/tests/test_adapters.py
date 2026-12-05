"""FIXTURE tests. Real text only for baala-001-001; other verses use placeholder padas.

Non-critical epic tiers reject Latin letters and digits, so their placeholders are Devanagari only.
"""
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

from pipeline.adapters import iter_records
from pipeline.adapters import epic_json, jsonl, txt

REAL = ["तपःस्वाध्यायनिरतं तपस्वी वाग्विदां वरम्", "नारदं परिपप्रच्छ वाल्मीकिर्मुनिपुंगवम्"]  # baala-001-001 critical_smith


def _verse(root, kanda, sarga, n, text, vid=None):
    d = root / kanda / f"sarga_{sarga:03d}"
    d.mkdir(parents=True, exist_ok=True)
    doc = {"id": vid or f"{kanda}-{sarga:03d}-{n:03d}", "sarga": sarga, "seq_in_sarga": n}
    if text is not None:
        doc["text"] = text
    (d / f"verse_{n:03d}.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")


def test_epic_json_fallback(tmp_path):  # FIXTURE tree
    _verse(tmp_path, "baala", 1, 1, {"critical_smith": {"lines": REAL}, "vulgate_net": {"lines": ["कखग नेट"]}})
    _verse(tmp_path, "baala", 1, 2, {"critical_smith": {"lines": []}, "vulgate_net": {"lines": ["कखग नेट पद"]},
                                     "vulgate_in": {"lines": ["कखग इन पद"]}})
    _verse(tmp_path, "baala", 1, 3, {"vulgate_in": {"lines": ["कखग केवलइन"]},
                                     "vulgate_gitapress": {"lines": ["कखग ओसीआर"]}})
    _verse(tmp_path, "baala", 1, 4, {"vulgate_gitapress": {"lines": ["कखग ओसीआर"]}})
    _verse(tmp_path, "ayodhya", 1, 1, None)  # no text key: skipped
    _verse(tmp_path, "ayodhya", 1, 2, {"critical_smith": {"lines": ["FIXTURE क ayodhya pada"]}})
    bad, skip = [], []
    recs = list(epic_json.iter_records(tmp_path, lambda *a: bad.append(a), lambda *a: skip.append(a)))
    by = {r.verse_id: r for r in recs}
    assert list(by) == ["baala-001-001", "baala-001-002", "baala-001-003", "baala-001-004", "ayodhya-001-002"]
    assert by["baala-001-004"].text_variant == "vulgate_gitapress" and by["baala-001-004"].text_ocr
    assert not by["baala-001-003"].text_ocr and not by["baala-001-001"].text_ocr
    assert by["baala-001-001"].padas == REAL and not by["baala-001-001"].text_fallback
    assert by["baala-001-001"].book == "baala" and by["baala-001-001"].chapter == 1 and by["baala-001-001"].seq == 1
    assert by["baala-001-002"].text_variant == "vulgate_net" and by["baala-001-002"].text_fallback
    assert by["baala-001-003"].text_variant == "vulgate_in" and by["baala-001-003"].text_fallback
    assert bad == [] and len(skip) == 1


def test_epic_json_unavailable_reasons(tmp_path):  # FIXTURE tree
    _verse(tmp_path, "baala", 2, 1, {"vulgate_gitapress": {"lines": ["कखग ओसीआर"]}})
    d = tmp_path / "baala" / "sarga_002" / "verse_001.json"
    doc = json.loads(d.read_text(encoding="utf-8")); doc["flags"] = ["not_a_verse"]
    d.write_text(json.dumps(doc), encoding="utf-8")
    _verse(tmp_path, "baala", 2, 2, {"vulgate_sharma": {"lines": ["कखग"], "trust": "quarantined"}})
    _verse(tmp_path, "baala", 2, 3, {})
    bad = []
    assert list(epic_json.iter_records(tmp_path, lambda *a: bad.append(a))) == []
    assert [b[2] for b in bad] == ["not_a_verse", "needs_text_review", "no_text"]


def test_jsonl_roundtrip_and_invalid(tmp_path):
    p = tmp_path / "a.jsonl"
    lines = [json.dumps({"verse_id": "baala-001-001", "padas": REAL}, ensure_ascii=False),
             "not json",
             json.dumps({"verse_id": "BAD", "padas": ["x"]}),
             json.dumps({"verse_id": "fx-1", "padas": ["FIXTURE क pada one"], "extra_note": "FIXTURE"}),
             ""]
    p.write_text("\n".join(lines), encoding="utf-8")
    bad = []
    recs = list(jsonl.iter_records([str(tmp_path / "*.jsonl")], lambda *a: bad.append(a)))
    assert [r.verse_id for r in recs] == ["baala-001-001", "fx-1"]
    assert recs[1].extra == {"extra_note": "FIXTURE"}
    assert len(bad) == 2


def test_txt_adapter(tmp_path):
    (tmp_path / "v.txt").write_text(
        "# id: baala-001-001 meter: anuṣṭubh\n" + "\n".join(REAL) + "\n\n"
        "# id: fx-2\nFIXTURE pada one\nFIXTURE pada two\n\n"
        "# id: bad id\nFIXTURE\n", encoding="utf-8")
    bad = []
    recs = list(txt.iter_records(tmp_path, lambda *a: bad.append(a)))
    assert [r.verse_id for r in recs] == ["baala-001-001", "fx-2"]
    assert recs[0].meter == "anuṣṭubh" and recs[0].book == "baala" and recs[0].chapter == 1 and recs[0].seq == 1
    assert recs[0].padas == REAL and len(bad) == 1


def test_same_text_across_adapters(tmp_path):
    root = tmp_path / "tree"
    _verse(root, "baala", 1, 1, {"critical_smith": {"lines": REAL}})
    j = tmp_path / "x.jsonl"
    j.write_text(json.dumps({"verse_id": "baala-001-001", "padas": REAL}, ensure_ascii=False), encoding="utf-8")
    t = tmp_path / "t"
    t.mkdir()
    (t / "a.txt").write_text("# id: baala-001-001\n" + "\n".join(REAL), encoding="utf-8")
    shas = set()
    for args in (SimpleNamespace(input_epic_json=str(root)), SimpleNamespace(input=[str(j)]),
                 SimpleNamespace(input_txt=str(t))):
        (r,) = list(iter_records(args))
        shas.add(r.text_sha256())
    assert len(shas) == 1


# real critical_smith lines from sources/ramayan/unified, copied as FIXTURES
VAMSHASTHA = ["ततस्तु तौ काञ्चनचित्रकार्मुकौ; निहत्य रक्षः परिगृह्य मैथिलीम् ।",
              "विजह्रतुस्तौ मुदितौ महावने; दिवि स्थितौ चन्द्रदिवाकराविव ॥"]  # aranya-004-021
UNRECOGNISED = ["प्रसादयन्नरवृषभः स मातरं; पराक्रमाज्जिगमिषुरेव दण्डकान्"]  # ayodhya-021-055


def test_converter_matches_adapter_with_meter_long_and_held(tmp_path):  # FIXTURE tree
    root = tmp_path / "tree"
    _verse(root, "baala", 1, 1, {"critical_smith": {"lines": REAL}})
    _verse(root, "baala", 1, 2, {"critical_smith": {"lines": VAMSHASTHA}})
    _verse(root, "baala", 1, 3, {"critical_smith": {"lines": UNRECOGNISED}})
    _verse(root, "baala", 1, 4, {"vulgate_gitapress": {"lines": ["कखग गया"]}})
    _verse(root, "baala", 1, 5, {"critical_smith": {"lines": REAL * 3}})  # 6 padas: long
    _verse(root, "baala", 1, 6, {"critical_smith": {"lines": REAL * 2}})  # exactly 4: main
    out = tmp_path / "v.jsonl"
    tool = Path(__file__).resolve().parents[1] / "tools" / "epic_json_to_jsonl.py"
    run = lambda: subprocess.run([sys.executable, "-I", str(tool), str(root), str(out)], capture_output=True, text=True)
    p = run()
    assert p.returncode == 1, p.stderr  # hindi_in_text counts as missing text
    assert "written: 3  long: 1  held: 2 (hindi_in_text=1, meter_unrecognised=1)" in p.stdout
    assert "meters: anuṣṭubh=3, vaṃśastha=1" in p.stdout
    assert "meter_unrecognised: baala-001-003" in p.stderr
    held = [l.split("\t") for l in (tmp_path / "v_held.tsv").read_text(encoding="utf-8").splitlines()]
    assert [h[:2] for h in held] == [["baala-001-003", "meter_unrecognised"], ["baala-001-004", "hindi_in_text"]]
    assert held[0][2].endswith("verse_003.json")
    main = list(jsonl.iter_records([str(out)]))
    long = list(jsonl.iter_records([str(tmp_path / "v_long.jsonl")]))
    assert [r.verse_id[-1] for r in main] == ["1", "2", "6"] and [r.verse_id[-1] for r in long] == ["5"]
    assert main[0].meter is None and main[1].meter == "vaṃśastha"
    assert "meter" not in json.loads(out.read_text(encoding="utf-8").splitlines()[0])
    assert not any(";" in x or "  " in x for r in main for x in r.padas)
    bad = []
    recs = {r.verse_id: r for r in epic_json.iter_records(root, lambda *a: bad.append(a))}
    assert recs == {r.verse_id: r for r in main + long}
    assert [(b[1], b[2]) for b in bad] == [("baala-001-003", "meter_unrecognised"), ("baala-001-004", "hindi_in_text")]
    # holds for meter / not_a_verse alone do not fail the run
    (root / "baala" / "sarga_001" / "verse_004.json").unlink()
    assert run().returncode == 0


def test_converter_junk_and_repeat_holds(tmp_path):  # FIXTURE tree
    root = tmp_path / "tree"
    other = "लवशषसहकाखिगीघुचूछेजैझोटौ"  # FIXTURE syllables
    _verse(root, "baala", 1, 1, {"critical_smith": {"lines": REAL}})
    _verse(root, "baala", 1, 2, {"vulgate_net": {"lines": REAL}})  # repeats 001
    _verse(root, "baala", 1, 3, {"vulgate_net": {"lines": [REAL[0], other]}})  # partial overlap with 001
    _verse(root, "baala", 2, 1, {"vulgate_net": {"lines": REAL}})  # other sarga: kept
    out = tmp_path / "v.jsonl"
    tool = Path(__file__).resolve().parents[1] / "tools" / "epic_json_to_jsonl.py"
    run = lambda: subprocess.run([sys.executable, "-I", str(tool), str(root), str(out)], capture_output=True, text=True)
    p = run()
    assert p.returncode == 0, p.stderr  # repeat holds do not fail the run
    assert "written: 2  long: 0  held: 2 (overlap_review=1, repeats_neighbour=1)" in p.stdout
    assert "fallback: 1  ocr: 0  meters: anuṣṭubh=2" in p.stdout
    assert [r.verse_id for r in jsonl.iter_records([str(out)])] == ["baala-001-001", "baala-002-001"]
    held = [l.split("\t") for l in (tmp_path / "v_held.tsv").read_text(encoding="utf-8").splitlines()]
    assert [(h[0], h[1], h[3].split()[0]) for h in held] == [
        ("baala-001-002", "repeats_neighbour", "baala-001-001"), ("baala-001-003", "overlap_review", "baala-001-001")]
    assert held[0][3] == "baala-001-001 1.00" and held[0][2].endswith("verse_002.json")
    _verse(root, "baala", 1, 4, {"vulgate_net": {"lines": ["कखग १२"]}})
    p = run()
    assert p.returncode == 1 and "junk_in_text=1" in p.stdout, p.stdout  # missing text fails the run
    last = (tmp_path / "v_held.tsv").read_text(encoding="utf-8").splitlines()[-1].split("\t")
    assert last[:2] == ["baala-001-004", "junk_in_text"] and len(last) == 3
