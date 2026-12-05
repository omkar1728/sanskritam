"""mbh_to_jsonl.py. All verse data here is FIXTURE text: synthetic syllables, not from any source."""
import json

import pytest

from backend.engine.epic_text import render_padas
from backend.app import config as C
from backend.engine.meter_detect import (EXACT_PATTERNS, FALLBACK_BY_CATEGORY, FALLBACK_BY_LENGTH, PATTERNS,
                                         choose_meter, classify, match_exact, strict_reject)
from pipeline.planner import Selection, select
from pipeline.schema import load_defaults, parse_record
from pipeline.tools import mbh_to_jsonl as m

SPEAKER = "फिक्स उवाच"  # FIXTURE speaker line
ANU = ["कक कक कक कक कक कक कक कक", "गग गग गग गग गग गग गग गग"]  # FIXTURE, 16 syllables
# FIXTURE indravajra half-line built from its weight pattern (GGLGGLLGLG + free), ';' between quarters
Q = "".join({"G": "का", "L": "क"}[w] for w in "GGLGGLLGLGG")
TRI = [f"{Q}; {Q}", f"{Q}; {Q}"]
# FIXTURE: 15 syllables per quarter
LONG15 = ["क" * 15 + "; " + "क" * 15] * 2


def unified(lines, kinds, vid="adi-001-001", seq=1):
    return {"id": vid, "adhyaya": 1, "seq_in_adhyaya": seq, "licence_note": "FIXTURE licence",
            "text": {"critical_smith": {"source": "FIXTURE critical", "lines": lines, "kinds": kinds},
                     "southern_sarit": None}}


def southern(lines, vid="adi-001-050", seq=50, adhyaya=1, units=()):
    return {"id": vid, "adhyaya": adhyaya, "seq_in_adhyaya": seq, "kind": "southern_only",
            "licence_note": "FIXTURE licence",
            "text": {"critical_smith": None,
                     "southern_sarit": {"source": "FIXTURE southern", "lines": lines, "units": list(units)}}}


def unit(lines, part="main", kind="verse", index=1, markers=()):
    return {"licence_note": "FIXTURE licence", "devanagari_origin": "FIXTURE origin",
            "id": "HV_1.1", "part": part, "kind": kind, "adhyaya": 1, "verse": 1, "source_index": index,
            "markers": list(markers), "text": {"devanagari_machine_transliterated": lines}}


def test_speaker_stays_in_padas_but_not_in_meter():
    assert classify(TRI) == "indravajrā"
    assert classify([SPEAKER] + TRI) is None  # why the speaker line must be left out
    padas, meter, reason, _ = m.mahabharata_row(unified([SPEAKER] + TRI, ["speaker", "verse", "verse"]))
    assert (meter, reason) == ("indravajrā", None)
    assert padas == [SPEAKER] + render_padas(TRI)[0]


def _quarter(weight_string):  # FIXTURE quarter with the given guru / laghu weights
    return "".join({"G": "का", "L": "क"}[w] for w in weight_string)


FIT, SHALINI, OTHER = _quarter("GGLGGLLGLGG"), _quarter("GGGGGLGGLGG"), _quarter("GGLGGLGGLGG")


@pytest.mark.parametrize("quarters,sub", [
    ([FIT, FIT, FIT, FIT], None),
    ([FIT, FIT, FIT, SHALINI], None),  # one irregular quarter in four is allowed
    ([FIT, FIT, OTHER, OTHER], "irregular-trishtubh"),
    ([SHALINI] * 4, "shalini-shaped"),
    ([FIT, SHALINI], "shalini-shaped"),  # none allowed in a one-line record
])
def test_long_meter_tag_must_fit(quarters, sub):
    lines = [f"{a}; {b}" for a, b in zip(quarters[::2], quarters[1::2])]
    assert classify(lines) in ("indravajrā", "upajāti")  # classify itself is unchanged (Ramayana)
    assert strict_reject(lines, classify(lines)) == sub
    name, category = choose_meter(lines)
    if sub is None:
        assert (name, category) == (classify(lines), None)
    elif name == "śālinī" and category is None:  # an exact shalini is no longer a failed trishtubh
        assert sub == "shalini-shaped"
    else:
        assert category == sub
    _, meter, reason, _ = m.mahabharata_row(unified(lines, ["verse"] * len(lines)))
    assert (meter, reason) == (name, None)  # nothing is held for its meter any more


