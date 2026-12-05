"""Import finished results of a LOCAL pipeline work store into the app, so the reader and Learn player play them.

Usage: uv run python -m backend.app.pipeline_import --store PATH --input FILE.jsonl [FILE...]
       [--book baala] [--chapters 1-10] [--dry-run]

The store must already be merged from S3 (pipeline/merge.py). For each winning entry (catalog.load_state) with
status ok / align_failed: a library verse `ramayana-<verse_id>` is inserted if missing (existing rows are never
modified), plus a done 'pipeline' job and its asset. Existing jobs and assets are never changed or deleted.
Idempotent on (verse, params_hash, text_sha256). --dry-run writes nothing.
"""
import argparse
import json
import sys
import unicodedata
from collections import Counter
from datetime import datetime
from pathlib import Path

from backend.engine.epic_text import EDITIONS
from backend.engine.meter_detect import ANUSHTUBH
from pipeline.adapters import jsonl
from pipeline.catalog import load_state
from pipeline.planner import parse_chapters
from pipeline.segments import GOOD_STATUSES, blob_path
from pipeline.stores import LocalStore

from . import db, queue, storage, verses

EXECUTOR = "pipeline"
SOURCE_WORK = "Rāmāyaṇa"


class Skip(Exception):
    def __init__(self, reason, detail=""):
        super().__init__(detail)
        self.reason, self.detail = reason, detail


def _words(lines) -> list[str]:
    """Words without dandas and punctuation."""
    text = " ".join(lines)
    return "".join(" " if unicodedata.category(c).startswith("P") or c == "|" else c for c in text).split()


def compare_text(stored: list[str], padas: list[str]):
    """None (same words), 'spacing' (only word breaks differ) or 'words'. Dandas/punctuation/line breaks ignored."""
    a, b = _words(stored), _words(padas)
    if a == b:
        return None
    return "spacing" if "".join(a) == "".join(b) else "words"


def _load_records(paths) -> tuple[dict, list]:
    records, bad = {}, []
    for r in jsonl.iter_records(paths, lambda src, where, msg: bad.append(f"{src} {where}: {msg}")):
        records.setdefault(r.verse_id, []).append(r)
    return records, bad


def _already_imported(lib_id: str, entry: dict) -> bool:
    for j in db.q("SELECT log FROM jobs WHERE verse_id=? AND executor=? AND status='done'", (lib_id, EXECUTOR)):
        try:
            log = json.loads(j["log"])
            if log["params_hash"] == entry.get("params_hash") and log["text_sha256"] == entry.get("text_sha256"):
                return True
        except (ValueError, KeyError, TypeError):
            continue
    return False


def _blob(store, entry: dict, kind: str) -> bytes:
    ref = entry[kind]
    try:
        data = store.read_range(blob_path(entry, kind), ref["off"], ref["len"])
    except (OSError, KeyError) as e:
        raise Skip("missing_blob", f"{kind}: {e}")
    if not data or len(data) != ref["len"]:
        raise Skip("missing_blob", f"{kind}: got {len(data)} of {ref['len']} bytes")
    return data


def _verse_row(rec) -> dict:
    ref = f"{rec.book} sarga {rec.chapter}, verse id {rec.verse_id}"
    return {"id": f"ramayana-{rec.verse_id}", "title": f"{SOURCE_WORK} {ref}", "text": list(rec.padas),
            "source": {"work": SOURCE_WORK, "reference": ref, "edition": EDITIONS[rec.text_variant]}}


def _write(lib_id, rec, entry, meter_id, voice_id, mp3, align, new_verse):
    """One transaction: a failed upload rolls back the verse, job and asset rows."""
    log = json.dumps({k: entry.get(k) for k in ("run_id", "params_hash", "text_sha256", "text_variant")},
                     ensure_ascii=False)
    st = storage.get()
    with db.tx():
        if new_verse:
            verses.insert(_verse_row(rec), EXECUTOR)
        jid = db.q1("INSERT INTO jobs(verse_id,meter_id,voice_id,executor,device,steps,seed,status,progress,log,"
                    "finished_at) VALUES(?,?,?,?,'cuda',?,?,'done',1,?,?) RETURNING id",
                    (lib_id, meter_id, voice_id, EXECUTOR, entry["steps"], entry["seed"], log,
                     datetime.fromisoformat(entry["created_at"])))["id"]
        mp3_key, align_key = queue.key(jid, "chant.mp3"), None
        st.put_bytes(mp3_key, mp3, "audio/mpeg")
        if align is not None:
            align_key = queue.key(jid, "alignment.json")
            st.put_bytes(align_key, align, "application/json")
        db.x("INSERT INTO assets(job_id,mp3_key,wav_key,alignment_key,duration) VALUES(?,?,NULL,?,?)",
             (jid, mp3_key, align_key, entry.get("duration_s")))


