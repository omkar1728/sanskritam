"""Export the Ramayana reader data from the app's API into an offline pack folder (format: PACK_FORMAT.md).

Usage: uv run python Android/export_pack.py --out DIR [--base URL] [--kandas 1,2 | 1-7] [--input FILE.jsonl ...]
       [--override FILE.json] [--target-mib 100] [--previous DIR] [--rebase] [--bitrate KBPS] [--allow-missing]
       [--dry-run]

GET requests only. One audio per verse, in this order:
  1. the job named in the override file (a JSON object: "ramayana-<verse id>" or "<verse id>" -> job id,
     or null for text only);
  2. the newest done 'pipeline' job (by finished_at) whose logged text_sha256 matches a current input record;
  3. the done job with the highest id, marked legacy. It is dropped (text only) unless its words match the
     current input record or, for a verse that is not in the input, the reader's default text.
Audio is staged on disk next to --out, never all held in memory. --dry-run writes nothing and does not
download audio (so it cannot see missing audio).
"""
import argparse
import json
import subprocess
import sys
import tempfile
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for _p in (str(ROOT), str(HERE)):
    if _p not in sys.path:
        sys.path.append(_p)

import packfmt  # noqa: E402
from pipeline.adapters import jsonl  # noqa: E402  (parse_record + JobRecord.text_sha256, as the pipeline uses)

EPIC = "ramayana"
DEFAULT_INPUTS = [str(ROOT / "pipeline/input/ramayana.jsonl"), str(ROOT / "pipeline/input/ramayana_long.jsonl")]
NOTICES = [
    "Personal use only. Do not share or distribute this data folder: it contains restricted texts. The Sharma "
    "and Gita Press OCR texts have unconfirmed copyright.",
    "Some verse text, and audio made from it, comes from unverified OCR of the Sharma and Gita Press scans and "
    "may contain errors.",
    "Hindi meanings taken from OCR sources are unreviewed. Machine-generated meanings are unreviewed drafts.",
    "Audio marked legacy is older and may be out of date. Sound quality and highlight timing are unverified.",
]
DURATION_TOLERANCE_S = 0.020
# reader's variant order (frontend/src/pages/epics/helpers.ts, VARIANTS and FIELD)
READER_FIELDS = ("critical_smith", "vulgate_net", "vulgate_in", "vulgate_sharma", "vulgate_gitapress",
                 "vulgate_gitapress2", "southern_sarit")
SOURCES = ("pipeline", "legacy", "override", "text_only", "dropped_differs", "missing_audio")


class ExportError(Exception):
    pass


