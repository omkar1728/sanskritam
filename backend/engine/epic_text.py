"""Audio-text selection for epic verses: the single source of truth (pure Python, no DB, no app imports).

Tier order (first usable wins): critical_smith (punctuated_derived, else lines) -> vulgate_net -> vulgate_in
-> vulgate_sharma (OCR, only trust == 'ok') -> vulgate_gitapress (OCR) -> vulgate_gitapress2 (OCR, only trust == 'ok').
Verses flagged 'not_a_verse' are never rendered. Text is never invented.
OCR tiers containing common Hindi words (translation bleeding into the scan) are rejected; so is any tier
without a Devanagari letter. Every tier except critical_smith is also rejected when it carries OCR / markup junk;
a later tier then replaces it only when it is the same verse text (same_verse).
render_padas() turns selected lines into render input plus meter; find_repeats() finds backup-text records that
would repeat their neighbours within a sarga.
"""
from __future__ import annotations

import difflib
import re
import unicodedata

from .meter_detect import ANUSHTUBH, classify

ED_CRIT = "Baroda Critical Edition via Smith (bombay.indology.info)"
ED_VULG = "valmikiramayan.net vulgate"
ED_VULG_IN = "valmikiramayan.in vulgate"
ED_OCR_SHARMA = "Sharma vulgate (unverified OCR)"
ED_OCR_GP = "Gita Press vulgate (unverified OCR)"
ED_OCR_GP2 = "Gita Press second scan (unverified OCR)"

TIERS = ("critical_smith", "vulgate_net", "vulgate_in", "vulgate_sharma", "vulgate_gitapress", "vulgate_gitapress2")
OCR_TIERS = frozenset({"vulgate_sharma", "vulgate_gitapress", "vulgate_gitapress2"})
EDITIONS = {"critical_smith": ED_CRIT, "vulgate_net": ED_VULG, "vulgate_in": ED_VULG_IN,
            "vulgate_sharma": ED_OCR_SHARMA, "vulgate_gitapress": ED_OCR_GP, "vulgate_gitapress2": ED_OCR_GP2}

_TRAILING = re.compile(r"[\s।॥|]+$")  # trailing run of dandas and spaces, so parse_record changes nothing

# Every marker below matches zero times in all critical_smith lines (the Sanskrit false-positive corpus); keep it so.
# Left out on purpose because they are Sanskrit too: को के का पर वह ये तथा, and word-final ीं / कर / को / के / से / ने.
_HINDI_WORDS = """
है हैं था थी थे और हुए हुआ हुई गया गयी गये किया लिये लिए दिया रहा रहे नहीं वहाँ उन्होंने उनके उनकी श्रीराम
की से में ने तक यह वे यहां वहां इस उस इन उन इसी उसी इसे उसे इन्हें इनके इनकी इनका उनका उनसे उनको
जिस जिन जिनकी जिनके जिनका किस किसी कोई कुछ सब सबको सभी भी तब जब अब कब फिर क्यों क्या कैसे कैसा कैसी
ऐसे ऐसा ऐसी वैसे जैसे जैसा जैसी होकर होने होगा होगी होता होती होते हो करके कर करो करने करना करता करती करते
कीजिये दीजिये लीजिये किये किए दिये दिए दी देता देती देते लेकर लिया लगा लगी लगे लगीं लगता
चले चली चल गए गई गयीं आये आए आया आयी आज आप आपको आपके आपकी आपका आपने आपसे
मैं मुझे मुझको मुझसे मेरा मेरी मेरे हमें हमारा हमारी हमारे तुम तुम्हारा तुम्हारी तुम्हारे तेरा तेरी तेरे
अपना अपनी अपने उसका उसकी उसके उसने इसका इसकी इसके कहा कही कहे कहकर कहते कहने बोले बोला बोली बोलीं
देखा देखकर देखते देखने सुनकर सुनिये बात बातें बाहर साथ हाथ ओर तरह बिना बहुत बड़े बड़ा बड़ी पड़ा पड़ी पड़े
खड़े खड़ा डाला डालो डालता चाहिये चाहिए चाहते चाहता चाहती जाती जाते जाना सके सकता सकती सकते सकेगा
रही रहता रहती रहते रहकर रहेगा रखा रखकर रखे ऊपर नीचे आगे पीछे भीतर सारी सारे घूमकर उठे उठा मारे पूछा
गिर गिरे चुका चुकी चुके हुये हुयी बारंबार दूर आयेगी बैठे लौटीं चलाये चलिये समझो
दिखा दिखायी दिखाया दिखाये मिला मिली मिले रखता रखती पाकर आकर जाकर लाकर बनकर बनाया बनाये लगाया लगाये चलाया
सुनाया सुनाये बताया बताये गिराया डाली डाले फेंक फेंका निकला निकले निकाला बैठा बैठी खड़ी उठाया उठाये झुकाया
""".split()
# endings (covers attached postpositions and Hindi verb / plural forms)
_HINDI_ENDINGS = ("ें|ों|ओं|ओ|ैं|ुए|ुआ|में|ों(?:के|की|का|को|से|ने|पर)|जी(?:ने|के|की|का|को|से)|ने(?:से|की|के|का)|"
                  "होकर|करके|ेकर|ीपर|ेसे|ेकी|वाले|ाओ|एगा|ायगा|ेंगे|ेंगी|ूँगा|ूँगी")
