"""Inject failure between pinned artifacts and version registration, then retry."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from knowledge_registry import list_drafts
from knowledge_versions import active_versions, move_active, stage_version, unreferenced_artifacts


def main():
    reports = ROOT / "docs/reports/execution"
    old = json.loads((reports / "2026-12-14_014_R1_DENSE_SNAPSHOT.json").read_bytes())["local_checkpoint"]
    new = json.loads((reports / "2026-12-14_015_R1_INDEX_RESUME.json").read_bytes())
    runtime = ROOT / new["artifact_directory"]
    pins = dict(revision=new["model_revision"], sparse_sha=new["artifacts"]["sparse.json"])
    with TemporaryDirectory() as work:
        root = Path(work)
        db, store = root / "registry.sqlite3", root / "artifacts"
        first = stage_version(db, store, ROOT / old["path"], runtime / "sparse.json",
                              dense_sha=old["sha256"], **pins)
        move_active(db, first["id"], None, lambda *_: "isolated recovery fixture")
        with closing(sqlite3.connect(db)) as conn, conn:
            conn.execute("""CREATE TRIGGER stop_stage BEFORE INSERT ON knowledge_versions_v1
                            BEGIN SELECT RAISE(ABORT, 'fixture stage failure'); END""")
        try:
            stage_version(db, store, runtime / "dense.zip", runtime / "sparse.json",
                          dense_sha=new["artifacts"]["dense.zip"], **pins)
        except sqlite3.IntegrityError:
            pass
        else:
            raise AssertionError("stage did not fail")
        assert list_drafts(db) == [first]
        assert active_versions(db)[0]["active_id"] == first["id"]
        candidates = unreferenced_artifacts(db, store)
        expected = new["artifacts"]["dense.zip"]
        assert candidates == [f"{expected}.zip"]
        orphan = store / candidates[0]
        prior_time = orphan.stat().st_mtime_ns
        assert sha256(orphan.read_bytes()).hexdigest() == expected
        with closing(sqlite3.connect(db)) as conn, conn:
            conn.execute("DROP TRIGGER stop_stage")
        recovered = stage_version(db, store, runtime / "dense.zip", runtime / "sparse.json",
                                  dense_sha=expected, **pins)
        assert recovered["id"] != first["id"] and orphan.stat().st_mtime_ns == prior_time
        assert unreferenced_artifacts(db, store) == []
        assert active_versions(db)[0]["active_id"] == first["id"]
        print(json.dumps({"exit": 0, "orphan_sha256": expected,
                          "no_partial_draft": True, "active_preserved": True,
                          "same_pinned_file_reused": True, "orphans_after_retry": 0}, indent=2))


if __name__ == "__main__":
    main()
