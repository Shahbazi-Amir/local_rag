"""Real purge only in a disposable registry, preserving shared artifacts."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import time_ns

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from knowledge_versions import move_active, purge_unreferenced_artifacts, search_active, stage_version


def main():
    report = ROOT / "docs/reports/execution"
    old = json.loads((report / "2026-12-14_014_R1_DENSE_SNAPSHOT.json").read_bytes())["local_checkpoint"]
    new = json.loads((report / "2026-12-14_015_R1_INDEX_RESUME.json").read_bytes())
    runtime = ROOT / new["artifact_directory"]
    pins = dict(revision=new["model_revision"], sparse_sha=new["artifacts"]["sparse.json"])
    with TemporaryDirectory() as work:
        root = Path(work)
        db, store = root / "registry.sqlite3", root / "store"
        first = stage_version(db, store, ROOT / old["path"], runtime / "sparse.json",
                              dense_sha=old["sha256"], **pins)
        second = stage_version(db, store, runtime / "dense.zip", runtime / "sparse.json",
                               dense_sha=new["artifacts"]["dense.zip"], **pins)
        move_active(db, second["id"], None, lambda *_: "isolated retention fixture")
        orphan_bytes = b"disposable orphan fixture"
        orphan = store / (sha256(orphan_bytes).hexdigest() + ".json")
        orphan.write_bytes(orphan_bytes)
        shared = store / (pins["sparse_sha"] + ".json")
        draft_only = store / (first["dense_sha256"] + ".zip")
        candidates = [shared.name, orphan.name, draft_only.name]
        opts = dict(older_than_ns=time_ns())
        assert purge_unreferenced_artifacts(db, store, candidates, **opts) == [orphan.name]
        assert orphan.exists()
        assert purge_unreferenced_artifacts(db, store, candidates, dry_run=False, **opts) == [orphan.name]
        assert not orphan.exists() and shared.exists() and draft_only.exists()
        current, hits = search_active(db, "synthetic-dev", "کتابخانه")
        assert current == second["id"] and hits
        try:
            purge_unreferenced_artifacts(root / "other.sqlite3", store, candidates, **opts)
        except ValueError as exc:
            assert "different registry" in str(exc)
        else:
            raise AssertionError("different registry reused artifact store")
        print(json.dumps({"exit": 0, "orphan_purged_in_fixture": True, "dry_run_intact": True,
                          "shared_retained": True, "draft_reference_retained": True,
                          "active_search_healthy": True, "other_registry_rejected": True}, indent=2))


if __name__ == "__main__":
    main()