_HINDI_NAMES = "(?:श्रीराम|राम|रावण|सीता|लक्ष्मण|सुग्रीव|हनुमान्|इन्द्र|राजन्)(?:को|के|की|से|ने)"
# nukta letters, candra vowels, and candrabindu other than the Sanskrit nasalised l / y / v sandhi
_HINDI_SIGNS = "[\u093c\u0958-\u095f\u090d\u0911\u0945\u0949]|\u0901(?![लयव])"
_HINDI = re.compile(
    r"(?<![\u0900-\u0963])(?:" + "|".join(_HINDI_WORDS) + "|" + _HINDI_NAMES + r")(?![\u0900-\u0963])"
    + r"|(?:" + _HINDI_ENDINGS + r")(?![\u0900-\u0963])|" + _HINDI_SIGNS)
_DEVA_LETTER = re.compile(r"[\u0904-\u0939\u0958-\u0961]")  # independent vowel or consonant

# Junk in non-critical tiers: ASCII letters and digits, Devanagari digits, U+0970, markup / OCR symbols, dagger, ».
# Matches zero critical_smith lines; keep it so.
_JUNK = re.compile(r'[A-Za-z0-9\u0966-\u096f\u0970^_#<>\\~`\[\]()=*@$%&+{}"/\u2020\u00bb]')

# a tier chosen after a junk rejection must be the same verse as the first junk-rejected tier
SAME_VERSE_MIN_BLOCK = 4
SAME_VERSE_COVERAGE = 0.75  # required of both texts

# repeat filter (sarga level)
REPEAT_WINDOW = 8       # neighbours: this many records before and after
REPEAT_FAR_WINDOW = 20  # farther records count too, but only with long blocks (short ones may be refrains)
REPEAT_FAR_MIN_BLOCK = 12
REPEAT_MIN_BLOCK = 6    # shorter matching blocks are ignored
REPEAT_MIN_CHARS = 12   # shorter records are never filtered
REPEAT_EXCLUDE = 0.85
REPEAT_REVIEW = 0.60
# everything except Devanagari letters, vowel signs, virama, candrabindu, anusvara and visarga
_NOT_KEY = re.compile(r"[^\u0901-\u0903\u0904-\u093c\u093e-\u094d\u094e\u094f\u0955-\u0963\u0972-\u097f]")

_ZW = "​‌‍⁠﻿"
_NO_ZW = dict.fromkeys(map(ord, _ZW))


def has_hindi(line: str) -> bool:
    """Hindi marker check for OCR text; zero-width characters are ignored."""
    return bool(_HINDI.search(line.translate(_NO_ZW)))


def has_junk(line: str) -> bool:
    """Junk check for non-critical text: _JUNK, or a letter that is neither Devanagari nor Latin."""
    return bool(_JUNK.search(line)) or any(
        c.isalpha() and not ("\u0900" <= c <= "\u097f" or "\ua8e0" <= c <= "\ua8ff" or "\u1cd0" <= c <= "\u1cff")
        and not unicodedata.name(c, "").startswith("LATIN") for c in line)


def _key(lines) -> str:
    """Comparison form of a text (never rendered): Devanagari letters and signs only."""
    return "".join(_NOT_KEY.sub("", l) for l in lines)


