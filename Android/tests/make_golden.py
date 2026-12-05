"""Regenerate fixtures/golden: FIXTURE DATA ONLY. No verse text, no real audio.

    uv run python Android/tests/make_golden.py

golden/library/      a library with several tiny packs and two books
golden/expected.json what a reader must get for every key
"""
import hashlib
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import packfmt  # noqa: E402

GOLDEN = HERE / "fixtures" / "golden"
TARGET = 1200
NOTICES = ["FIXTURE library: placeholder data for tests only. UTF-8 check: é ā ṣ"]
VID = "ramayana-fixture-001-001"


def fake_audio(n, tag):
    """Not an MP3: a marker, then every byte value, to test binary transfer."""
    head = f"FIXTURE not real audio {tag} ".encode()
    return (head + bytes(range(256)) * (n // 256 + 1))[:n]


def records():
    k = {"number": 1, "name_sa": None, "name_en": "FIXTURE kanda"}
    base = "epics/ramayana/kandas/1/sargas"
    ref = {"job_id": 1, "meter_id": "fixture-meter", "voice_id": "fixture-voice", "steps": 1, "duration": 1.5}
    yield "common", "epics", [{"id": "ramayana", "name": "FIXTURE epic", "kanda_count": 1, "verse_count": 2}]
    yield "common", "epics/ramayana/kandas", [{**k, "sarga_count": 1, "verse_count": 2}]
    yield "common", "meters", [{"id": "fixture-meter", "name": "FIXTURE meter", "syllable_count": None,
                                "sec_per_syll": 0.5, "is_prose": False}]
    yield "common", "voices", [{"id": "fixture-voice", "name": "FIXTURE voice", "notice": None}]
    yield "ramayana-k1", base, [{"sarga": 1, "title_hi": None, "title_en": "FIXTURE sarga", "verse_count": 2}]
    yield "ramayana-k1", base + "/1", {
        "kanda": k, "sarga": 1, "layer": "critical", "meta": {"title_en": "FIXTURE sarga é ā ṣ"},
        "verses": [{"id": f"fixture-001-00{i}", "text": {"critical_smith": {"lines": [f"FIXTURE line {i}"]}}}
                   for i in (1, 2)], "prev": None, "next": None}
    yield "ramayana-k1", base + "/1/chants", {VID: [ref]}
    yield "ramayana-k1", f"verses/{VID}", {
        "id": VID, "title": "FIXTURE verse", "text": ["FIXTURE line 1"],
        "source": {"work": "FIXTURE", "reference": "FIXTURE"}, "notes": None, "meter_hint": None,
        "meanings": {"words": [], "summary": None}}
    yield "ramayana-k1", "jobs/1", {"id": 1, "verse_id": VID, "meter_id": "fixture-meter",
                                    "voice_id": "fixture-voice", "executor": "fixture", "device": "cpu",
                                    "steps": 1, "status": "done", "progress": 1.0, "error": None, "log": None,
                                    "asset": {"duration": 1.5, "aligned": True}}
    yield "ramayana-k1", "jobs/1/alignment", {"audio_duration": 1.5, "lines": [{"words": [
        {"text": "FIXTURE", "slp1": "FIXTURE", "start": 0.4, "end": 1.0, "syllables": []}]}]}


def items():
    for book, key, obj in records():
        yield book, key, packfmt.json_bytes(obj), "gz"
    yield "ramayana-k1", "jobs/1/audio.mp3", fake_audio(700, "A"), "raw"
    # same blob under a second key: two entries sharing one location
    yield "ramayana-k1", "jobs/2/audio.mp3", fake_audio(700, "A"), "raw"
    yield "ramayana-k1", "jobs/3/audio.mp3", fake_audio(900, "B"), "raw"


def build(dest):
    dest = Path(dest)
    packfmt.write_packs(items(), dest / "library", target_size=TARGET, library_id="fixture-golden", notices=NOTICES)
    reader = packfmt.PackReader(dest / "library")
    expected = {}
    for book, key, data, codec in items():
        e = {"book": book, "codec": codec, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        if codec == "gz":
            e["json"] = json.loads(data)
        assert reader.get(key) == data
        expected[key] = e
    text = json.dumps({"note": "FIXTURE; size and sha256 describe DECODED bytes", "keys": expected},
                      ensure_ascii=False, indent=1, sort_keys=True)
    (dest / "expected.json").write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    shutil.rmtree(GOLDEN, ignore_errors=True)
    build(GOLDEN)
    print(f"wrote {GOLDEN}")
