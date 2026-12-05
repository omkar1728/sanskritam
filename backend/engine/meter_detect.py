"""Meter detection from syllable weights (pure stdlib). Names are keys of the Vagdhenu reference bank.

classify(lines) -> meter name, or None when the shape is not recognised (callers hold the verse).
"""
from __future__ import annotations

import re
from statistics import median

ANUSHTUBH = "anuṣṭubh"
UPAJATI = "upajāti"
VAMSHASTHA = "vaṃśastha"
INDRAVAMSHA = "indravaṃśā"

# weights of all syllables but the last, which is free
PATTERNS = {
    "indravajrā": "GGLGGLLGLG",
    "upendravajrā": "LGLGGLLGLG",
    VAMSHASTHA: "LGLGGLLGLGL",
    INDRAVAMSHA: "GGLGGLLGLGL",
}

_INDEPENDENT = frozenset("अआइईउऊऋॠऌॡएऐओऔ")
_LONG_INDEPENDENT = frozenset("आईऊॠॡएऐओऔ")
_LONG_MATRA = frozenset("ाीूॄॣेैोौ")
_SHORT_MATRA = frozenset("िुृॢ")
_VIRAMA = "्"
# keep U+0901..U+0963 and spaces: drops dandas, digits, avagraha-range extras, ZW characters, punctuation
_DROP = re.compile(r"[^ँ-ॣ ]")


def _consonant(c: str) -> bool:
    return "क" <= c <= "ह" or "क़" <= c <= "य़"


def weights(line: str) -> str:
    """'G'/'L' per syllable. Word spaces are ignored, so a cluster across a space lengthens too."""
    q = _DROP.sub("", line.replace(";", " ")).replace(" ", "").replace("़", "")
    out: list[str] = []
    i, n = 0, len(q)
    while i < n:
        c = q[i]
        nxt = q[i + 1] if i + 1 < n else ""
        if c in _INDEPENDENT:
            out.append("G" if c in _LONG_INDEPENDENT else "L")
            i += 1
        elif _consonant(c):
            if nxt == _VIRAMA:
                j = i
                while j + 1 < n and _consonant(q[j]) and q[j + 1] == _VIRAMA:
                    j += 2
                # cluster, or virama consonant(s) closing the line
                cluster = j >= n or _consonant(q[j])
                if out and cluster:
                    out[-1] = "G"
                i = j
            elif nxt in _LONG_MATRA:
                out.append("G")
                i += 2
            elif nxt in _SHORT_MATRA:
                out.append("L")
                i += 2
            else:
                out.append("L")
                i += 1
        else:
            if c in "ंः" and out:  # candrabindu alone adds no weight
                out[-1] = "G"
            i += 1
    return "".join(out)


def _quarters(line: str) -> list[str]:
    if ";" in line:
        return [w for w in (weights(p) for p in line.split(";")) if w]
    w = weights(line)
    if len(w) in (22, 24):
        half = len(w) // 2
        return [w[:half], w[half:]]
    return [w]


def _matches(quarter: str, names=tuple(PATTERNS)) -> bool:
    return any(len(quarter) == len(PATTERNS[n]) + 1 and quarter.startswith(PATTERNS[n]) for n in names)


def _uneven(line: str) -> bool:
    """';' splits the half-line 11+12 or 12+13 (either order): the shape of ardhasama meters."""
    return ";" in line and sorted(map(len, _quarters(line))) in ([11, 12], [12, 13])


def _split_odd(w: str) -> list[str] | None:
    """Quarters of a 23/25-syllable line without ';': an exact split, else [w] if one end is a clean quarter
    (one noisy syllable elsewhere), else None (nothing says it is not ardhasama)."""
    n = len(w) // 2
    for cut in (n, n + 1):
        if _matches(w[:cut]) and _matches(w[cut:]):
            return [w[:cut], w[cut:]]
    return [w] if _matches(w[:n]) or _matches(w[-n:]) else None


def _all_match(quarters: list[str], name: str) -> bool:
    pat = PATTERNS[name]
    return bool(quarters) and all(len(q) == len(pat) + 1 and q.startswith(pat) for q in quarters)


