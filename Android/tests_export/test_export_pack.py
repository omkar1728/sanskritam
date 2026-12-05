"""Exporter tests against an in-process fake API. All data here is FIXTURE data, not verse text."""
import copy
import hashlib
import json
import shutil
import subprocess
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import export_pack as X
import packfmt
from pipeline.schema import parse_record

SARGA = "epics/ramayana/kandas/1/sargas/1"


def padas(n):
    return [f"FIXTURE{n} alpha beta", f"FIXTURE{n} gamma"]


def sha(n):
    return parse_record({"verse_id": f"fx-{n}", "padas": padas(n)}).text_sha256()


def mp3(jid):
    return f"FIXTURE-AUDIO-{jid};".encode() * 20


class FakeApi:
    def __init__(self):
        self.routes, self.methods, self.paths = {}, [], []
        self.sarga_verses, self.audio = [], {}
        self.put("epics", [{"id": "ramayana", "name": "FIXTURE", "kanda_count": 7, "verse_count": 999},
                           {"id": "mahabharata", "name": "FIXTURE", "kanda_count": 18, "verse_count": 5}])
        self.put("meters", [{"id": "m"}])
        self.put("voices", [{"id": "v"}])

    def put(self, path, value):
        self.routes[path] = value if isinstance(value, bytes) else json.dumps(value).encode()

    def verse(self, n, reader=None, library=None):
        vid = f"fx-{n}"
        self.sarga_verses.append({"id": vid, "text": {"vulgate_net": {"lines": reader or padas(n)}}})
        self.put(f"verses/ramayana-{vid}", {"id": f"ramayana-{vid}", "text": library or padas(n), "meanings": {}})

    def job(self, n, jid, executor="pipeline", text_sha=None, finished="2026-01-01T00:00:00+00:00", words=None,
            aligned=True):
        self.audio.setdefault(f"ramayana-fx-{n}", []).insert(
            0, {"job_id": jid, "meter_id": "m", "voice_id": "v", "steps": 1, "duration": 1.5})
        log = json.dumps({"text_sha256": text_sha}) if executor == "pipeline" else "FIXTURE log"
        self.put(f"jobs/{jid}", {"id": jid, "verse_id": f"ramayana-fx-{n}", "executor": executor, "status": "done",
                                 "finished_at": finished, "log": log,
                                 "asset": {"duration": 1.5, "aligned": aligned}})
        if aligned:
            ws = " ".join(words or padas(n)).split()
            self.put(f"jobs/{jid}/alignment", {"lines": [{"words": [{"text": w} for w in ws]}]})
        self.put(f"jobs/{jid}/audio.mp3", mp3(jid))

    def finish(self):
        self.put("epics/ramayana/kandas", [{"number": 1, "sarga_count": 1, "verse_count": len(self.sarga_verses)},
                                           {"number": 2, "sarga_count": 1, "verse_count": 3}])
        self.put("epics/ramayana/kandas/1/sargas", [{"sarga": 1, "verse_count": len(self.sarga_verses)}])
        self.put(SARGA, {"sarga": 1, "verses": copy.deepcopy(self.sarga_verses)})
        self.put("verses", [{"id": k, "audio": v} for k, v in self.audio.items()])


@pytest.fixture
def api():
    fake = FakeApi()

    class H(BaseHTTPRequestHandler):
        def handle_one_request(self):
            self.raw_requestline = self.rfile.readline(65537)
            if not self.raw_requestline or not self.parse_request():
                self.close_connection = True
                return
            fake.methods.append(self.command)
            path = urllib.parse.unquote(self.path).removeprefix("/api/")
            fake.paths.append(path)
            body = fake.routes.get(path)
            if isinstance(body, int):
                code, body = body, b""
            else:
                code = 200 if body is not None else 404
            self.send_response(code)
            self.send_header("Content-Length", str(len(body or b"")))
            self.end_headers()
            self.wfile.write(body or b"")

        def log_message(self, *a):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    fake.base = f"http://127.0.0.1:{server.server_address[1]}"
    yield fake
    server.shutdown()
    server.server_close()


@pytest.fixture
def inputs(tmp_path):
    def make(*ns):
        p = tmp_path / "input.jsonl"
        p.write_text("".join(json.dumps({"verse_id": f"fx-{n}", "padas": padas(n)}) + "\n" for n in ns))
        return [str(p)]
    return make


def run(api, tmp_path, inp, **kw):
    api.finish()
    return X.export(api.base, tmp_path / "out", inputs=inp, **kw)


def chants(tmp_path):
    return packfmt.PackReader(tmp_path / "out").get_json(f"{SARGA}/chants")