class Api:
    def __init__(self, base, timeout=60):
        self.base, self.timeout = base.rstrip("/"), timeout

    def get(self, path):
        """Body bytes of GET /api/<path>, None on 404. Any other failure stops the export."""
        url = self.base + "/api/" + "/".join(urllib.parse.quote(s, safe="") for s in path.split("/"))
        try:
            with urllib.request.urlopen(urllib.request.Request(url, method="GET"), timeout=self.timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            raise ExportError(f"GET {path}: HTTP {e.code}")
        except Exception as e:  # noqa: BLE001 - connection, timeout, truncated body
            raise ExportError(f"GET {path}: {type(e).__name__}: {e}")

    def json(self, path):
        """Parsed JSON of a record that must exist."""
        body = self.get(path)
        if body is None:
            raise ExportError(f"GET {path}: not found")
        return json.loads(body)


def parse_kandas(text):
    out = set()
    for part in str(text).split(","):
        a, _, b = part.strip().partition("-")
        try:
            lo, hi = int(a), int(b or a)
        except ValueError:
            raise ExportError(f"bad --kandas {text!r}")
        out.update(range(lo, hi + 1))
    if not out:
        raise ExportError(f"bad --kandas {text!r}")
    return sorted(out)


def load_records(paths):
    """{epic verse id: [JobRecord]}. A missing file or an invalid line stops the export."""
    bad, records = [], {}
    try:
        for r in jsonl.iter_records(paths, lambda src, where, msg: bad.append(f"{src} {where}: {msg}")):
            records.setdefault(r.verse_id, []).append(r)
    except OSError as e:
        raise ExportError(f"cannot read --input: {e}")
    if bad:
        raise ExportError(f"{len(bad)} invalid input records, first: {bad[0]}")
    return records


def load_override(path):
    if not path:
        return {}
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(d, dict) or not all(v is None or type(v) is int for v in d.values()):
        raise ExportError("override file must be a JSON object: verse id -> job id (integer) or null")
    out = {}
    for k, v in d.items():
        lib = k if k.startswith(EPIC + "-") else f"{EPIC}-{k}"
        if lib in out:
            raise ExportError(f"override lists {lib} twice")
        out[lib] = v
    return out


def letters(lines):
    """Text without dandas, punctuation, spacing and invisible format characters (comparison only)."""
    return "".join(c for c in unicodedata.normalize("NFC", "".join(lines))
                   if not (c.isspace() or c == "|" or unicodedata.category(c)[0] == "P"
                           or unicodedata.category(c) == "Cf"))


def reader_lines(verse):
    """The text the epic reader shows by default for a sarga verse, or []."""
    text = verse.get("text") or {}
    # like pickVariant: untrusted OCR only when there is no other text
    untrusted = [f for f in READER_FIELDS
                 if isinstance(text.get(f), dict) and text[f].get("trust") not in (None, "", "ok")]
    for field in [f for f in READER_FIELDS if f not in untrusted] + untrusted:
        sub = text.get(field)
        if not isinstance(sub, dict):
            continue
        if field == "critical_smith" and sub.get("punctuated_derived"):
            return sub["punctuated_derived"].split("\n")
        if sub.get("lines"):
            return list(sub["lines"])
    return []


def alignment_words(alignment):
    """Display words of an alignment, or None when any word has no display text."""
    try:
        words = [w["text"] for line in alignment["lines"] for w in line["words"]]
    except (KeyError, TypeError):
        return None
    return words if words and all(isinstance(w, str) and w for w in words) else None


def _finished(job):
    try:
        t = datetime.fromisoformat(job.get("finished_at") or "").timestamp()
    except ValueError:
        t = float("-inf")
    return t, job["id"]


def _logged_sha(job):
    try:
        return json.loads(job["log"])["text_sha256"]
    except (ValueError, KeyError, TypeError):
        return None


def decoded_duration(path):
    """Seconds of audio actually decoded from a file."""
    rate = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=sample_rate",
                           "-of", "csv=p=0", str(path)], capture_output=True, check=True, text=True).stdout.strip()
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-map", "0:a:0", "-ac", "1",
                          "-f", "s16le", "-"], capture_output=True, check=True).stdout
    return len(pcm) / 2 / int(rate)


def transcode(src, dst, kbps):
    """Mono MP3 at kbps. Fails if the decoded duration moves by more than 20 ms. No re-padding or loudnorm."""
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(src), "-map", "0:a:0", "-ac", "1",
                        "-c:a", "libmp3lame", "-b:a", f"{kbps}k", "-map_metadata", "-1", "-fflags", "+bitexact",
                        "-flags:a", "+bitexact", "-f", "mp3", str(dst)], capture_output=True, check=True)
        before, after = decoded_duration(src), decoded_duration(dst)
    except (subprocess.CalledProcessError, OSError, ValueError) as e:
        detail = getattr(e, "stderr", None) or e
        raise ExportError(f"ffmpeg failed on {src.name}: {str(detail)[-500:]}")
    if abs(after - before) > DURATION_TOLERANCE_S:
        raise ExportError(f"{src.name}: duration changed from {before:.3f} s to {after:.3f} s at {kbps} kbps")