def classify(lines) -> str | None:
    lines = list(lines or [])
    if not lines:
        return None
    counts = [len(weights(l)) for l in lines]
    # two marked 15-syllable quarters per line (e.g. malini) are not two merged anushtubh lines
    if all(";" in l and [len(q) for q in _quarters(l)] == [15, 15] for l in lines):
        return None
    if median(counts) <= 19 or all(30 <= c <= 34 for c in counts):
        return ANUSHTUBH  # default; also covers noisy, short and merged records
    tri = all(21 <= c <= 23 for c in counts)
    jagati = all(24 <= c <= 25 for c in counts)
    if not (tri or jagati):
        return None
    quarters: list[str] = []
    for line, count in zip(lines, counts):
        if ";" not in line and count in (23, 25):
            split = _split_odd(weights(line))
            if split is None:
                return None
            quarters += split
        else:
            quarters += _quarters(line)
    # no reference clip exists for puspitagra / aparavaktra: unequal halves must be a true mix of the known four
    if any(map(_uneven, lines)) and not all(map(_matches, quarters)):
        return None
    if tri:
        return next((m for m in PATTERNS if _all_match(quarters, m)), UPAJATI)
    if counts.count(25) > 1:
        return None
    if any(c == 24 and [len(q) for q in _quarters(l)] != [12, 12] for l, c in zip(lines, counts)):
        return None
    return INDRAVAMSHA if _all_match(quarters, INDRAVAMSHA) else VAMSHASTHA


# Strict check for the long-meter names (used by the Mahabharata / Harivamsha converter, not by classify, which
# tags every other tristubh upajati and every other jagati vamshastha).
_TRISHTUBH = ("indravajrā", "upendravajrā")
_JAGATI = (VAMSHASTHA, INDRAVAMSHA)
# labels for held records only: never a meter tag
_SHALINI = "GGGGGLGGLG"
_VATORMI = "GGGGLLGGLG"


def _record_quarters(lines) -> list[str]:
    out: list[str] = []
    for line in lines:
        w = weights(line)
        if ";" not in line and len(w) in (23, 25):
            out += _split_odd(w) or [w]
        else:
            out += _quarters(line)
    return out


def strict_reject(lines, meter: str) -> str | None:
    """None when the quarters really have the shape of the tagged long meter, else a sub-category for the hold.

    A quarter fits when all syllables but the last (free) equal a pattern of the tag's family: indravajra /
    upendravajra, or vamshastha / indravamsha. Two quarters are expected per line, and at most one in four
    may fail to fit (rounded down, so none in a one-line record).
    """
    if meter == ANUSHTUBH:
        return None
    family = _JAGATI if meter in _JAGATI else _TRISHTUBH
    lines = list(lines)
    quarters = _record_quarters(lines)
    expected = max(len(quarters), 2 * len(lines))
    if expected - sum(_matches(q, family) for q in quarters) <= expected // 4:
        return None
    if family == _JAGATI:
        return "irregular-jagati"
    bodies = [q[:-1] for q in quarters]
    for label, shapes in (("shalini-shaped", (_SHALINI,)), ("vatormi-shaped", (_VATORMI,)),
                          ("shalini-vatormi-mixed", (_SHALINI, _VATORMI))):
        if 2 * sum(b in shapes for b in bodies) >= expected:
            return label
    return "irregular-trishtubh"


# ---------------------------------------------------------------------------
# Mahabharata / Southern meter choice (used by the Mahabharata converter only; classify, and so the Ramayana
# output, is unchanged).

# further reference-bank meters with one fixed quarter: weights of all syllables but the last (free).
# vrutta-1 (an unnamed clip) and the gadya (prose) clips are never chosen.
EXACT_PATTERNS = {
    "pramāṇikā": "LGLGLGL",
    "śālinī": _SHALINI,
    "rathoddhatā": "GLGLLLGLGL",
    "drutavilambita": "LLLGLLGLLGL",
    "bhujaṅgaprayāta": "LGGLGGLGGLG",
    "vasantatilakā": "GGLGLLLGLLGLG",
    "mālinī": "LLLLLLGGGLGGLG",
    "śārdūlavikrīḍita": "GGGLLGLGLLLGGGLGGL",
    "sragdharā": "GGGGLGGLLLLLLGGLGGLG",
}