def scenario(api):
    """1 pipeline newest match; 2 stale pipeline -> legacy match; 3 legacy differs; 4 held, legacy matches reader;
    5 held, legacy differs from reader; 6 no audio (held)."""
    for n in (1, 2, 3):
        api.verse(n)
    api.verse(4, reader=["FIXTURE4 alpha, beta |", "FIXTURE4gamma ॥"])
    api.verse(5, reader=["FIXTURE other"])
    api.verse(6)
    api.job(1, 10, text_sha=sha(1), finished="2026-01-03T00:00:00+00:00")
    api.job(1, 11, text_sha=sha(1), finished="2026-01-02T00:00:00+00:00")
    api.job(1, 12, text_sha="0" * 64, finished="2026-01-09T00:00:00+00:00")
    api.job(1, 13, executor="local")
    api.job(2, 20, executor="local", words=["FIXTURE2", "old"])
    api.job(2, 21, text_sha="0" * 64)
    api.job(3, 30, executor="local", words=["FIXTURE3", "different"])
    api.job(4, 40, executor="local")
    api.job(5, 50, executor="local")


def test_selection_held_text_one_audio_get_only(api, tmp_path, inputs):
    scenario(api)
    r = run(api, tmp_path, inputs(1, 2, 3))
    got = chants(tmp_path)
    assert {k: [(a["job_id"], a.get("legacy", False)) for a in v] for k, v in got.items()} == {
        "ramayana-fx-1": [(10, False)], "ramayana-fx-2": [(21, True)], "ramayana-fx-4": [(40, True)]}
    assert r["counts"] == {"sargas": 1, "verses": 6, "pipeline": 1, "legacy": 2, "override": 0, "text_only": 1,
                           "dropped_differs": 2, "missing_audio": 0}
    reader = packfmt.PackReader(tmp_path / "out")
    assert reader.get_json(SARGA)["verses"] == api.sarga_verses  # held verses 4-6 keep their text
    assert sorted(k for k in reader.keys() if k.endswith("audio.mp3")) == [
        "jobs/10/audio.mp3", "jobs/21/audio.mp3", "jobs/40/audio.mp3"]
    assert reader.get("jobs/10/audio.mp3") == mp3(10)
    assert reader.get_json("jobs/10")["log"] is None
    assert "verses/ramayana-fx-1" in reader and "jobs/10/alignment" in reader
    assert reader.get_json("epics") == [{"id": "ramayana", "name": "FIXTURE", "kanda_count": 1, "verse_count": 6}]
    assert [k["number"] for k in reader.get_json("epics/ramayana/kandas")] == [1]
    assert set(reader.books) == {"common", "ramayana-k1"}
    assert reader.manifest["notices"] == X.NOTICES
    assert packfmt.verify(tmp_path / "out")["ok"]
    assert set(api.methods) == {"GET"}
    assert not list(tmp_path.glob(".out-staging-*"))


def test_legacy_without_display_words_uses_library_text(api, tmp_path, inputs):
    api.verse(1)
    api.job(1, 10, executor="local", aligned=False)
    api.verse(2, library=["FIXTURE2 changed"])
    api.job(2, 20, executor="local", aligned=False)
    run(api, tmp_path, inputs(1, 2))
    assert list(chants(tmp_path)) == ["ramayana-fx-1"]
    assert "jobs/10/alignment" not in packfmt.PackReader(tmp_path / "out")


def test_override(api, tmp_path, inputs):
    scenario(api)
    f = tmp_path / "override.json"
    f.write_text(json.dumps({"ramayana-fx-3": 30, "fx-1": None, "fx-999": 1}))
    r = run(api, tmp_path, inputs(1, 2, 3), override=f)
    got = chants(tmp_path)
    assert got["ramayana-fx-3"][0]["job_id"] == 30 and "ramayana-fx-1" not in got
    assert r["counts"]["override"] == 1 and r["override_unused"] == ["ramayana-fx-999"]
    f.write_text(json.dumps({"fx-3": 10}))
    with pytest.raises(X.ExportError, match="override"):
        run(api, tmp_path, inputs(1, 2, 3), override=f)


def test_identical_rerun_then_incremental(api, tmp_path, inputs):
    scenario(api)
    first = run(api, tmp_path, inputs(1, 2, 3))["stats"]
    before = {p.name: p.read_bytes() for p in (tmp_path / "out").iterdir()}
    again = run(api, tmp_path, inputs(1, 2, 3))["stats"]
    assert again["unchanged"] and again["new_bytes"] == 0 and again["generation"] == first["generation"]
    assert {p.name: p.read_bytes() for p in (tmp_path / "out").iterdir()} == before
    api.job(1, 99, text_sha=sha(1), finished="2026-02-01T00:00:00+00:00")  # re-render of verse 1
    third = run(api, tmp_path, inputs(1, 2, 3))["stats"]
    assert third["generation"] == 2 and third["superseded_bytes"] >= len(mp3(10))
    assert [p["new"] for p in third["packs"]] == [False, True]
    assert third["new_bytes"] < first["total_pack_bytes"]
    for name, data in before.items():
        if name.endswith(".slpk"):
            assert (tmp_path / "out" / name).read_bytes() == data
    assert chants(tmp_path)["ramayana-fx-1"][0]["job_id"] == 99
    assert packfmt.verify(tmp_path / "out")["ok"]


