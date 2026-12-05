"""pipeline_import tests. All verse text and audio bytes here are FIXTURES, not real verses or renders."""
import json

import pytest

from backend.app import db, pipeline_import as PI, verses
from pipeline.schema import parse_record
from pipeline.segments import SegmentWriter
from pipeline.stores import LocalStore

VOICE = "voice_armA_ema_2026-06-11.pt"
ALIGN = b'{"fixture": true, "lines": []}'
TABLES = ("verses", "jobs", "assets")


def rec(n, **kw):
    return {"verse_id": f"baala-001-{n:03d}", "work": "ramayana", "book": "baala", "chapter": 1, "seq": n,
            "text_variant": "critical_smith", "padas": [f"FIXTURE pada {n} a", f"FIXTURE pada {n} b"], **kw}


def entry(r, **kw):
    return {"verse_id": r["verse_id"], "work": "ramayana", "book": r["book"], "chapter": r["chapter"],
            "seq": r["seq"], "status": "ok", "text_variant": r["text_variant"],
            "text_sha256": parse_record(r).text_sha256(), "params_hash": "ph1", "steps": 10, "seed": 50,
            "voice": VOICE, "meter": "anuṣṭubh", "duration_s": 3.5, "run_id": "fixture-run",
            "created_at": "2026-01-01T00:00:00+00:00", **kw}


def make(tmp_path, records, items, run="fx"):
    root = tmp_path / "store"
    root.mkdir(exist_ok=True)
    w = SegmentWriter(tmp_path / "scratch", run, "w0", LocalStore(root))
    for e, mp3, align in items:
        w.add(e, mp3, align)
    w.seal()
    inp = tmp_path / "in.jsonl"
    inp.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    return root, [str(inp)]


def n_rows():
    return {t: db.q1(f"SELECT count(*) c FROM {t}")["c"] for t in TABLES}


@pytest.fixture()
def app_db(pg, mem_storage):
    db.init()
    return mem_storage


def test_import_dry_run_and_idempotent(app_db, tmp_path):
    a, b = rec(1), rec(2)
    root, inp = make(tmp_path, [a, b], [(entry(a), b"MP3-ONE", ALIGN),
                                        (entry(b, status="align_failed", meter=None), b"MP3-TWO", None)])
    dry = PI.run(root, inp, dry_run=True)
    assert dry["counts"]["imported"] == 2
    assert n_rows() == dict.fromkeys(TABLES, 0) and not app_db._d

    r = PI.run(root, inp)
    assert r["counts"]["imported"] == 2 and r["counts"]["new_verses"] == 2 and not r["skipped"]
    v = verses.present(db.q1("SELECT * FROM verses WHERE id=?", ("ramayana-baala-001-001",)))
    assert v["text"] == a["padas"] and v["origin"] == "pipeline"
    assert v["source"]["work"] == "Rāmāyaṇa" and a["verse_id"] in v["source"]["reference"]
    assert v["source"]["edition"] == PI.EDITIONS["critical_smith"]
    j = db.q1("SELECT * FROM jobs WHERE verse_id=?", (v["id"],))
    assert (j["status"], j["executor"], j["device"], j["progress"], j["steps"], j["seed"], j["voice_id"]) == \
        ("done", "pipeline", "cuda", 1, 10, 50, "armA")
    assert db.q1("SELECT name FROM meters WHERE id=?", (j["meter_id"],))["name"] == "anuṣṭubh"
    assert j["finished_at"].year == 2026 and j["finished_at"].month in (1, 12)
    assert json.loads(j["log"]) == {"run_id": "fixture-run", "params_hash": "ph1",
                                    "text_sha256": entry(a)["text_sha256"], "text_variant": "critical_smith"}
    s = db.q1("SELECT * FROM assets WHERE job_id=?", (j["id"],))
    assert s["wav_key"] is None and s["duration"] == 3.5
    assert app_db.read_bytes(s["mp3_key"]) == b"MP3-ONE" and app_db.read_bytes(s["alignment_key"]) == ALIGN
    s2 = db.q1("SELECT a.* FROM assets a JOIN jobs j ON j.id=a.job_id WHERE j.verse_id='ramayana-baala-001-002'")
    assert s2["alignment_key"] is None and app_db.read_bytes(s2["mp3_key"]) == b"MP3-TWO"

    again = PI.run(root, inp)
    assert again["counts"] == {"already_imported": 2}
    assert n_rows() == dict.fromkeys(TABLES, 2)

    # a newer render with other params adds a job; the old one stays
    make(tmp_path, [a, b], [(entry(a, params_hash="ph2", created_at="2026-02-01T00:00:00+00:00"), b"MP3-NEW", ALIGN)],
         run="fy")
    assert PI.run(root, inp)["counts"]["imported"] == 1
    assert n_rows() == {"verses": 2, "jobs": 3, "assets": 3}