SHALINI = "śālinī"
UNMATCHED = "unmatched-shape"
# Closest clip when no meter really matches (always marked meter_fallback in the records). The render duration is
# set from the text's own syllable count, so the clip only lends the chant tune: pick the same quarter length.
# Vatormi (GGGGLLGGLGG, no clip) differs from shalini in 2 of 11 weights and from indravajra in 3.
FALLBACK_BY_CATEGORY = {
    "shalini-shaped": SHALINI,
    "vatormi-shaped": SHALINI,
    "shalini-vatormi-mixed": SHALINI,
    "irregular-trishtubh": UPAJATI,      # the ordinary mixed epic trishtubh
    "irregular-jagati": VAMSHASTHA,      # the ordinary epic jagati
}
# unmatched-shape: (highest quarter length, clip) for the most common quarter length of the record. A "quarter"
# longer than 21 (the longest in the bank) is an unmarked half-line: it is halved until it is not.
FALLBACK_BY_LENGTH = ((9, ANUSHTUBH), (11, UPAJATI), (13, VAMSHASTHA), (14, "vasantatilakā"), (17, "mālinī"),
                      (19, "śārdūlavikrīḍita"), (21, "sragdharā"))


def _quarters_of(line: str, n: int) -> list[str]:
    """Quarters of a line for a meter with n syllables per quarter (an unmarked line of 2n or 4n is cut)."""
    w = weights(line)
    if ";" not in line and len(w) in (2 * n, 4 * n):
        return [w[i:i + n] for i in range(0, len(w), n)]
    return _quarters(line)


def match_exact(lines) -> str | None:
    """A meter of EXACT_PATTERNS that the record really has: every quarter has its length, two quarters are
    expected per line, and at most one expected quarter in four (rounded down) is missing or does not fit."""
    lines = list(lines or [])
    for name, pat in EXACT_PATTERNS.items():
        n = len(pat) + 1
        quarters = [q for l in lines for q in _quarters_of(l, n)]
        if not quarters or any(len(q) != n for q in quarters):
            continue
        expected = max(len(quarters), 2 * len(lines))
        if expected - sum(q.startswith(pat) for q in quarters) <= expected // 4:
            return name
    return None


def _fallback(lines, category: str) -> str:
    if category in FALLBACK_BY_CATEGORY:
        return FALLBACK_BY_CATEGORY[category]
    quarters = _record_quarters(lines)
    lengths = []
    for q in quarters:
        parts = [len(q)]
        while parts[0] > 21:
            parts = [x for n in parts for x in (n // 2, n - n // 2)]
        lengths += parts
    if not lengths:
        return ANUSHTUBH
    n = max(sorted(set(lengths)), key=lengths.count)  # a tie takes the shorter length
    if n == 11 and 2 * sum(q[:-1] in (_SHALINI, _VATORMI) for q in quarters) >= len(quarters):
        return SHALINI
    return next((clip for top, clip in FALLBACK_BY_LENGTH if n <= top), ANUSHTUBH)


def _anushtubh_length(n: int) -> bool:
    """A quarter, half-verse or whole line of two halves, one syllable either way."""
    return 7 <= n <= 9 or 15 <= n <= 17 or 31 <= n <= 33


def choose_meter(lines) -> tuple[str, str | None]:
    """(bank meter name, None) for a real match, else (closest clip, category of the unmatched record).

    '<meter>-near': the record keeps that clip but does not really match it: an exact-pattern meter with a quarter
    that does not fit, or an anushtubh by default whose lines mostly do not have anushtubh lengths.
    """
    lines = list(lines or [])
    exact = match_exact(lines)
    if exact:
        pat = EXACT_PATTERNS[exact]
        fits = all(q.startswith(pat) for l in lines for q in _quarters_of(l, len(pat) + 1))
        return exact, None if fits else f"{exact}-near"
    tag = classify(lines)
    category = UNMATCHED if tag is None else strict_reject(lines, tag)
    if category is None:
        sizes = [n for n in (len(weights(l)) for l in lines) if n]
        if tag == ANUSHTUBH and 2 * sum(not _anushtubh_length(n) for n in sizes) > len(sizes):
            return tag, f"{ANUSHTUBH}-near"
        return tag, None
    return _fallback(lines, category), category


def quarter_note(lines) -> str:
    """Quarter syllable counts, '+' within a line and '/' between lines."""
    return "/".join("+".join(str(len(q)) for q in _quarters(l)) for l in lines)
