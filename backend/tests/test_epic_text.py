"""epic_text tier selection. All data below is FIXTURE text (placeholders), not real verses.

Non-critical tiers reject Latin letters and digits, so their placeholders are Devanagari only.
"""
from backend.engine import epic_text as E

def t(**kw): return kw

def test_critical_prefers_punctuated_derived():
    text = t(critical_smith={"punctuated_derived": ["FIXTURE क pd"], "lines": ["FIXTURE क cl"]}, vulgate_net={"lines": ["कखग नेट"]})
    assert E.select_text(text, []) == (["FIXTURE क pd"], "critical_smith", E.ED_CRIT, None)
    assert E.select_text(t(critical_smith={"lines": ["FIXTURE क cl"]}))[:2] == (["FIXTURE क cl"], "critical_smith")

def test_vulgate_tiers_in_order():
    assert E.select_text(t(vulgate_net={"lines": ["कखग नेट"]}, vulgate_in={"lines": ["कखग इन्न"]}))[1] == "vulgate_net"
    r = E.select_text(t(critical_smith={"lines": []}, vulgate_in={"lines": ["कखग इन्न"]}))
    assert r == (["कखग इन्न"], "vulgate_in", E.ED_VULG_IN, None)

def test_sharma_requires_trust_ok():
    s = {"lines": ["कखग शर"], "trust": "ok"}
    assert E.select_text(t(vulgate_sharma=s))[1] == "vulgate_sharma"
    assert E.select_text(t(vulgate_sharma={**s, "trust": "review"}))[3] == "no_text"
    # untrusted Sharma falls through to Gita Press
    r = E.select_text(t(vulgate_sharma={**s, "trust": "review"}, vulgate_gitapress={"lines": ["कखग गप"]}))
    assert r[1] == "vulgate_gitapress" and r[2] == E.ED_OCR_GP

def test_gitapress_ocr_cleanup():
    raw = ["​ॐ कखग अ‌।", "ॐ", " ।॥ "]
    lines, tier, _, _ = E.select_text(t(vulgate_gitapress={"lines": raw}))
    assert tier == "vulgate_gitapress" and lines == ["कखग अ।"]

def test_gitapress2_requires_trust_ok():
    g2 = {"lines": ["कखग गपद"], "trust": "ok"}
    assert E.select_text(t(vulgate_gitapress2=g2))[1:3] == ("vulgate_gitapress2", E.ED_OCR_GP2)
    assert E.select_text(t(vulgate_gitapress2={**g2, "trust": "weak"}))[0] is None

def test_ocr_tiers_flag():
    assert E.is_ocr("vulgate_sharma") and E.is_ocr("vulgate_gitapress") and E.is_ocr("vulgate_gitapress2")
    assert not E.is_ocr("critical_smith") and not E.is_ocr("vulgate_in") and not E.is_ocr(None)

def test_not_a_verse_skipped_even_with_text():
    r = E.select_text(t(critical_smith={"lines": ["FIXTURE क x"]}), ["not_a_verse"])
    assert r == (None, None, None, "not_a_verse")
    assert E.select_text(t(), {"not_a_verse": True})[3] == "not_a_verse"

def test_quarantined_and_flags_reasons():
    assert E.select_text(t(vulgate_sharma={"lines": ["कखग क्यू"], "trust": "quarantined"}))[3] == "needs_text_review"
    assert E.select_text(t(vulgate_gitapress2={"lines": ["कखग क्यू"], "trust": "quarantined"}))[3] == "needs_text_review"
    assert E.select_text(t(), ["needs_text_review"])[3] == "needs_text_review"
    assert E.select_text(t(), ["sharma_quarantined"])[3] == "needs_text_review"
    assert E.select_text(t(), [])[3] == "no_text"
    assert E.select_text(None, None)[3] == "no_text"