@pytest.mark.parametrize("key", ["jobs/10/audio.mp3", "jobs/10/alignment"])
def test_missing_blob_fails_unless_allowed(api, tmp_path, inputs, key):
    scenario(api)
    api.finish()
    del api.routes[key]
    with pytest.raises(X.ExportError, match="missing blob"):
        X.export(api.base, tmp_path / "out", inputs=inputs(1, 2, 3))
    assert not (tmp_path / "out").exists()
    assert not list(tmp_path.glob(".out-staging-*"))
    r = X.export(api.base, tmp_path / "out", inputs=inputs(1, 2, 3), allow_missing=True)
    assert r["missing"] == [key]
    audio_lost = key.endswith("mp3")
    assert ("ramayana-fx-1" in chants(tmp_path)) is not audio_lost
    assert r["counts"]["missing_audio"] == int(audio_lost)


def test_server_error_is_not_treated_as_missing(api, tmp_path, inputs):
    scenario(api)
    api.finish()
    api.routes["jobs/10/audio.mp3"] = 503
    with pytest.raises(X.ExportError, match="503"):
        X.export(api.base, tmp_path / "out", inputs=inputs(1, 2, 3), allow_missing=True)


def test_dry_run_writes_nothing_and_skips_audio(api, tmp_path, inputs, capsys):
    scenario(api)
    r = run(api, tmp_path, inputs(1, 2, 3), dry_run=True)
    assert r["stats"] is None and r["counts"]["pipeline"] == 1
    assert not (tmp_path / "out").exists() and not any(p.endswith("audio.mp3") for p in api.paths)
    X.print_report(r)
    assert "DRY RUN" in capsys.readouterr().out


def test_previous_rebase_and_cli(api, tmp_path, inputs, capsys):
    scenario(api)
    api.finish()
    inp = inputs(1, 2, 3)
    base = ["--base", api.base, "--input", *inp, "--target-mib", "0.01"]
    assert X.main(base + ["--out", str(tmp_path / "a")]) == 0
    assert X.main(base + ["--out", str(tmp_path / "b"), "--previous", str(tmp_path / "a")]) == 0
    assert X.main(base + ["--out", str(tmp_path / "b"), "--rebase"]) == 0
    assert packfmt.verify(tmp_path / "b")["ok"]
    assert X.main(base + ["--out", str(tmp_path / "c"), "--kandas", "5"]) == 1
    out = capsys.readouterr()
    assert "chants: pipeline 1, legacy 2" in out.out and "OCR" in out.out and "export failed" in out.err


def test_parse_kandas():
    assert X.parse_kandas("1") == [1] and X.parse_kandas("3,1-2") == [1, 2, 3]
    with pytest.raises(X.ExportError):
        X.parse_kandas("x")


needs_ffmpeg = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="no ffmpeg")


@needs_ffmpeg
def test_bitrate_keeps_duration_and_is_reproducible(api, tmp_path, inputs):
    src = tmp_path / "tone.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=300:duration=2:sample_rate=24000",
                    "-b:a", "192k", str(src)], check=True)
    api.verse(1)
    api.job(1, 10, text_sha=sha(1))
    api.put("jobs/10/audio.mp3", src.read_bytes())
    first = run(api, tmp_path, inputs(1), bitrate=64)["stats"]
    got = tmp_path / "got.mp3"
    got.write_bytes(packfmt.PackReader(tmp_path / "out").get("jobs/10/audio.mp3"))
    assert got.stat().st_size < src.stat().st_size * 0.6
    assert abs(X.decoded_duration(got) - X.decoded_duration(src)) <= 0.020
    assert first["unchanged"] is False and run(api, tmp_path, inputs(1), bitrate=64)["stats"]["unchanged"]


def test_bitrate_duration_change_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(X.subprocess, "run", lambda *a, **k: None)
    durations = iter([2.0, 2.05])
    monkeypatch.setattr(X, "decoded_duration", lambda p: next(durations))
    with pytest.raises(X.ExportError, match="duration changed"):
        X.transcode(tmp_path / "a.mp3", tmp_path / "b.mp3", 64)
