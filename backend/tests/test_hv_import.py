"""Harivamsha chapter-level meanings import. All data below is a FIXTURE (placeholder text, not real verses)."""
import json
import pytest
from fastapi.testclient import TestClient
from backend.app import db, epics_import

ITEM = {"source": "FIXTURE source", "text": "FIXTURE chapter text", "licence_note": "FIXTURE licence",
        "review_status": "unreviewed"}


@pytest.fixture()
def src(tmp_path):
    root = tmp_path / "harivamsha"
    for ad in (1, 2):
        d = root / "parvan_1" / f"adhyaya_{ad:03d}"
        d.mkdir(parents=True)
        (d / "unit_0001.json").write_text(json.dumps(
            {"id": f"FIXTURE_{ad}.1", "seq_in_dir": 1, "kind": "verse", "text": {}}))
    return root


def chapter(src, adhyaya=1, **kw):
    p = src / "parvan_1" / "adhyaya_001" / "_adhyaya.json"
    p.write_text(json.dumps({"adhyaya": adhyaya, "meanings": {"english_translation": [ITEM]}, **kw}))
    return p


def rows():
    return ({r["sarga"]: r["data"] for r in db.q("SELECT sarga, data FROM epic_sargas WHERE epic='harivamsha'")},
            [r["id"] for r in db.q("SELECT id FROM epic_verses WHERE epic='harivamsha' ORDER BY id")])


def test_chapter_meanings_added_without_other_changes(pg, mem_storage, src):
    db.init()
    epics_import.run(src, "harivamsha")
    before, ids = rows()
    chapter(src)
    t = epics_import.run(src, "harivamsha")
    assert t == {"sargas": [0, 1, 0], "verses": [0, 0, 0]}
    after, ids2 = rows()
    assert ids2 == ids and set(after) == set(before)
    assert after[1] == {**before[1], "meanings": {"english_translation": [ITEM]}}
    assert after[2] == before[2] and "meanings" not in after[2]
    from backend.app.main import app
    got = TestClient(app).get("/api/epics/harivamsha/kandas/1/sargas/1").json()
    assert got["meta"]["meanings"]["english_translation"] == [ITEM]


def test_wrong_chapter_number_fails_with_path(src):
    p = chapter(src, adhyaya=2)
    with pytest.raises(SystemExit) as e:
        epics_import.run(src, "harivamsha", dry=True)
    assert str(p) in str(e.value)