def test_gp2_precedence_and_trust_gate():  # ported from legacy fallback tests; FIXTURE क text
    g2 = {"lines": ["कखग गपद"], "trust": "ok"}
    assert E.select_text(t(vulgate_gitapress={"lines": ["कखग गप"]}, vulgate_gitapress2=g2))[1] == "vulgate_gitapress"
    assert E.select_text(t(critical_smith={"lines": ["FIXTURE क cl"]}, vulgate_gitapress2=g2))[1] == "critical_smith"
    assert E.select_text(t(vulgate_gitapress2={"lines": ["कखग गपद"]}))[0] is None   # missing trust
    assert E.select_text(t(vulgate_gitapress2={"lines": ["‍", " "], "trust": "ok"}))[3] == "no_text"
    assert E.select_text(t(vulgate_sharma={"lines": ["कखग सस"], "trust": "quarantined"}))[0] is None

def test_hindi_gate_on_ocr_tiers_only():  # FIXTURE text
    hindi = {"lines": ["कखग गया है"]}
    assert E.select_text(t(vulgate_gitapress=hindi)) == (None, None, None, "hindi_in_text")
    assert E.select_text(t(vulgate_gitapress=hindi), ["needs_text_review"])[3] == "hindi_in_text"
    assert E.select_text(t(vulgate_gitapress=hindi), ["not_a_verse"])[3] == "not_a_verse"
    # selection continues to later tiers, under their own trust rules
    g2 = {"lines": ["कखग"], "trust": "ok"}
    assert E.select_text(t(vulgate_sharma={**hindi, "trust": "ok"}, vulgate_gitapress2=g2))[1] == "vulgate_gitapress2"
    assert E.select_text(t(vulgate_gitapress=hindi, vulgate_gitapress2={**g2, "trust": "weak"}))[3] == "hindi_in_text"
    # an untrusted tier is never inspected
    assert E.select_text(t(vulgate_sharma={**hindi, "trust": "weak"}))[3] == "no_text"
    for tier in ("critical_smith", "vulgate_net", "vulgate_in"):
        assert E.select_text({tier: hindi})[1] == tier

def test_hindi_words_match_whole_words_only():  # FIXTURE strings
    for line in ("कथा|", "और।", "कख था गघ", "है"):
        expected = None if line == "कथा|" else "hindi_in_text"
        assert E.select_text(t(vulgate_gitapress={"lines": [line]}))[3] == expected, line

def test_tier_without_devanagari_letter_is_unusable():  # FIXTURE strings
    assert E.select_text(t(critical_smith={"lines": ["FIXTURE 12 ।॥ १२"]}, vulgate_net={"lines": ["कख"]}))[1] == "vulgate_net"
    assert E.select_text(t(vulgate_net={"lines": ["FIXTURE ्ं"]}))[3] == "no_text"

def test_render_padas():  # FIXTURE syllables
    assert E.render_padas(["कख ; गघ।", "कख;गघ ॥"]) == (["कख गघ", "कख गघ"], None, None)
    assert E.render_padas([";"]) == (None, None, "no_text")
    assert E.render_padas(["क" * 40]) == (None, None, "meter_unrecognised")
    assert E.render_padas(["क" * 22]) == (["क" * 22], "upajāti", None)

def test_hindi_endings_signs_and_sanskrit_lookalikes():  # FIXTURE strings
    for line in ("करें", "बाणों", "वनमें", "रामजीने", "हूँ", "पड़", "पड\u093c", "सीताको", "ले आओ", "बा\u200cत"):
        assert E.has_hindi(line), line
    # Sanskrit forms that must pass (last one is nasalised-l sandhi)
    for line in ("को", "के", "तथा", "वाली", "पुत्रके", "वैदेहीं", "जानकी", "शंकर", "महावने", "महाँल्लोक"):
        assert not E.has_hindi(line), line


def test_render_padas_strips_like_parse_record():  # FIXTURE strings
    from pipeline.schema import clean_pada
    padas = E.render_padas(["कख:| ।", "गघ\u200c । । ", "कख ।; ॥"])[0]
    assert padas == ["कख:", "गघ\u200c", "कख"]
    assert [clean_pada(p) for p in padas] == padas


# FIXTURE syllable strings (not verses): A, B, C, D share no run of 6 characters
A = "कखगघचछजझटठडढतथदधनपफबभमयर"
B = "लवशषसहकाखिगीघुचूछेजैझोटौ"
C = "मामिमीमुमूमेमैमोमौयायियी"
D = "रुरूरेरैरोरौलालिलीलुलूले"


