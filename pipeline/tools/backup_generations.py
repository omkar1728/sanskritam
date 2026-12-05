#!/usr/bin/env python3
"""Copy rendered audio out of a local (merged) pipeline store into a browsable folder tree.

    uv run python pipeline/tools/backup_generations.py --store pipeline/output/ramayana \
        --input pipeline/input/ramayana.jsonl pipeline/input/ramayana_long.jsonl --out backups/generations

<out>/<work>/<NN_book>/sarga_NNN/<verse_id>.mp3 | .align.json | .json (+ .wav for align_failed)
<out>/<work>/manifest.jsonl and SHA256SUMS (check: cd <out>/<work> && sha256sum -c SHA256SUMS)
Rerunnable and never deletes: a file that changed (re-render) is first moved to _previous/<old run_id>/.
Renders whose text no longer matches the input files go under _not_in_current_input/.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from pipeline.adapters import jsonl  # noqa: E402
from pipeline.catalog import load_state  # noqa: E402
from pipeline.segments import GOOD_STATUSES, blob_path  # noqa: E402
from pipeline.stores import LocalStore  # noqa: E402

ORDER = ["baala", "ayodhya", "aranya", "kishkindha", "sundara", "yuddha", "uttara"]
EXT = {"audio": ".mp3", "align": ".align.json", "wav": ".wav"}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def old_run_id(dest: Path) -> str:
    meta = dest.parent / (dest.name.split(".")[0] + ".json")
    try:
        return json.loads(meta.read_text(encoding="utf-8"))["render"]["run_id"] or "unknown"
    except (OSError, ValueError, KeyError):
        return "unknown"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", required=True)
    ap.add_argument("--input", nargs="+", required=True)
    ap.add_argument("--out", default="backups/generations")
    a = ap.parse_args()
    records = {}
    for r in jsonl.iter_records(a.input):
        records[r.verse_id] = r
    store = LocalStore(a.store)
    entries = [e for e in load_state(store).values() if e.get("status") in GOOD_STATUSES]
    counts = {"verses": 0, "written": 0, "unchanged": 0, "replaced": 0, "not_in_current_input": 0}
    manifests: dict[str, list] = {}
    # group by segment so each pack is read in order
    for e in sorted(entries, key=lambda x: (x.get("segment") or "", x["verse_id"])):
        vid, work, book = e["verse_id"], e.get("work") or "unknown", e.get("book") or "unknown"
        rec = records.get(vid)
        current = rec is not None and rec.text_sha256() == e.get("text_sha256")
        root = Path(a.out) / work
        bdir = f"{ORDER.index(book) + 1:02d}_{book}" if book in ORDER else book
        rel_dir = Path(bdir) / f"sarga_{int(e.get('chapter') or 0):03d}"
        if not current:
            rel_dir = Path("_not_in_current_input") / rel_dir
            counts["not_in_current_input"] += 1
        files = {}
        for kind, ext in EXT.items():
            ref = e.get(kind)
            if ref:
                data = store.read_range(blob_path(e, kind), ref["off"], ref["len"])
                if len(data) != ref["len"]:
                    raise SystemExit(f"short read: {vid} {kind}")
                files[ext] = data
        if ".mp3" not in files:
            raise SystemExit(f"no audio for {vid}")
        meta = {"verse_id": vid, "work": work, "book": book, "sarga": e.get("chapter"), "seq": e.get("seq"),
                "text": rec.padas if current else None,
                "render": {k: e.get(k) for k in ("status", "error", "run_id", "created_at", "voice", "meter", "steps",
                                                 "seed", "mp3_kbps", "duration_s", "text_variant", "text_ocr",
                                                 "text_sha256", "params_hash")},
                "files": {vid + x: sha(d) for x, d in files.items()}}
        files[".json"] = (json.dumps(meta, ensure_ascii=False, indent=1) + "\n").encode("utf-8")
        previous = root / "_previous" / old_run_id(root / rel_dir / (vid + ".mp3")) / rel_dir
        for ext, data in files.items():
            dest = root / rel_dir / (vid + ext)
            if dest.exists():
                if dest.read_bytes() == data:
                    counts["unchanged"] += 1
                    continue
                previous.mkdir(parents=True, exist_ok=True)
                dest.replace(previous / dest.name)
                counts["replaced"] += 1
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_name(dest.name + ".tmp")
            tmp.write_bytes(data)
            tmp.replace(dest)
            counts["written"] += 1
        counts["verses"] += 1
        manifests.setdefault(work, []).append(
            {"verse_id": vid, "path": str(rel_dir), "duration_s": e.get("duration_s"), "current": current,
             "files": {vid + x: sha(d) for x, d in files.items()}})
    for work, rows in manifests.items():
        root = Path(a.out) / work
        rows.sort(key=lambda r: (r["path"], r["verse_id"]))
        (root / "manifest.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        (root / "SHA256SUMS").write_text(
            "".join(f"{h}  {r['path']}/{n}\n" for r in rows for n, h in sorted(r["files"].items())), encoding="utf-8")
    print(json.dumps(counts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