def test_pada_cleanup_equals_render_padas():
    lines = ["कक;  कक कक कक ।", "गग गग; गग गग ॥"]
    assert [m._pada(l) for l in lines] == render_padas(lines)[0]


@pytest.mark.parametrize("lines,kinds,reason", [
    (ANU, ["prose", "prose"], "prose"),
    ([SPEAKER] + ANU, ["speaker", "prose", "verse"], "prose"),
    (["कक 12 कक", ANU[1]], ["verse", "verse"], "junk_in_text"),
    (["ककṃ कक", ANU[1]], ["verse", "verse"], "junk_in_text"),
    (["कक? कक", ANU[1]], ["verse", "verse"], "junk_in_text"),
    (["क" * 65, ANU[1]], ["verse", "verse"], "line_too_long"),
    ([], [], "no_text"),
])
def test_mahabharata_holds(lines, kinds, reason):
    assert m.mahabharata_row(unified(lines, kinds))[2] == reason


def test_southern_only_is_not_a_row():
    assert m.mahabharata_row({"id": "x", "text": {"critical_smith": None, "southern_sarit": {"lines": ANU}}}) is None


@pytest.mark.parametrize("d,reason", [
    (unit(ANU), None),
    (unit(ANU, kind="star"), "star_passage"),
    (unit(ANU, part="appendix_1"), "appendix"),
    (unit(ANU, markers=["prose"]), "prose"),
    (unit(["कक+ कक", ANU[1]]), "junk_in_text"),
    (unit(["कक. कक", ANU[1]]), "junk_in_text"),
    (unit(["ककअ कक", ANU[1]]), "translit_artifact"),  # vowel glued to a letter
    (unit(["कक्ऽक कक", ANU[1]]), "translit_artifact"),  # virama before avagraha
    (unit(["कक म्ः", ANU[1]]), "translit_artifact"),  # visarga on a virama
    (unit(["कक यो ऽंश", ANU[1]]), None),  # anusvara on avagraha is regular spelling
    (unit(["कक तम् अ", ANU[1]]), None),  # spaced virama + vowel is the source's word spacing
])
def test_harivamsha_gates(d, reason):
    assert m.harivamsha_row(d)[2] == reason


def _write(root, rel, d):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")


