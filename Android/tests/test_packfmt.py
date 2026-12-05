"""All data here is FIXTURE bytes."""
import gzip
import hashlib
import json
import random
import shutil
import zlib

import pytest

import make_golden
import packfmt as P

TARGET = 2000


def blob(i, n=300):
    return random.Random(i).randbytes(n)


def sample(n=30, book_split=15):
    out = []
    for i in range(n):
        book = "common" if i < book_split else "k1"
        if i % 3 == 0:
            out.append((book, f"verses/f-{i}", P.json_bytes({"text": [f"FIXTURE line {i}"] * (i + 1)}), "gz"))
        else:
            out.append((book, f"jobs/{i}/audio.mp3", blob(i, 100 + 37 * (i % 11)), "raw"))
    return out


def write(items, out, **kw):
    kw.setdefault("target_size", TARGET)
    return P.write_packs(items, out, **kw)


def snapshot(d):
    return {f.name: f.read_bytes() for f in d.iterdir()}


def assert_library(d, items):
    r = P.PackReader(d)
    assert r.keys() == sorted(i[1] for i in items)
    for _, key, data, codec in items:
        assert r.get(key) == data
        stored = r.read_stored(key)
        _, _, length, c, crc, sha = r.entries[key]
        assert (len(stored), c, zlib.crc32(stored), hashlib.sha256(stored).hexdigest()) == (length, codec, crc, sha)
    assert P.verify(d) == {"ok": True, "errors": []}
    return r


def test_round_trip(tmp_path):
    items = sample()
    st = write(items, tmp_path, notices=["FIXTURE"], lead_ms=400)
    r = assert_library(tmp_path, items)
    assert st["generation"] == 1 and st["superseded_bytes"] == 0 and st["keys"] == len(items)
    assert st["new_bytes"] == st["total_pack_bytes"] == sum(p["bytes"] for p in r.manifest["packs"])
    assert {i["book"] for i in r.manifest["indexes"]} == {"common", "k1"}
    assert (tmp_path / r.manifest["packs"][0]["name"]).read_bytes()[:8] == b"SLPK\x01\0\0\0"
    assert not list(tmp_path.glob("*.tmp"))


def test_size_bound_and_blobs_inside_packs(tmp_path):
    items = sample(80)
    write(items, tmp_path)
    r = P.PackReader(tmp_path)
    largest = max(e[2] for e in r.entries.values())
    sizes = [p["bytes"] for p in r.manifest["packs"]]
    assert len(sizes) > 2 and all(s <= TARGET for s in sizes)
    assert all(s >= TARGET - largest for s in sizes[:-1])


def test_lazy_data_and_exact_fit(tmp_path):
    items = [("b", "a", lambda: b"x" * 92, "raw"), ("b", "c", b"y" * 92, "raw")]
    assert [p["bytes"] for p in write(items, tmp_path, target_size=100)["packs"]] == [100, 100]
    with pytest.raises(P.PackError) as e:
        write([("b", "a", b"x" * 93, "raw")], tmp_path / "other", target_size=100)
    assert e.value.code == "BLOB_TOO_LARGE"
    assert not (tmp_path / "other" / P.MANIFEST).exists()


def test_deterministic(tmp_path):
    write(sample(), tmp_path / "a")
    write(sample(), tmp_path / "b")
    assert snapshot(tmp_path / "a") == snapshot(tmp_path / "b")
    g = P.gzip_bytes(b"FIXTURE")
    assert g[:10] == b"\x1f\x8b\x08\0\0\0\0\0\x02\xff" and gzip.decompress(g) == b"FIXTURE"


def test_identical_rerun_writes_nothing(tmp_path):
    write(sample(), tmp_path)
    before = {f.name: (f.read_bytes(), f.stat().st_mtime_ns) for f in tmp_path.iterdir()}
    st = write(sample(), tmp_path)
    assert st["unchanged"] and st["generation"] == 1 and st["new_bytes"] == 0 and st["superseded_bytes"] == 0
    assert {f.name: (f.read_bytes(), f.stat().st_mtime_ns) for f in tmp_path.iterdir()} == before