class Export:
    def __init__(self, api, records, override, allow_missing=False, bitrate=None, stage=None):
        """stage: directory for downloaded audio; None means dry run (no audio download)."""
        self.api, self.records, self.override = api, records, override
        self.allow_missing, self.bitrate, self.stage = allow_missing, bitrate, stage
        self.items = []
        self.counts = Counter()
        self.missing, self.dropped = [], []
        self.override_used = set()

    def add(self, book, key, obj):
        self.items.append((book, key, packfmt.json_bytes(obj), "gz"))

    def lost(self, key):
        if not self.allow_missing:
            raise ExportError(f"missing blob: {key} (use --allow-missing to export without it)")
        self.missing.append(key)

    def select(self, lib_id, verse, audio):
        """(source, AudioRef or None, job or None). source is one of SOURCES."""
        refs = {a["job_id"]: a for a in audio}
        if lib_id in self.override:
            self.override_used.add(lib_id)
            jid = self.override[lib_id]
            if jid is None:
                return "text_only", None, None
            if jid not in refs:
                raise ExportError(f"override: job {jid} is not a done job with audio of {lib_id}")
            return "override", refs[jid], self.api.json(f"jobs/{jid}")
        if not refs:
            return "text_only", None, None
        records = self.records.get(verse["id"], [])
        hashes = {r.text_sha256() for r in records}
        jobs = {j: self.api.json(f"jobs/{j}") for j in sorted(refs)}
        current = [j for j in jobs.values() if j.get("executor") == "pipeline" and _logged_sha(j) in hashes]
        if current:
            best = max(current, key=_finished)
            return "pipeline", refs[best["id"]], best
        top = max(jobs)
        return "legacy", refs[top], jobs[top]

    def legacy_matches(self, verse, library_verse, alignment):
        words = alignment_words(alignment) if alignment is not None else None
        have = letters(words if words is not None else library_verse["text"])
        records = self.records.get(verse["id"])
        wanted = [r.padas for r in records] if records else [reader_lines(verse)]
        return bool(have) and any(have == letters(w) for w in wanted)

    def fetch_audio(self, jid):
        """Staged MP3 path, or None if the API has no audio."""
        data = self.api.get(f"jobs/{jid}/audio.mp3")
        if not data:
            return None
        path = self.stage / f"{jid}.mp3"
        path.write_bytes(data)
        if self.bitrate:
            out = self.stage / f"{jid}.{self.bitrate}k.mp3"
            transcode(path, out, self.bitrate)
            path.unlink()
            return out
        return path

    def verse_chant(self, book, verse, audio):
        """Add the blobs of a verse's selected audio and return its chant-map value, or None."""
        lib_id = f"{EPIC}-{verse['id']}"
        source, ref, job = self.select(lib_id, verse, audio)
        if ref is None:
            self.counts[source] += 1
            return None
        jid = ref["job_id"]
        library_verse = self.api.json(f"verses/{lib_id}")
        alignment, lost_alignment = None, None
        if (job.get("asset") or {}).get("aligned"):
            body = self.api.get(f"jobs/{jid}/alignment")
            if body:
                alignment = json.loads(body)
            else:
                lost_alignment = f"jobs/{jid}/alignment"
        if source == "legacy" and not self.legacy_matches(verse, library_verse, alignment):
            self.counts["dropped_differs"] += 1
            self.dropped.append(f"{lib_id} job {jid}")
            return None
        if lost_alignment:
            self.lost(lost_alignment)
        path = None
        if self.stage is not None:
            path = self.fetch_audio(jid)
            if path is None:
                self.lost(f"jobs/{jid}/audio.mp3")
                self.counts["missing_audio"] += 1
                return None
        self.add(book, f"verses/{lib_id}", library_verse)
        self.add(book, f"jobs/{jid}", {**job, "log": None})
        if alignment is not None:
            self.add(book, f"jobs/{jid}/alignment", alignment)
        if path is not None:
            self.items.append((book, f"jobs/{jid}/audio.mp3", path.read_bytes, "raw"))
        self.counts[source] += 1
        out = {k: ref.get(k) for k in ("job_id", "meter_id", "voice_id", "steps", "duration")}
        if source == "legacy":
            out["legacy"] = True
        return [out]

    def collect(self, kandas):
        api = self.api
        epics = [e for e in api.json("epics") if e["id"] == EPIC]
        rows = [k for k in api.json(f"epics/{EPIC}/kandas") if k["number"] in kandas]
        absent = sorted(set(kandas) - {k["number"] for k in rows})
        if not epics or absent:
            raise ExportError(f"the API has no {EPIC} kanda(s) {absent or kandas}")
        self.add("common", "epics", [{**epics[0], "kanda_count": len(rows),
                                      "verse_count": sum(k["verse_count"] for k in rows)}])
        self.add("common", f"epics/{EPIC}/kandas", rows)
        for name in ("meters", "voices"):
            self.add("common", name, api.json(name))
        audio = {v["id"]: v["audio"] for v in api.json("verses") if v.get("audio")}
        for kanda in sorted(kandas):
            book = f"{EPIC}-k{kanda}"
            base = f"epics/{EPIC}/kandas/{kanda}/sargas"
            sargas = api.json(base)
            self.add(book, base, sargas)
            for row in sargas:
                key = f"{base}/{row['sarga']}"
                detail = api.json(key)
                self.add(book, key, detail)
                chants = {}
                at = len(self.items)
                for verse in detail["verses"]:
                    chant = self.verse_chant(book, verse, audio.get(f"{EPIC}-{verse['id']}", []))
                    if chant:
                        chants[f"{EPIC}-{verse['id']}"] = chant
                    self.counts["verses"] += 1
                # the chant map goes before the sarga's audio in fill order
                self.items.insert(at, (book, f"{key}/chants", packfmt.json_bytes(chants), "gz"))
                self.counts["sargas"] += 1
        return self


