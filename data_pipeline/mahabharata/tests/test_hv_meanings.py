"""FIXTURE ONLY. Every Sanskrit, Hindi and English string here is made-up test data (nonsense assembled to have the
right shape). None of it is verse text, a translation or a citation."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import hv_dutt as D          # noqa: E402
import hv_gitapress as G     # noqa: E402
import hv_meanings as M      # noqa: E402

# FIXTURE lines
S1 = "कलमपुरे वसति स्म नटवरो नाम पक्षिराट्"
S2 = "तस्य गेहे सदा दीपो ज्वलति प्रभया युतः"
S3 = "मरुभूमौ चरन्त्येते गजवाजिरथास्तथा"
S4 = "पर्वतस्य शिखाग्रेषु विमलं तोयमीक्ष्यते"
H1 = "यह परीक्षा के लिये बनाया गया पहला नकली वाक्य है, इसका कोई अर्थ नहीं है और यह केवल जाँच में काम आता है"
H2 = "यह दूसरा नकली वाक्य है जो केवल कार्यक्रम की जाँच के लिये लिखा गया था और इसमें कोई कथा नहीं है"


def scan(hindi_first_marker="॥ १॥", hindi_second_marker="॥ २॥"):
    return ["FIXTURE", S1 + "।", S2 + "॥ १", H1 + hindi_first_marker, "[ हरिवंशे",
            "* यह पादटिप्पणी हटायी जानी चाहिये और इसमें भी कोई अर्थ नहीं है",
            "हरिवंशपर्व ]", S3 + "।", S4 + "॥ २ | " + H2 + hindi_second_marker]


def run_gate(lines, ce):
    keys = [G.key(x) for pair in ce for x in pair]
    verses = [{"id": f"FIX_{n}", "adh": 1, "line_ids": [2 * n, 2 * n + 1], "keys": keys[2 * n:2 * n + 2]}
              for n in range(len(ce))]
    sa, paras, _ = G.parse_ocr(lines, G.ce_matcher(keys))
    chain = G.monotone_chain(G.candidate_pairs(keys, [s["key"] for s in sa]))
    by_seg = {}
    for p in paras:
        by_seg.setdefault(p["seg"], []).append(p)
    return [M.gate_verse(v, keys, chain, sa, by_seg) for v in verses], paras


def test_parse_removes_headers_footnotes_and_splits_columns():
    sa, paras, stats = G.parse_ocr(scan())
    assert [s["no"] for s in sa] == [1, 1, 2, 2]
    assert [p["text"] for p in paras] == [H1 + "॥ १॥", H2 + "॥ २॥"]
    assert all(not p["defects"] for p in paras)
    assert stats["footnote_lines"] == 1 and stats["header_lines"] == 2


def test_gate_attaches_by_sanskrit_not_by_position_or_number():
    # our verse numbering is reversed relative to nothing printed: only the Sanskrit decides
    res, _ = run_gate(scan(), [[S1, S2], [S3, S4]])
    assert [r[0][0][0]["a"] for r in res] == [1, 2]
    unrelated = ["अन्यदेव किमप्यत्र लिखितं परीक्षणाय वै", "नैतत्क्वचिदपि ग्रन्थे दृश्यते कृत्रिमं पदम्"]
    res, _ = run_gate(scan(), [unrelated])
    assert res[0] == (None, "no_sanskrit_match")


def test_gate_needs_every_line():
    res, _ = run_gate(scan(), [[S1, "सर्वथा भिन्नमन्यच्च पदजातमिदं पुनरपि"]])
    assert res[0] == (None, "some_lines_unmatched")


def test_lost_marker_makes_range_untrusted():
    res, paras = run_gate(scan(hindi_second_marker="॥ ५॥"), [[S3, S4]])
    assert "range_not_contiguous_with_previous_marker" in paras[1]["defects"]
    assert res[0][0] is None


def test_paragraph_rejects_sanskrit_leftover_and_short_text():
    assert "sanskrit_line_inside" in G.para_defects(
        {"a": 1, "b": 1, "text": H1 + "॥ १॥", "sanskrit_lines_inside": 1})
    assert "too_short" in G.para_defects({"a": 1, "b": 1, "text": "है॥ १॥"})
    assert G.para_defects({"a": 1, "b": 40, "text": H1}) == ["bad_range"]


def test_scan_number_repair_needs_a_consecutive_neighbour():
    sa = [{"seg": 0, "end": True, "raw_no": n} for n in (1, 7, 3, 40)]
    G.number_sanskrit(sa, __import__("collections").Counter())
    assert [s["no"] for s in sa] == [None, 2, None, None]


def test_monotone_chain_drops_crossing_pairs():
    chain = G.monotone_chain([(0, 0, 0.9), (1, 5, 0.95), (2, 1, 0.9), (3, 2, 0.9), (4, 3, 0.9)])
    assert sorted(chain) == [0, 2, 3, 4]


def test_dutt_parse_drops_footnotes_and_toc():
    text = "\n".join([
        "      CHAPTER I. TOC LINE ........", "*** START OF THE FIXTURE ***", "", "CHAPTER I. FIXTURE TITLE", "",
        "Fixture body¹ one (1).", "", "    ¹ A fixture footnote that continues", "      on this line.", "",
        "Fixture body two (2).", "CHAPTER II. SECOND", "", "More fixture.", "*** END OF THE FIXTURE ***"])
    ch = D.parse_dutt(text)
    assert [c["printed_label"] for c in ch] == ["I", "II"]
    assert ch[0]["text"] == "Fixture body one (1).\n\nFixture body two (2)."


def test_name_skeletons_agree_across_scripts():
    assert D.lat_skel("Krishna") == D.lat_skel("kṛṣṇa") == D.dev_skel("कृष्ण")
    assert D.lat_skel("Vaishampayana") == D.dev_skel("वैशम्पायन")


def test_score_does_not_favour_long_documents():
    names = [{"aaa", "bbb"}]
    docs = {1: "aaa bbb", 2: "aaa bbb ccc ddd eee fff", 3: "ccc ddd eee fff", 4: "eee"}
    names.append({"ccc", "ddd", "eee", "fff"})
    sc = D.score_matrix(names, docs)
    assert sc[0][1] > sc[0][2] and sc[0][3] == 0


def test_locked_order_needs_same_offset_anchors_on_both_sides():
    assert D.locked({3: 1, 7: 1}, 5, 1)
    assert not D.locked({3: 1}, 5, 1)
    assert not D.locked({3: 1, 7: 2}, 5, 1)
    assert not D.locked({3: 1, 70: 1}, 5, 1)