def test_append_leaves_old_packs_untouched(tmp_path):
    items = sample()
    write(items, tmp_path)
    old = snapshot(tmp_path)
    old_r = P.PackReader(tmp_path)
    changed_len = old_r.entries["jobs/1/audio.mp3"][2]
    removed_len = old_r.entries["jobs/2/audio.mp3"][2]
    new = [i for i in items if i[1] != "jobs/2/audio.mp3"]
    new[1] = (new[1][0], "jobs/1/audio.mp3", blob(999, 500), "raw")
    new.append(("k2", "jobs/500/audio.mp3", blob(500), "raw"))
    st = write(new, tmp_path)
    r = assert_library(tmp_path, new)
    now = snapshot(tmp_path)
    assert all(now[n] == b for n, b in old.items() if n != P.MANIFEST)  # old indexes are kept too
    assert st["generation"] == 2 and not st["unchanged"]
    assert st["superseded_bytes"] == changed_len + removed_len
    assert st["new_bytes"] == 8 + 500 + 300  # one new pack: header + the two new blobs
    assert [p["new"] for p in st["packs"]].count(True) == 1
    assert all(i["name"].startswith("index-2-") for i in r.manifest["indexes"])
    assert "index-1-common.json.gz" in st["unlisted_files"]
    for key in set(old_r.keys()) & set(r.keys()) - {"jobs/1/audio.mp3"}:
        assert r.entries[key] == old_r.entries[key]
    assert write(new, tmp_path)["unchanged"]


def test_renamed_key_keeps_location_and_dead_pack_is_unlisted(tmp_path):
    write([("b", "old", blob(1, 1500), "raw"), ("b", "keep", blob(2, 1500), "raw")], tmp_path)
    before = P.PackReader(tmp_path).entries["keep"]
    st = write([("b", "renamed", blob(2, 1500), "raw")], tmp_path)
    r = P.PackReader(tmp_path)
    assert r.entries["renamed"] == before and len(r.manifest["packs"]) == 1
    assert st["new_bytes"] == 0 and st["superseded_bytes"] == 1500
    assert any(n.endswith(".slpk") for n in st["unlisted_files"])


def test_metadata_change_bumps_generation(tmp_path):
    write(sample(), tmp_path, library_id="fixture-a")
    st = write(sample(), tmp_path, notices=["FIXTURE new"])
    assert st["generation"] == 2 and st["new_bytes"] == 0
    assert P.PackReader(tmp_path).manifest["library_id"] == "fixture-a"
    with pytest.raises(P.PackError):
        write(sample(), tmp_path, library_id="fixture-b")


def test_separate_previous_dir_gives_complete_copy(tmp_path):
    write(sample(), tmp_path / "a")
    old = snapshot(tmp_path / "a")
    new = sample() + [("k1", "extra", blob(77), "raw")]
    write(new, tmp_path / "b", previous_dir=tmp_path / "a")
    assert snapshot(tmp_path / "a") == old
    assert_library(tmp_path / "b", new)
    with pytest.raises(P.PackError):  # would go back a generation
        write(sample(), tmp_path / "b", previous_dir=tmp_path / "a")


def test_rebase(tmp_path):
    write(sample(), tmp_path)
    new = sample()[5:] + [("k1", f"extra/{i}", blob(100 + i), "raw") for i in range(4)]
    write(new, tmp_path)
    old = snapshot(tmp_path)
    st = write(new, tmp_path, rebase=True)
    r = assert_library(tmp_path, new)
    assert st["generation"] == 3 and st["superseded_bytes"] == 0 and all(p["new"] for p in st["packs"])
    assert sum(p["bytes"] - 8 for p in st["packs"]) == sum(e[2] for e in r.entries.values())
    assert all(snapshot(tmp_path)[n] == b for n, b in old.items() if n != P.MANIFEST)
    assert not {p["name"] for p in st["packs"]} & set(old)


def damaged(tmp_path, how):
    write(sample(), tmp_path)
    r = P.PackReader(tmp_path)
    key = "jobs/1/audio.mp3"
    pack, off = r.entries[key][:2]
    path = tmp_path / pack
    data = bytearray(path.read_bytes())
    if how == "corrupt":
        data[off] ^= 1
        path.write_bytes(data)
    elif how == "truncate":
        path.write_bytes(data[:-1])
    else:
        path.unlink()
    return key, pack


@pytest.mark.parametrize("how,code", [("corrupt", "CRC_MISMATCH"), ("truncate", "SIZE_MISMATCH"),
                                      ("missing", "MISSING_FILE")])
