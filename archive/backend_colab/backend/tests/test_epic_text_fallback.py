"""Text fallback tiers for epic verses. All text is FIXTURE placeholder data, not real verses."""
from backend.app import epic_jobs as ej

A, B = "कर्मण्येवाधिकारस्ते मा फलेषु कदाचन", "मा कर्मफलहेतुर्भूर्मा ते सङ्गोऽस्त्वकर्मणि"  # FIXTURE

def row(**k):
    r = {"id": "x-1", "kanda": 1, "sarga": 1, "seq": 1, "refs": {}, "pd": None, "cl": None, "vl": None, "vs": None, "vg": None}
    r.update(k); return r

def test_tiers():
    assert ej._candidate(row(cl=[A], vl=[B], vs=[B], vg=[B]))["source"]["edition"] == ej.ED_CRIT
    assert ej._candidate(row(vl=[A], vs=[B], vst="ok", vg=[B]))["source"]["edition"] == ej.ED_VULG
    c = ej._candidate(row(vs=[A], vst="ok", vg=[B]))
    assert c["source"]["edition"] == ej.ED_OCR_SHARMA and c["text"] == [A]
    c = ej._candidate(row(vg=[B]))
    assert c["source"]["edition"] == ej.ED_OCR_GP and c["text"] == [B]

def test_none_and_cleanup():
    assert ej._candidate(row()) is None
    assert ej._candidate(row(vg=["‍", " "])) is None
    c = ej._candidate(row(vg=[f"ॐ {A}‌।", f"{B}‌॥"]))
    assert c["text"] == [A + "।", B + "॥"]

def test_meter_degrades():
    from backend.app import verses
    from backend.engine.meter import suggest
    try: suggest(verses.padas([A, B]), [])
    except Exception as e: raise AssertionError(e)

def test_sharma_trust_gate():
    assert ej._candidate(row(vs=[A], vst="quarantined", vg=[B]))["source"]["edition"] == ej.ED_OCR_GP
    assert ej._candidate(row(vs=[A], vg=[B]))["source"]["edition"] == ej.ED_OCR_GP  # missing trust
    assert ej._candidate(row(vs=[A], vst="quarantined")) is None
    assert ej._candidate(row(vs=[A])) is None

def test_unavailable_reason():
    assert ej._reason(row(vs=[A], vst="quarantined", fl=["needs_text_review"])) == "needs_text_review"
    assert ej._reason(row(vs=[A], vst="quarantined")) == "needs_text_review"
    assert ej._reason(row()) == "no_text"

def test_gp2_tier():  # FIXTURE text only
    c = ej._candidate(row(vg2=[A, B], vg2t="ok"))
    assert c["source"]["edition"] == ej.ED_OCR_GP2 and c["text"] == [A, B]
    assert ej.ED_OCR_GP2 == "Gita Press second scan (unverified OCR)"
    # earlier tiers win
    assert ej._candidate(row(vg=[B], vg2=[A], vg2t="ok"))["source"]["edition"] == ej.ED_OCR_GP
    assert ej._candidate(row(vs=[B], vst="ok", vg2=[A], vg2t="ok"))["source"]["edition"] == ej.ED_OCR_SHARMA
    assert ej._candidate(row(cl=[B], vg2=[A], vg2t="ok"))["source"]["edition"] == ej.ED_CRIT

def test_gp2_trust_gate_and_reason():
    assert ej._candidate(row(vg2=[A], vg2t="quarantined")) is None
    assert ej._candidate(row(vg2=[A])) is None  # missing trust
    assert ej._candidate(row(vg2=[A], vg2t=None)) is None
    assert ej._candidate(row(vg2=["‍", " "], vg2t="ok")) is None  # empty after cleanup
    assert ej._reason(row(vg2=[A], vg2t="quarantined")) == "needs_text_review"
    assert ej._reason(row(vg2=[A], vg2t="ok")) == "no_text"

def test_not_a_verse_reason_and_skip():  # FIXTURE
    r = row(vs=[A], vst="quarantined", fl=["sharma_quarantined", "not_a_verse"])
    assert ej._reason(r) == "not_a_verse"
    assert ej._reason(row(fl={"not_a_verse": True})) == "not_a_verse"
    assert ej._reason(row(vs=[A], vst="quarantined", fl=["needs_text_review"])) == "needs_text_review"


def test_vulgate_in_used_when_no_critical_or_net():
    """FIXTURE rows (not real verses): valmikiramayan.in text is the tier after net and before OCR."""
    from backend.app import epic_jobs
    r = {"id": "baala-001-001", "kanda": 1, "sarga": 1, "seq": 1, "refs": {}, "pd": None, "cl": None, "vl": None,
         "vi": ["FIXTURE एक", "FIXTURE दो"], "vs": None, "vst": None, "vg": ["FIXTURE OCR"], "fl": []}
    c = epic_jobs._candidate(r)
    assert c["source"]["edition"] == epic_jobs.ED_VULG_IN and c["text"] == ["FIXTURE एक", "FIXTURE दो"]
