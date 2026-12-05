"""FIXTURE tests. Real lines are copied verbatim from sources/ramayan/unified (critical_smith), cited by verse id;
every other input is a synthetic fixture string, not verse text."""
import json
from pathlib import Path

import pytest

from backend.engine import meter_detect as M

REAL = {
    "anuṣṭubh": ("aranya-001-001", ["प्रविश्य तु महारण्यं दण्डकारण्यमात्मवान् ।",
                                    "ददर्श रामो दुर्धर्षस्तापसाश्रममण्डलम् ॥"]),
    "upajāti": ("aranya-009-033", ["स्त्रीचापलादेतदुदाहृतं मे; धर्मं च वक्तुं तव कः समर्थः ।", "विचार्य बुद्ध्या तु सहानुजेन; यद्रोचते तत्कुरु माचिरेण ॥"]),
    "indravajrā": ("aranya-006-030", ["दत्त्वा वरं चापि तपोधनानां; धर्मे धृतात्मा सहलक्ष्मणेन"]),
    "upendravajrā": ("aranya-006-032", ["तपोधनैश्चापि सहार्य वृत्तः; सुतीष्क्णमेवाभिजगाम वीरः"]),
    "vaṃśastha": ("aranya-004-021", ["ततस्तु तौ काञ्चनचित्रकार्मुकौ; निहत्य रक्षः परिगृह्य मैथिलीम् ।",
                                     "विजह्रतुस्तौ मुदितौ महावने; दिवि स्थितौ चन्द्रदिवाकराविव ॥"]),
    "indravaṃśā": ("ayodhya-052-099", ["आदाय मेध्यं त्वरितं बुभुक्षितौ; वासाय काले ययतुर्वनस्पतिम्"]),
}
UNRECOGNISED = ("ayodhya-021-055", ["प्रसादयन्नरवृषभः स मातरं; पराक्रमाज्जिगमिषुरेव दण्डकान्"])


@pytest.mark.parametrize("meter", REAL)
def test_real_lines(meter):
    assert M.classify(REAL[meter][1]) == meter


def test_midpoint_split_without_semicolon():
    for meter in ("indravajrā", "upendravajrā", "vaṃśastha", "indravaṃśā"):
        assert M.classify([l.replace(";", "") for l in REAL[meter][1]]) == meter


def test_unrecognised_shapes():
    assert M.classify(UNRECOGNISED[1]) is None  # 26 syllables
    assert M.classify([]) is None
    assert M.classify(["क" * 40]) is None          # FIXTURE
    assert M.classify(["क" * 22, "क" * 24]) is None  # FIXTURE mixed lengths
    assert M.classify(["क" * 32, "क" * 22]) is None  # FIXTURE


def test_anushtubh_default_for_short_noisy_merged():  # FIXTURE strings
    assert M.classify(["क" * 8]) == "anuṣṭubh"
    assert M.classify(["क" * 16, "क" * 16, "क" * 24]) == "anuṣṭubh"
    assert M.classify(["क" * 19]) == "anuṣṭubh"
    assert M.classify(["क" * 30, "क" * 34]) == "anuṣṭubh"
    assert M.classify(["क" * 20]) is None


def test_fallbacks_for_inexact_quarters():  # FIXTURE strings
    assert M.classify(["क" * 21]) == "upajāti"
    assert M.classify(["क" * 23]) is None
    assert M.classify(["क" * 25]) is None
    mixed = REAL["indravajrā"][1] + REAL["upendravajrā"][1]
    assert M.classify(mixed) == "upajāti"
    assert M.classify(REAL["indravaṃśā"][1] + REAL["vaṃśastha"][1]) == "vaṃśastha"


def test_weights():  # FIXTURE syllables
    assert M.weights("क का कि की कृ के कौ") == "LGLGLGG"
    assert M.weights("अ आ इ ए") == "LGLG"
    assert M.weights("कं कः कँ काँ") == "GGLG"
    assert M.weights("क त्र") == "GL"          # cluster across a word space
    assert M.weights("कत्") == "G"             # final virama consonant
    assert M.weights("क़‌क‍;क।॥ ऽ१") == "LLL"   # nukta, ZW, ';', dandas, avagraha, digits


def test_names_are_bank_keys():
    bank = Path(__file__).resolve().parents[2] / "EdgeSanskrit-TTS/vagdhenu/src/reference_bank/bank.json"
    if not bank.exists():
        pytest.skip("reference bank not downloaded")
    assert {M.ANUSHTUBH, M.UPAJATI, *M.PATTERNS} <= set(json.loads(bank.read_text(encoding="utf-8")))


# real critical_smith lines: ardhasama shapes (12+13) with no reference clip
APARAVAKTRA = ["मम भुजबलवेगवेगितः; पततु शरोऽस्य महान्महोरसि"]  # aranya-002-026
PUSHPITAGRA = ["गिरिवरपवनावधूतमुक्तः; सुखितमनाः प्रतिसंक्रमं प्रपेदे"]  # sundara-038-075


def test_ardhasama_shapes_are_held():
    assert M.classify(APARAVAKTRA) is None
    assert M.classify(PUSHPITAGRA) is None
    assert M.classify([l.replace(";", "") for l in PUSHPITAGRA]) is None
    # FIXTURE syllable strings: aparavaktra weights (11+12), with and without ';'
    aksharas = lambda w: "".join("का" if x == "G" else "क" for x in w)
    odd, even = aksharas("LLLLLLGLGLG"), aksharas("LLLLGLLGLGLG")
    assert (len(M.weights(odd)), len(M.weights(even))) == (11, 12)
    assert M.classify([f"{odd}; {even}"]) is None
    assert M.classify([odd + even]) is None


def test_true_tri_jagati_mix_stays_upajati():
    eleven = REAL["indravajrā"][1][0].split(";")[0]
    twelve = REAL["vaṃśastha"][1][0].split(";")[0]
    for line in (f"{eleven}; {twelve}", f"{twelve}; {eleven}", f"{eleven} {twelve}"):
        assert M.classify([line]) == "upajāti"


def test_jagati_needs_even_quarters_and_at_most_one_noisy_line():  # real lines plus FIXTURE syllables
    clean = REAL["vaṃśastha"][1]
    noisy = clean[0].split(" ।")[0] + " क"  # 25 syllables, ';' split 12+13 -> held
    assert M.classify([clean[1], noisy]) is None
    joined = clean[0].replace(";", "").replace(" ।", "") + " क"  # 25, no ';', first quarter still clean
    assert M.classify([joined, clean[1]]) == "vaṃśastha"
    assert M.classify([joined, joined]) is None
    assert M.classify(["क" * 11 + ";" + "क" * 13]) is None
