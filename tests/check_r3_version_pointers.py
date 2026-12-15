"""Exercise CAS release/rollback with isolated fixture reviews and saved indexes."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from wsgiref.util import setup_testing_defaults
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from registry_api import application
from knowledge_versions import stage_version, move_active, active_versions


def main():
    reports = ROOT / "docs/reports/execution"
    old = json.loads((reports / "2026-12-14_014_R1_DENSE_SNAPSHOT.json").read_bytes())["local_checkpoint"]
    new = json.loads((reports / "2026-12-14_015_R1_INDEX_RESUME.json").read_bytes())
    runtime = ROOT / new["artifact_directory"]
    pins = dict(revision=new["model_revision"], sparse_sha=new["artifacts"]["sparse.json"])
    with TemporaryDirectory() as work:
        root = Path(work)
        db, store = root / "drafts.sqlite3", root / "artifacts"
        first = stage_version(db, store, ROOT / old["path"], runtime / "sparse.json",
                              dense_sha=old["sha256"], **pins)
        second = stage_version(db, store, runtime / "dense.zip", runtime / "sparse.json",
                               dense_sha=new["artifacts"]["dense.zip"], **pins)
        # Both preserved snapshots share a logical corpus and membership, but distinct dense digests.
        assert first["id"] != second["id"] and first["corpus_id"] == second["corpus_id"]
        review = lambda row, rollback: "isolated fixture receipt"
        move_active(db, first["id"], None, review)
        for expected, gate in [(None, review), (first["id"], lambda row, rollback: None)]:
            try:
                move_active(db, second["id"], expected, gate)
            except ValueError:
                assert active_versions(db)[0]["active_id"] == first["id"]
            else:
                raise AssertionError("invalid release succeeded")
        move_active(db, second["id"], first["id"], review)
        move_active(db, first["id"], second["id"], review, rollback=True)
        assert active_versions(db)[0]["active_id"] == first["id"]
        assert sha256((store / f'{first["dense_sha256"]}.zip').read_bytes()).hexdigest() == first["dense_sha256"]
        app = application(db)
        for route, expected_text in (("/api/v1/active", first["id"]), ("/", "فعال")):
            env, statuses = {}, []
            setup_testing_defaults(env)
            env["PATH_INFO"] = route
            rendered = b"".join(app(env, lambda status, headers: statuses.append(status)))
            assert statuses == ["200 OK"] and expected_text in rendered.decode()
        print(json.dumps({"exit": 0, "confirmed": 2, "rolled_back": True, "active_api_and_ui": True,
                          "stale_pointer_rejected": True, "missing_evidence_rejected": True,
                          "final": active_versions(db)}, indent=2))


if __name__ == "__main__":
    main()