def test_damaged_pack(tmp_path, how, code):
    key, pack = damaged(tmp_path, how)
    r = P.PackReader(tmp_path)  # a bad pack is not fatal on open
    with pytest.raises(P.PackError) as e:
        r.get(key)
    assert e.value.code == code
    other = next(k for k in r.keys() if r.entries[k][0] != pack)
    assert r.get(other)
    res = P.verify(tmp_path)
    assert not res["ok"] and any(code in x and pack in x for x in res["errors"])
    with pytest.raises(P.PackError):  # damaged packs are never carried forward
        write(sample(), tmp_path)
    write(sample(), tmp_path / "fixed", previous_dir=tmp_path, rebase=True)
    assert P.verify(tmp_path / "fixed")["ok"]


def test_header_damage_found_by_verify(tmp_path):
    write(sample(), tmp_path)
    path = next(tmp_path.glob("*.slpk"))
    path.write_bytes(b"X" + path.read_bytes()[1:])
    errors = P.verify(tmp_path)["errors"]
    assert any("sha256" in x for x in errors) and any("header" in x for x in errors)


@pytest.mark.parametrize("how", ["corrupt", "truncate", "missing"])
def test_damaged_index_is_fatal(tmp_path, how):
    write(sample(), tmp_path)
    path = tmp_path / "index-1-k1.json.gz"
    data = bytearray(path.read_bytes())
    if how == "corrupt":
        data[len(data) // 2] ^= 1
        path.write_bytes(data)
    elif how == "truncate":
        path.write_bytes(data[:-3])
    else:
        path.unlink()
    with pytest.raises(P.PackError):
        P.PackReader(tmp_path)
    assert not P.verify(tmp_path)["ok"]


@pytest.mark.parametrize("change,code", [
    (None, "NO_MANIFEST"), (b"{", "BAD_MANIFEST"), ({"format": "x"}, "BAD_MANIFEST"),
    ({"min_reader_version": 2, "packs": "future shape"}, "UNSUPPORTED_VERSION"),
    ({"generation": 0}, "BAD_MANIFEST"), ({"packs": [{"name": "../x", "bytes": 9, "sha256": "0" * 64}]}, "BAD_MANIFEST"),
])
def test_bad_manifest(tmp_path, change, code):
    write(sample(), tmp_path)
    path = tmp_path / P.MANIFEST
    if change is None:
        path.unlink()
    elif isinstance(change, bytes):
        path.write_bytes(change)
    else:
        path.write_text(json.dumps({**json.loads(path.read_text()), **change}))
    with pytest.raises(P.PackError) as e:
        P.PackReader(tmp_path)
    assert e.value.code == code


def test_failed_write_keeps_old_library(tmp_path):
    items = sample()
    write(items, tmp_path)
    manifest = (tmp_path / P.MANIFEST).read_bytes()

    def boom():
        raise RuntimeError("FIXTURE failure")

    extra = [("k1", f"n/{i}", blob(200 + i, 1500), "raw") for i in range(3)]
    with pytest.raises(RuntimeError):
        write(items + extra + [("k1", "boom", boom, "raw")], tmp_path)
    assert (tmp_path / P.MANIFEST).read_bytes() == manifest
    assert_library(tmp_path, items)
    write(items + extra, tmp_path)  # leftovers of the failed run do not block the next one
    assert_library(tmp_path, items + extra)


@pytest.mark.parametrize("items", [
    [("b", "k", b"1", "raw"), ("c", "k", b"2", "raw")], [("B/x", "k", b"1", "raw")],
    [("b", "/k", b"1", "raw")], [("b", "k", b"1", "zip")], [("b", "k", b"", "raw")], [("b", "k", "text", "raw")],
])
def test_bad_items(tmp_path, items):
    with pytest.raises(P.PackError):
        write(items, tmp_path)


def test_golden_is_current_and_valid(tmp_path):
    make_golden.build(tmp_path)

    def tree(d):
        return {f.relative_to(d).as_posix(): f.read_bytes() for f in d.rglob("*") if f.is_file()}

    assert tree(tmp_path) == tree(make_golden.GOLDEN), "run: uv run python Android/tests/make_golden.py"
    lib = make_golden.GOLDEN / "library"
    assert P.verify(lib)["ok"]
    r = P.PackReader(lib)
    assert len(r.manifest["packs"]) >= 2 and len(r.manifest["indexes"]) == 2
    assert r.entries["jobs/1/audio.mp3"] == r.entries["jobs/2/audio.mp3"]
    expected = json.loads((make_golden.GOLDEN / "expected.json").read_text(encoding="utf-8"))["keys"]
    assert sorted(expected) == r.keys()
    for key, e in expected.items():
        assert hashlib.sha256(r.get(key)).hexdigest() == e["sha256"]