def test_junk_rejects_non_critical_tiers():  # FIXTURE strings
    bad = ["कख a", "कख 1", "कख १", "कख॰", "कख Ω", "कख Ж"] + ["कख " + c for c in '^_#<>\\~`[]()=*@$%&+{}"/']
    for line in bad:
        assert E.has_junk(line), line
        for tier in E.TIERS[1:]:
            r = E.select_text({tier: {"lines": ["कखग", line], "trust": "ok"}})
            assert r == (None, None, None, "junk_in_text"), (tier, line)
        assert E.select_text({"critical_smith": {"lines": [line]}})[1] == "critical_smith"
    assert E.has_junk("कख \u2020") and E.has_junk("कख \u00bb")
    for line in ("कखग । ॥ ; : - | ' ?", "क\u200cख\u200d", "ॐ कखऽ"):
        assert not E.has_junk(line), line


def test_junk_falls_through_only_to_a_tier_passing_all_gates():  # FIXTURE strings
    junk, clean = {"lines": ["कख 7"]}, {"lines": ["कखग"], "trust": "ok"}
    junk = {"lines": [A + " 7"]}
    clean = {"lines": [A], "trust": "ok"}
    assert E.select_text(t(vulgate_net=junk, vulgate_gitapress2=clean))[1] == "vulgate_gitapress2"
    assert E.select_text(t(vulgate_net=junk, vulgate_gitapress2={**clean, "trust": "weak"}))[3] == "junk_in_text"
    hindi = {"lines": ["कखग गया है"]}
    assert E.select_text(t(vulgate_net=junk, vulgate_gitapress=hindi), ["needs_text_review"])[3] == "junk_in_text"
    assert E.select_text(t(vulgate_net=junk), ["not_a_verse"])[3] == "not_a_verse"
    assert E.select_text(t(vulgate_sharma={**junk, "trust": "weak"}))[3] == "no_text"
    # cleanup runs first: a leading om and zero-width characters are not junk
    assert E.select_text(t(vulgate_gitapress={"lines": ["\u200bॐ कखग"]}))[1] == "vulgate_gitapress"


def _rep(*recs):  # (letter id, tier or None for backup, text)
    return E.find_repeats([(i, tier or "vulgate_net", [text]) for i, tier, text in recs])


def test_repeats_of_critical_and_union_of_neighbours():
    assert _rep(("v1", "critical_smith", A), ("v2", None, A)) == {"v2": ("repeats_neighbour", "v1", 1.0)}
    out = _rep(("v1", "critical_smith", A), ("v2", None, A[:12] + " । " + B[:11]), ("v3", "critical_smith", B))
    assert out == {"v2": ("repeats_neighbour", "v1", 1.0)}
    assert _rep(("v1", "critical_smith", A), ("v2", "critical_smith", A)) == {}
    assert _rep(("v1", "critical_smith", A), ("v2", None, A[:11])) == {}  # under 12 characters
    assert _rep(("v1", "critical_smith", A), ("v2", None, B)) == {}


def test_repeats_ignores_short_blocks():
    pieces = "".join(A[i:i + 5] + "ऊ" for i in range(0, 20, 5))
    assert _rep(("v1", "critical_smith", A), ("v2", None, pieces)) == {}


def test_repeats_between_backups_drops_only_the_contained_one():
    for recs in ([("s", None, A[:20]), ("l", None, A + B)], [("l", None, A + B), ("s", None, A[:20])]):
        assert _rep(*recs) == {"s": ("repeats_neighbour", "l", 1.0)}
    assert _rep(("v1", None, A), ("v2", None, A)) == {"v2": ("repeats_neighbour", "v1", 1.0)}


def test_repeats_overlap_review():
    # own coverage between the two thresholds
    out = _rep(("v1", "critical_smith", A), ("v2", None, A[:16] + B[:8]))
    assert out["v2"][:2] == ("overlap_review", "v1") and abs(out["v2"][2] - 16 / 24) < 1e-9
    # contains a whole kept neighbour plus extra text; coverage is that of the neighbour
    assert _rep(("v1", "critical_smith", A), ("v2", None, A + B + C)) == {"v2": ("overlap_review", "v1", 1.0)}