def run(store_path, inputs, book=None, chapters=None, dry_run=False) -> dict:
    """Returns {'dry_run', 'counts', 'skipped': {reason: [..]}, 'text_differs': [..], 'spacing_differs': [..],
    'invalid_input': [..]}. In a dry run 'imported' means 'would import'."""
    if not Path(store_path).is_dir():
        raise SystemExit(f"--store is not a local directory: {store_path}")
    store = LocalStore(Path(store_path))
    books = {b.strip() for b in book.split(",") if b.strip()} if book else None
    chaps = parse_chapters(chapters) if chapters else None
    records, bad = _load_records(inputs)
    if not dry_run:
        db.init()
        storage.get().ensure_bucket()
    # a dry run must not call db.init() (it writes), so it needs an already initialised database
    voices = {Path(r["checkpoint"]).name: r["id"] for r in db.q("SELECT id, checkpoint FROM voices")}
    meters = {r["name"]: r["id"] for r in db.q("SELECT id, name FROM meters")}

    counts, skipped = Counter(), {}
    differs = {"words": [], "spacing": []}

    def skip(reason, vid, detail=""):
        counts[reason] += 1
        skipped.setdefault(reason, []).append(f"{vid} {detail}".strip())

    for vid, e in sorted(load_state(store).items()):
        if (books and e.get("book") not in books) or (chaps and e.get("chapter") not in chaps):
            counts["filtered_out"] += 1
            continue
        if e.get("status") not in GOOD_STATUSES:
            counts["failed_in_store"] += 1
            continue
        rec = next((r for r in records.get(vid, []) if r.text_sha256() == e.get("text_sha256")), None)
        if rec is None:
            skip("stale_or_not_in_input", vid)
            continue
        try:
            if rec.text_variant not in EDITIONS:
                raise Skip("unknown_text_variant", str(rec.text_variant))
            voice_id = voices.get(e.get("voice"))
            if voice_id is None:
                raise Skip("unknown_voice", str(e.get("voice")))
            meter_id = meters.get(e.get("meter") or ANUSHTUBH)
            if meter_id is None:
                raise Skip("unknown_meter", str(e.get("meter")))
            lib_id = f"ramayana-{vid}"
            row = db.q1("SELECT text FROM verses WHERE id=?", (lib_id,))
            if row:
                diff = compare_text(row["text"], rec.padas)
                if diff:
                    counts[f"existing_verse_{diff}_differ"] += 1
                    differs[diff].append(lib_id)
            if _already_imported(lib_id, e):
                counts["already_imported"] += 1
                continue
            if not e.get("audio"):
                raise Skip("missing_blob", "no audio reference")
            mp3 = _blob(store, e, "audio")
            align = _blob(store, e, "align") if e.get("align") else None
            if not dry_run:
                _write(lib_id, rec, e, meter_id, voice_id, mp3, align, row is None)
        except Skip as s:
            skip(s.reason, vid, s.detail)
            continue
        except Exception as ex:  # noqa: BLE001 - one bad verse (e.g. failed upload) must not stop the rest
            skip("error", vid, f"{type(ex).__name__}: {ex}"[:300])
            continue
        counts["imported"] += 1
        counts["new_verses"] += row is None
        counts["without_alignment"] += align is None
    return {"dry_run": dry_run, "counts": dict(counts), "skipped": skipped, "text_differs": differs["words"],
            "spacing_differs": differs["spacing"], "invalid_input": bad}


def _show(title, items, limit=20):
    if items:
        print(f"{title} ({len(items)}):")
        for i in items[:limit]:
            print(f"  {i}")
        if len(items) > limit:
            print(f"  ... {len(items) - limit} more")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m backend.app.pipeline_import")
    ap.add_argument("--store", required=True)
    ap.add_argument("--input", required=True, nargs="+")
    ap.add_argument("--book")
    ap.add_argument("--chapters")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    r = run(a.store, a.input, a.book, a.chapters, a.dry_run)
    print(("DRY RUN, nothing written ('imported' = would import)\n" if a.dry_run else "") + "summary:")
    for k in ["imported"] + sorted(k for k in r["counts"] if k != "imported"):
        print(f"  {k}: {r['counts'].get(k, 0)}")
    for reason, items in r["skipped"].items():
        _show(f"skipped: {reason}", items)
    _show("existing verses whose words differ from the rendered text (not modified)", r["text_differs"], 200)
    _show("existing verses differing only in word spacing (not modified)", r["spacing_differs"])
    _show("invalid input records", r["invalid_input"])
    return 1 if r["skipped"].get("error") else 0


if __name__ == "__main__":
    sys.exit(main())