def export(base, out, kandas=(1,), inputs=None, override=None, target_mib=100, previous=None, rebase=False,
           bitrate=None, allow_missing=False, dry_run=False):
    """Run one export and return the report. Nothing is written into out unless every blob was obtained."""
    if bitrate is not None and bitrate <= 0:
        raise ExportError("--bitrate must be a positive integer (kbps)")
    records = load_records(inputs or DEFAULT_INPUTS)
    over = load_override(override)
    out = Path(out)

    def report(ex, stats):
        return {"counts": {k: ex.counts[k] for k in ("sargas", "verses") + SOURCES}, "missing": ex.missing,
                "dropped": ex.dropped, "override_unused": sorted(set(over) - ex.override_used),
                "notices": NOTICES, "stats": stats}

    if dry_run:
        ex = Export(Api(base), records, over, allow_missing).collect(list(kandas))
        return report(ex, None)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f".{out.name}-staging-", dir=out.parent) as stage:
        ex = Export(Api(base), records, over, allow_missing, bitrate, Path(stage)).collect(list(kandas))
        stats = packfmt.write_packs(ex.items, out, previous, target_size=int(target_mib * 1024 * 1024),
                                    rebase=rebase, notices=NOTICES)
    return report(ex, stats)


def print_report(r):
    c = r["counts"]
    print(f"sargas: {c['sargas']}  verses: {c['verses']}")
    print(f"chants: pipeline {c['pipeline']}, legacy {c['legacy']}, override {c['override']}; "
          f"without audio: text-only {c['text_only']}, dropped-as-differs {c['dropped_differs']}, "
          f"missing audio {c['missing_audio']}")
    for title, items in (("dropped (legacy text differs)", r["dropped"]), ("MISSING blobs (allowed)", r["missing"]),
                         ("override entries not used", r["override_unused"])):
        if items:
            print(f"{title} ({len(items)}): " + ", ".join(items[:20]) + (" ..." if len(items) > 20 else ""))
    s = r["stats"]
    if s is None:
        print("DRY RUN: nothing written, audio not downloaded or checked")
    else:
        print(f"generation {s['generation']}{' (unchanged)' if s['unchanged'] else ''}, {s['keys']} keys")
        for p in s["packs"]:
            print(f"  {p['name']}  {p['bytes']} bytes ({p['bytes'] / 2**20:.2f} MiB){'  new' if p['new'] else ''}")
        for i in s["indexes"]:
            print(f"  {i['name']}  {i['bytes']} bytes")
        print(f"total pack bytes {s['total_pack_bytes']}, new {s['new_bytes']}, "
              f"superseded {s['superseded_bytes']}")
        if s["unlisted_files"]:
            print(f"unlisted old files in the folder: {len(s['unlisted_files'])}")
    print("notices:")
    for n in r["notices"]:
        print(f"  - {n}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Export offline packs from the app API (GET only)")
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--out", required=True)
    ap.add_argument("--kandas", default="1", help="e.g. 1 or 1,2 or 1-7")
    ap.add_argument("--input", nargs="+", default=None, help="pipeline input JSONL files")
    ap.add_argument("--override")
    ap.add_argument("--target-mib", type=float, default=100)
    ap.add_argument("--previous")
    ap.add_argument("--rebase", action="store_true")
    ap.add_argument("--bitrate", type=int)
    ap.add_argument("--allow-missing", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    try:
        r = export(a.base, a.out, parse_kandas(a.kandas), a.input, a.override, a.target_mib, a.previous, a.rebase,
                   a.bitrate, a.allow_missing, a.dry_run)
    except (ExportError, packfmt.PackError, OSError, ValueError) as e:
        print(f"export failed: {e}", file=sys.stderr)
        return 1
    print_report(r)
    return 0


if __name__ == "__main__":
    sys.exit(main())