def _matched(a: str, b: str, min_block: int):
    """Positions of a and of b inside their matching blocks of at least min_block characters."""
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    blocks = [m for m in sm.get_matching_blocks() if m.size >= min_block]
    return ({k for m in blocks for k in range(m.a, m.a + m.size)},
            {k for m in blocks for k in range(m.b, m.b + m.size)})


def same_verse(lines, other) -> bool:
    """True when matching blocks cover most of both texts."""
    a, b = _key(lines), _key(other)
    if not a or not b:
        return False
    in_a, in_b = _matched(a, b, SAME_VERSE_MIN_BLOCK)
    return len(in_a) >= SAME_VERSE_COVERAGE * len(a) and len(in_b) >= SAME_VERSE_COVERAGE * len(b)


def clean_lines(v):
    if isinstance(v, str):
        v = v.splitlines()
    if not isinstance(v, list):
        return None
    out = [l.strip() for l in v if isinstance(l, str) and l.strip()]
    return out or None


def ocr_lines(v):
    """Lines from OCR text: drop leading om and zero-width junk; drop lines left empty."""
    out = []
    for l in (clean_lines(v) or []):
        l = l.strip(_ZW + " ").lstrip("ॐ").strip(_ZW + " ")
        l = l.replace("‌।", "।").replace("‌॥", "॥").rstrip(_ZW)
        if l.strip(" ।॥"):
            out.append(l)
    return out or None


def _flags(flags) -> list:
    if isinstance(flags, dict):
        return [k for k, v in flags.items() if v]
    return list(flags or [])


def _sub(text: dict, tier: str) -> dict:
    s = (text or {}).get(tier)
    return s if isinstance(s, dict) else {}


def is_ocr(tier) -> bool:
    return tier in OCR_TIERS


def unavailable_reason(text: dict, flags=None) -> str:
    """'not_a_verse' (parse artifact), 'needs_text_review' when flagged/quarantined, else 'no_text'."""
    fl = _flags(flags)
    if "not_a_verse" in fl:
        return "not_a_verse"
    if ("needs_text_review" in fl or "sharma_quarantined" in fl
            or _sub(text, "vulgate_sharma").get("trust") == "quarantined"
            or _sub(text, "vulgate_gitapress2").get("trust") == "quarantined"):
        return "needs_text_review"
    return "no_text"


def select_text(text: dict, flags=None):
    """Return (lines, tier, edition_label, reason). On success reason is None; otherwise lines/tier/label are None."""
    text = text if isinstance(text, dict) else {}
    if "not_a_verse" in _flags(flags):
        return None, None, None, "not_a_verse"
    hindi = False
    junk = None  # lines of the first junk-rejected tier
    for tier in TIERS:
        sub = _sub(text, tier)
        # Sharma and second-scan Gita Press OCR are audio-safe only when explicitly trusted
        if tier in ("vulgate_sharma", "vulgate_gitapress2") and sub.get("trust") != "ok":
            continue
        if tier == "critical_smith":
            lines = clean_lines(sub.get("punctuated_derived")) or clean_lines(sub.get("lines"))
        elif tier in OCR_TIERS:
            lines = ocr_lines(sub.get("lines"))
        else:
            lines = clean_lines(sub.get("lines"))
        if not lines or not _DEVA_LETTER.search("".join(lines)):
            continue
        if tier != "critical_smith" and any(has_junk(l) for l in lines):
            junk = junk or lines
            continue
        if tier in OCR_TIERS and any(has_hindi(l) for l in lines):
            hindi = True
            continue
        if junk and not same_verse(junk, lines):
            break  # the fallback may be another verse (or only part of this one): hold
        return lines, tier, EDITIONS[tier], None
    if junk:
        return None, None, None, "junk_in_text"
    return None, None, None, "hindi_in_text" if hindi else unavailable_reason(text, flags)


def render_padas(lines):
    """Selected lines -> (padas, meter, reason). The one place render input is built.

    Meter is detected while ';' still marks quarters; in the padas ';' becomes a single space and trailing dandas
    are dropped. reason is None on success, else 'no_text' or 'meter_unrecognised' (padas and meter then None).
    meter is None for anushtubh (the render default), else a reference-bank name.
    """
    lines = list(lines or [])
    padas = [_TRAILING.sub("", re.sub(r" {2,}", " ", l.replace(";", " "))).strip() for l in lines]
    if not padas or not all(padas):
        return None, None, "no_text"
    meter = classify(lines)
    if meter is None:
        return None, None, "meter_unrecognised"
    return padas, None if meter == ANUSHTUBH else meter, None


