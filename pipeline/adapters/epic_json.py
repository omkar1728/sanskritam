"""Repo test_data adapter: <root>/<kanda>/sarga_NNN/verse_NNN.json (SPEC 5.2, D8/D23 as overridden)."""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..schema import parse_record

KANDA_ORDER = ["baala", "ayodhya", "aranya", "kishkindha", "sundara", "yuddha", "uttara"]
_SARGA = re.compile(r"sarga_(\d+)$")
_VERSE = re.compile(r"verse_(\d+)\.json$")


def pick_text(text: dict, flags=None):
    """Return (tier, lines, fallback, ocr, reason) via backend.engine.epic_text (imported lazily); tier None when unusable."""
    from backend.engine.epic_text import is_ocr, select_text
    lines, tier, _label, reason = select_text(text, flags)
    if tier is None:
        return None, None, False, False, reason
    return tier, lines, tier != "critical_smith", is_ocr(tier), None


def render_input(lines):
    """(padas, meter, reason) via backend.engine.epic_text.render_padas (imported lazily)."""
    from backend.engine.epic_text import render_padas
    return render_padas(lines)


def _kanda_dirs(root: Path) -> list:
    dirs = [p for p in root.iterdir() if p.is_dir()]
    rank = {n: i for i, n in enumerate(KANDA_ORDER)}
    return sorted(dirs, key=lambda p: (rank.get(p.name, len(rank)), p.name))


def iter_records(root, on_invalid=None, on_skip=None, work: str = "ramayana"):
    root = Path(root)
    for kd in _kanda_dirs(root):
        for sd in sorted(p for p in kd.iterdir() if p.is_dir() and _SARGA.match(p.name)):
            for vf in sorted(p for p in sd.iterdir() if _VERSE.match(p.name)):
                try:
                    d = json.loads(vf.read_text(encoding="utf-8"))
                except ValueError as e:
                    if on_invalid:
                        on_invalid(str(root), str(vf), f"bad json: {e}")
                    continue
                if not isinstance(d, dict) or "text" not in d:
                    if on_skip:
                        on_skip(str(root), str(vf))
                    continue
                vid = d.get("id") or ""
                variant, lines, fb, ocr, reason = pick_text(d["text"], d.get("flags"))
                if variant is None:
                    if on_invalid:
                        on_invalid(str(root), vid or str(vf), reason)
                    continue
                padas, meter, reason = render_input(lines)
                if reason:
                    if on_invalid:
                        on_invalid(str(root), vid or str(vf), reason)
                    continue
                try:
                    rec = {"verse_id": vid, "work": work, "book": kd.name,
                           "chapter": d.get("sarga", int(_SARGA.match(sd.name).group(1))),
                           "seq": d.get("seq_in_sarga"), "text_variant": variant, "text_fallback": fb,
                           "text_ocr": ocr, "padas": padas}
                    if meter:
                        rec["meter"] = meter
                    yield parse_record(rec)
                except ValueError as e:
                    if on_invalid:
                        on_invalid(str(root), vid or str(vf), str(e))