def test_skips_and_filters(app_db, tmp_path):
    ok, stale, voice, meter, failed, absent = (rec(n) for n in range(1, 7))
    other = rec(7, chapter=2)
    root, inp = make(tmp_path, [ok, stale, voice, meter, failed, other], [
        (entry(ok), b"m", ALIGN), (entry(stale, text_sha256="0" * 64), b"m", ALIGN),
        (entry(voice, voice="nope.pt"), b"m", ALIGN), (entry(meter, meter="nope"), b"m", ALIGN),
        (entry(failed, status="failed"), None, None), (entry(absent), b"m", ALIGN), (entry(other), b"m", ALIGN)])
    r = PI.run(root, inp, book="baala", chapters="1")
    assert r["counts"] == {"imported": 1, "new_verses": 1, "without_alignment": 0, "stale_or_not_in_input": 2,
                           "unknown_voice": 1, "unknown_meter": 1, "failed_in_store": 1, "filtered_out": 1}
    assert n_rows() == dict.fromkeys(TABLES, 1)
    assert PI.run(root, inp, book="yuddha")["counts"] == {"filtered_out": 7}


def test_existing_verse_never_modified(app_db, tmp_path):
    a, b, c = rec(1), rec(2), rec(3)
    stored = {1: ["FIXTURE pada 1 a ।", "FIXTURE pada 1 b ॥"], 2: ["FIXTUREpada 2 a", "FIXTURE pada 2 b"],
              3: ["FIXTURE other words"]}
    for n, text in stored.items():
        verses.insert({"id": f"ramayana-baala-001-{n:03d}", "text": text,
                       "source": {"work": "FIXTURE", "reference": str(n)}}, "user")
    before = db.q("SELECT * FROM verses ORDER BY id")
    root, inp = make(tmp_path, [a, b, c], [(entry(x), b"m", ALIGN) for x in (a, b, c)])
    r = PI.run(root, inp)
    assert r["counts"]["imported"] == 3 and r["counts"]["new_verses"] == 0
    assert r["text_differs"] == ["ramayana-baala-001-003"] and r["spacing_differs"] == ["ramayana-baala-001-002"]
    assert db.q("SELECT * FROM verses ORDER BY id") == before


def test_failed_upload_leaves_nothing_and_retry_works(app_db, tmp_path, monkeypatch, capsys):
    a = rec(1)
    root, inp = make(tmp_path, [a], [(entry(a), b"m", ALIGN)])
    real = app_db.put_bytes

    def boom(key, data, content_type=""):
        if key.endswith("alignment.json"):
            raise RuntimeError("injected upload failure")
        real(key, data, content_type)

    monkeypatch.setattr(app_db, "put_bytes", boom)
    assert PI.main(["--store", str(root), "--input", *inp]) == 1
    assert "injected upload failure" in capsys.readouterr().out
    assert n_rows() == dict.fromkeys(TABLES, 0)
    monkeypatch.setattr(app_db, "put_bytes", real)
    assert PI.main(["--store", str(root), "--input", *inp]) == 0
    assert n_rows() == dict.fromkeys(TABLES, 1)


def test_missing_store_dir(tmp_path):
    with pytest.raises(SystemExit):
        PI.run(tmp_path / "nope", [])