def test_convert_accounts_for_every_row(tmp_path):
    src, out = tmp_path / "unified", tmp_path / "out"
    _write(src, "sabha/adhyaya_001/verse_001.json", unified(ANU, ["verse"] * 2, "sabha-001-001"))
    _write(src, "adi/adhyaya_001/verse_001.json", unified(ANU, ["verse"] * 2))
    _write(src, "adi/adhyaya_001/verse_002.json", unified(ANU * 3, ["verse"] * 6, "adi-001-002"))
    _write(src, "adi/adhyaya_001/verse_003.json", unified(ANU, ["prose"] * 2, "adi-001-003"))
    _write(src, "adi/adhyaya_001/verse_004.json", {"id": "adi-001-004", "text": {"critical_smith": None}})
    _write(src, "harivamsha/parvan_1/adhyaya_001/unit_0001.json", unit(ANU))
    _write(src, "harivamsha/parvan_1/adhyaya_001/unit_0002.json", unit(ANU, kind="star", index=2))
    _write(src, "harivamsha/appendix_1/adhyaya_001/unit_0001.json", unit(ANU, part="appendix_1", index=2))
    _write(src, "adi/adhyaya_001/verse_005.json", southern(["कक यय रर लल वव शश षष सस ।"], "adi-001-005", 5))
    assert m.main([str(src), str(out)]) == 0
    for work, rows in (("mahabharata", 4), ("harivamsha", 3)):
        recs = [json.loads(l) for n in (work, work + "_long") for l in
                (out / f"{n}.jsonl").read_text(encoding="utf-8").splitlines()]
        held = (out / f"{work}_held.tsv").read_text(encoding="utf-8").splitlines()
        assert len(recs) + len(held) == rows
        assert all(parse_record(r).work == work for r in recs)
        assert len({r["verse_id"] for r in recs} | {h.split("\t")[0] for h in held}) == rows
    first = json.loads((out / "mahabharata.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert (first["verse_id"], first["text_variant"]) == ("adi-001-001", "critical_smith")  # parvan order
    assert "adi-001-002" in (out / "mahabharata_long.jsonl").read_text(encoding="utf-8")
    hv = json.loads((out / "harivamsha.jsonl").read_text(encoding="utf-8"))
    assert (hv["verse_id"], hv["text_variant"]) == ("hv-001-001", "harivamsha_gretil_translit")
    assert m.convert(src, out, "mahabharata")["duplicate_records"] == 2  # reported, not removed


def _line(weight_string):  # FIXTURE half-line of two quarters with the given weights
    return f"{_quarter(weight_string)}; {_quarter(weight_string)}"


@pytest.mark.parametrize("name", list(EXACT_PATTERNS))
def test_exact_meters(name):
    lines = [_line(EXACT_PATTERNS[name] + "G")] * 2
    assert choose_meter(lines) == (name, None)
    assert choose_meter([l.replace("; ", "") for l in lines])[0] == name  # unmarked halves are cut
    assert match_exact([_quarter(EXACT_PATTERNS[name] + "G")]) is None  # half of a line is missing


@pytest.mark.parametrize("quarters,clip,category", [
    (["GGGGLLGGLGG"] * 4, "śālinī", "vatormi-shaped"),
    (["GGLGGLGGLGG"] * 4, "upajāti", "irregular-trishtubh"),
    (["GGLGGLGGLGG"] * 3 + ["GGLGGLGGLGGG"], "upajāti", "unmatched-shape"),
    (["GGGGGLGGLGG"] * 3 + ["GGLGGLGGLGG"], "śālinī", "śālinī-near"),  # one odd quarter in four: still shalini, marked
    (["LGLGLLLLGLGLG"] * 4, "vaṃśastha", "unmatched-shape"),
    (["L" * 25] * 4, "vaṃśastha", "unmatched-shape"),  # 25 per quarter: unmarked, halved
    (["L" * 8] * 4, "anuṣṭubh", None),
])
def test_fallback_clip(quarters, clip, category):
    lines = [f"{_quarter(a)}; {_quarter(b)}" for a, b in zip(quarters[::2], quarters[1::2])]
    assert choose_meter(lines) == (clip, category)
    padas, meter, reason, _ = m.mahabharata_row(unified(lines, ["verse"] * 2))
    assert reason is None and meter == (None if clip == "anuṣṭubh" else clip)


def test_fallback_is_marked(tmp_path):
    lines = [_line("GGLGGLGGLGG")] * 2
    _write(tmp_path / "u", "adi/adhyaya_001/verse_001.json", unified(lines, ["verse"] * 2))
    m.convert(tmp_path / "u", tmp_path / "o", "mahabharata")
    rec = json.loads((tmp_path / "o" / "mahabharata.jsonl").read_text(encoding="utf-8"))
    assert (rec["meter"], rec["meter_fallback"], rec["meter_detected"]) == ("upajāti", True, "irregular-trishtubh")
    assert rec["meter_quarters"] == "11+11/11+11"
    assert rec["source"] == "FIXTURE critical | FIXTURE licence"
    # unknown keys travel as `extra`, which workers.make_entry copies into the rendered index entry
    assert parse_record(rec).extra["source"] == rec["source"]


@pytest.mark.skipif(not C.BANK_JSON.exists(), reason="reference clip bank not present")
def test_every_emitted_meter_resolves_to_its_clip(monkeypatch):
    from backend.engine.meter_detect import weights
    from pipeline import engine_io
    names = {"anuṣṭubh", *PATTERNS, "upajāti", *EXACT_PATTERNS, *FALLBACK_BY_CATEGORY.values(),
             *(c for _, c in FALLBACK_BY_LENGTH)}
    for name in names:
        clip = engine_io.find_meter(name)
        assert clip["name"] == name and not clip["is_prose"]
        from pathlib import Path
        assert Path(clip["wav"]).exists()
    for name, pat in EXACT_PATTERNS.items():  # each pattern is what the clip's own text has
        w = weights(engine_io.find_meter(name)["ref_text"].replace("।", " ").replace("॥", " "))
        assert w.startswith(pat)


V = ["कक कक कक कक कक कक काक क ।", "गग गग गग गग गग गग गाग ग ॥"]  # FIXTURE, ending light-heavy-light


def _units(kind="verse"):
    return [{"kind": kind, "type": None, "variants_or_parenthesised": []}]


@pytest.mark.parametrize("lines,kind,reason", [
    (V, "verse", None),
    ([""], "verse", "no_text"),
    (["इति श्रीमहाभारते कक ॥"], "prose", "colophon"),
    (V + ["कक नवमोऽध्यायः ॥"], "verse", "colophon"),
    (["अथ ककपर्व ॥ १ ॥"], "prose", "chapter_heading"),
    (["श्रीः"], "other", "invocation_label"),
    (["`कक उवाच ।"], "speaker", "speaker_only"),
    (V, "prose", "prose"),
    ([V[0], "गग (कक) गग"], "verse", "variant_reading"),
    (["`" + V[0], V[1]], "verse", "junk_in_text"),
    ([V[0], V[1] + " १२ ॥"], "verse", "printed_number_only"),
    (["`" + V[0], V[1] + " १२ ॥"], "verse", "junk_in_text"),
    (["क" * 50], "verse", "prose_suspected"),
    (["क" * 18], "verse", "prose_suspected"),  # no verse length
    (["क" * 16 + " ।", "क" * 19 + " ॥"], "verse", "prose_suspected"),  # no verse cadence
    (["क" * 28 + "काकाक" + " । " + V[1]], "verse", None),  # long stretch with a verse cadence
    (["`कक उवच ।"], "verse", "speaker_only"),
    (["स्वस्ति कक समाप्ते पर्वणि कक ।", V[1]], "verse", None),  # not a colophon
    (["क" * 70], "verse", "line_too_long"),
])
def test_southern_gates(lines, kind, reason):
    row = m.southern_row(southern(lines, units=_units(kind)))
    assert row[2] == reason
    if reason is None:
        assert row[0] == [m._pada(l) for l in lines]
    if reason == "printed_number_only":
        assert row[0] is None and row[5][0] == [m._pada(l) for l in V]


def test_southern_convert(tmp_path):
    def text(a, b):  # FIXTURE verse of two distinct half-lines with an anushtubh ending
        end = lambda c: c + " " + c + "ा" + c + " " + c
        return [a * 4 + " " + b * 4 + " " + a * 4 + " " + end(b) + " ।",
                b * 4 + " " + a * 4 + " " + b * 4 + " " + end(a) + " ॥"]

    crit, other, new, far = text("क", "म"), text("त", "र"), text("प", "ल"), text("ज", "द")
    bare = [m._pada(l) for l in crit]
    src, out = tmp_path / "u", tmp_path / "o"
    _write(src, "adi/adhyaya_001/verse_001.json", unified(bare, ["verse"] * 2))
    _write(src, "adi/adhyaya_002/verse_001.json",
           unified([m._pada(l) for l in far], ["verse"] * 2, "adi-002-001"))
    _write(src, "adi/adhyaya_001/verse_002.json", southern(new, "adi-001-002", 2))
    _write(src, "adi/adhyaya_001/verse_003.json", southern([crit[0] + " " + "सस", crit[1]], "adi-001-003", 3))
    _write(src, "adi/adhyaya_001/verse_004.json", southern(far, "adi-001-004", 4))  # critical text, other adhyaya
    _write(src, "adi/southern_only_adhyaya_007/verse_001.json", southern(other, "adi-s007-001", 1, None))
    s = m.convert(src, out, "mahabharata_southern")
    recs = [json.loads(l) for l in (out / "mahabharata_southern.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [(r["verse_id"], r["chapter"], r["seq"]) for r in recs] == [("adi-001-002", 1, 2),
                                                                       ("adi-s007-001", 1007, 1)]
    assert recs[0]["text_variant"] == "southern_sarit"
    assert recs[0]["source"] == "FIXTURE southern"  # no Critical Edition licence note
    assert s["reasons"] == {"repeats_neighbour": 1, "identical_to_critical": 1} and s["skipped"] == 2
    m.convert(src, out, "mahabharata")
    both = [parse_record(json.loads(l)) for n in ("mahabharata_southern", "mahabharata")
            for l in (out / f"{n}.jsonl").read_text(encoding="utf-8").splitlines()]
    works = [j.record.work for j in select(both, {}, Selection(), load_defaults())]
    assert works == sorted(works) and works[0] == "mahabharata" and works[-1] == "mahabharata_southern"


@pytest.mark.parametrize("name", ["śālinī", "mālinī", "pramāṇikā"])
def test_near_exact_meter_is_marked(name):
    good = EXACT_PATTERNS[name] + "G"
    other = ("L" if good[0] == "G" else "G") + good[1:]
    lines = [f"{_quarter(good)}; {_quarter(good)}", f"{_quarter(good)}; {_quarter(other)}"]
    assert choose_meter(lines) == (name, f"{name}-near")
    padas, meter, _, _ = m.mahabharata_row(unified(lines, ["verse"] * 2))
    assert meter == name


def test_anushtubh_with_other_lengths_is_marked():
    assert choose_meter(["क" * 18] * 2) == ("anuṣṭubh", "anuṣṭubh-near")
    assert choose_meter(["क" * 13, "क" * 13, "क" * 16]) == ("anuṣṭubh", "anuṣṭubh-near")
    assert choose_meter(ANU) == ("anuṣṭubh", None)


def test_row_inside_a_critical_verse_of_the_parvan_is_held(tmp_path):
    letters = "कखगघचछजझटठडढतथ"  # FIXTURE
    whole = ["".join(a + b for a in letters[:4] for b in letters[4:8]),
             "".join(a + b for a in letters[8:12] for b in letters[:4])]
    whole = [w[:28] + "ककाकक" for w in whole]  # verse length and cadence
    _write(tmp_path / "u", "adi/adhyaya_001/verse_001.json", unified(whole, ["verse"] * 2))
    row = m._southern_book([(tmp_path / "u/adi/adhyaya_001/verse_001.json", unified(whole, ["verse"] * 2)),
                            (tmp_path / "u/adi/southern_only_adhyaya_009/verse_001.json",
                             southern([whole[0] + " ।", whole[1] + " ॥"], "adi-s009-001", 1, None))])
    assert [r[2] for r in row.values()] == ["identical_to_critical"]
    row = m._southern_book([(tmp_path / "u/adi/adhyaya_001/verse_001.json", unified(whole, ["verse"] * 2)),
                            (tmp_path / "u/adi/southern_only_adhyaya_009/verse_001.json",
                             southern([whole[0][2:] + " ॥"], "adi-s009-001", 1, None))])
    assert [r[2] for r in row.values()] == ["repeats_critical_parvan"]