def test_repeats_never_relies_on_a_held_record():
    # the long backup is held (contains v1), so the backup contained in it is not dropped as its repeat
    assert _rep(("v1", "critical_smith", A), ("v2", None, A + B + C), ("v3", None, B)) == {
        "v2": ("overlap_review", "v1", 1.0)}
    assert _rep(("v1", "critical_smith", A), ("v2", None, A[:16] + B[:8]), ("v3", None, B[:12] + D[:1])) == {
        "v2": ("overlap_review", "v1", 16 / 24)}


def _filler(n):
    return [(f"f{k}", "critical_smith", "ऊ") for k in range(n)]


def test_far_repeats_need_long_blocks_and_stop_at_far_window():
    first = ("v1", "critical_smith", A)
    assert _rep(first, *_filler(19), ("v2", None, A)) == {"v2": ("repeats_neighbour", "v1", 1.0)}  # 20 away
    assert _rep(first, *_filler(20), ("v2", None, A))["v2"][0] == "far_repeat"  # 21 away: only the far-repeat rule
    assert _rep(("v2", None, A), *_filler(12), first) == {"v2": ("repeats_neighbour", "v1", 1.0)}  # later one
    short = "ऊ".join((A[:11], A[12:23]))  # blocks of 11: count only within the near window
    assert "v2" in _rep(first, ("v2", None, short))
    assert _rep(first, *_filler(8), ("v2", None, short)) == {}
    out = _rep(first, *_filler(12), ("v2", None, A[:16] + B[:8]))
    assert out == {"v2": ("overlap_review", "v1", 16 / 24)}
    # containing a far neighbour is not enough: the extra text is long and nothing else covers the record
    assert _rep(first, *_filler(12), ("v2", None, A + B + C)) == {}


def test_junk_fallback_must_be_the_same_verse():  # FIXTURE syllables
    junk = {"lines": [A + B + " १२"]}  # digits and punctuation are ignored by the comparison
    pick = lambda text: E.select_text(t(vulgate_net=junk, vulgate_gitapress={"lines": [text]}))
    assert pick(A + " । " + B)[1] == "vulgate_gitapress"
    assert pick(A + B[:12])[1] == "vulgate_gitapress"  # 36 of 48 characters: exactly 0.75
    held = (None, None, None, "junk_in_text")
    assert pick(A) == held            # only part of the rejected text
    assert pick(A + B + C) == held    # much more than the rejected text
    assert pick(C + D) == held        # no overlap
    # the reference is the first junk-rejected tier; a later one that agrees with the fallback does not count
    r = E.select_text(t(vulgate_net=junk, vulgate_in={"lines": [C + " 1"]}, vulgate_gitapress={"lines": [C]}))
    assert r == held
    # without a junk rejection there is no comparison
    assert E.select_text(t(vulgate_net={"lines": []}, vulgate_gitapress={"lines": [C]}))[1] == "vulgate_gitapress"


def test_far_repeat_anywhere_in_sarga():  # FIXTURE syllables
    gap = _filler(40)
    first = ("v1", "critical_smith", A)
    for recs in ([first, *gap, ("v2", None, A)], [("v2", None, A), *gap, first]):
        assert _rep(*recs) == {"v2": ("far_repeat", "v1", 1.0)}
    assert _rep(first, *gap, ("v2", "critical_smith", A)) == {}  # critical is never removed
    # between two backups only the contained (or later equal) one is held; the partner stays
    for recs in ([("s", None, A), *gap, ("l", None, A + B)], [("l", None, A + B), *gap, ("s", None, A)]):
        assert _rep(*recs) == {"s": ("far_repeat", "l", 1.0)}
    assert _rep(("v1", None, A), *gap, ("v2", None, A), *gap, ("v3", None, A)) == {
        "v2": ("far_repeat", "v1", 1.0), "v3": ("far_repeat", "v1", 1.0)}
    # one partner must reach the threshold by itself, through long blocks
    assert _rep(("v1", "critical_smith", A), *gap, ("v2", "critical_smith", B), *gap, ("v3", None, A + B)) == {}
    assert _rep(first, *gap, ("v2", None, "ऊ".join((A[:11], A[12:23])))) == {}
    assert _rep(first, *gap, ("v2", None, A[:20] + B[:4])) == {}  # 20 of 24 is under 0.85