def find_repeats(records) -> dict:
    """Backup-text records of one sarga that would repeat their neighbours. Pure; text is only compared, never changed.

    records: [(verse_id, tier, lines)] for the renderable records of one sarga, in verse order.
    Returns {verse_id: (reason, other_verse_id, coverage)} for the records not to render:
      'repeats_neighbour'  >= 0.85 of the record is covered by kept neighbours together;
      'overlap_review'     >= 0.60 is covered (other = main overlapping neighbour, coverage = of this record), or the
                           record covers >= 0.85 of one kept neighbour (coverage = of that neighbour).
      'far_repeat'         applied afterwards: >= 0.85 is covered by one kept record anywhere in the sarga, through
                           blocks of at least REPEAT_FAR_MIN_BLOCK characters.
    Neighbours are the records within REPEAT_WINDOW; for own coverage, records up to REPEAT_FAR_WINDOW away also count,
    through blocks of at least REPEAT_FAR_MIN_BLOCK characters.
    critical_smith records and records under REPEAT_MIN_CHARS are always kept. Backups are decided longest first, so
    of two backups the contained one is dropped and the longer one stays.
    """
    ids = [r[0] for r in records]
    norm = [_key(r[2]) for r in records]
    fixed = {i for i, r in enumerate(records) if r[1] == "critical_smith" or len(norm[i]) < REPEAT_MIN_CHARS}
    order = sorted((i for i in range(len(records)) if i not in fixed), key=lambda i: (-len(norm[i]), i))
    cache = {}

    def matched(i, j):
        """Positions of record i and of record j inside their matching blocks (longer blocks when far apart)."""
        if (i, j) not in cache:
            far = abs(i - j) > REPEAT_WINDOW
            cache[i, j] = _matched(norm[i], norm[j], REPEAT_FAR_MIN_BLOCK if far else REPEAT_MIN_BLOCK)
        return cache[i, j]

    def near(i, kept, window=REPEAT_WINDOW):
        return [j for j in range(i - window, i + window + 1) if j != i and j in kept]

    held_for_containing = {}  # i -> (other id, fraction of the other covered)
    while True:
        kept, out = set(fixed), {}
        for i in order:
            union, main, most = set(), None, 0
            for j in near(i, kept, REPEAT_FAR_WINDOW):
                pos = matched(i, j)[0]
                union |= pos
                if len(pos) > most:
                    main, most = ids[j], len(pos)
            cov = len(union) / len(norm[i])
            if cov >= REPEAT_EXCLUDE:
                out[ids[i]] = ("repeats_neighbour", main, cov)
            elif i in held_for_containing:
                out[ids[i]] = ("overlap_review", *held_for_containing[i])
            elif cov >= REPEAT_REVIEW:
                out[ids[i]] = ("overlap_review", main, cov)
            else:
                kept.add(i)
        # A kept backup that contains a whole kept neighbour is held. It then stops counting as kept, so decide
        # again from the start: nothing may be dropped as a repeat of a record that is not rendered.
        for i in (i for i in order if i in kept):
            found = [(len(matched(i, j)[1]) / len(norm[j]), ids[j]) for j in near(i, kept)
                     if len(norm[j]) >= REPEAT_MIN_CHARS]
            frac, other = max(found, default=(0, None))
            if frac >= REPEAT_EXCLUDE:
                held_for_containing[i] = (other, frac)
                break
        else:
            break

    # Far repeats: a backup mostly covered by ONE rendered record anywhere in the sarga (long blocks only). Longest
    # first, and a partner is critical or already decided as kept, so every partner is still rendered at the end.
    rendered = set(fixed)
    for i in (i for i in order if ids[i] not in out):
        found = [(len(_matched(norm[i], norm[j], REPEAT_FAR_MIN_BLOCK)[0]) / len(norm[i]), ids[j])
                 for j in sorted(rendered) if j != i]
        cov, other = max(found, key=lambda f: f[0], default=(0, None))
        if cov >= REPEAT_EXCLUDE:
            out[ids[i]] = ("far_repeat", other, cov)
        else:
            rendered.add(i)
    return out
