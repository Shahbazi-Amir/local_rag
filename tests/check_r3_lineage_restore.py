"""Verify retirement of declared revisions across a fresh active-only restore."""
from pathlib import Path
import json
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from knowledge_dense import build_dense_index
from knowledge_restore import export_active, restore_active, retirement_head, identity_head
from knowledge_snapshot import save_dense_snapshot
from knowledge_sparse import build_sparse_index, save_sparse_index
from knowledge_versions import move_active, search_active, stage_version


def main():
    import numpy as np

    class Encoder:
        def encode(self, texts, **kwargs):
            return np.ones((len(texts), 384), dtype=np.float32)

    with TemporaryDirectory() as work:
        root = Path(work)
        db = root / "registry.sqlite3"

        def build(tag, name, text, lineage):
            path = root / name
            path.write_text(text, encoding="utf-8")
            index = build_dense_index(Encoder(), "contract", "lineage-dev", [path])
            d, s = root / f"{tag}.zip", root / f"{tag}.json"
            pins = dict(revision="contract", dense_sha=save_dense_snapshot(index, d),
                        sparse_sha=save_sparse_index(build_sparse_index(index), s),
                        source_lineage={name: lineage})
            staged = stage_version(db, root / "artifacts", d, s, **pins)
            return staged["id"], (d, s, pins), index.chunks[0].sha256

        old, _, _ = build("first", "old.txt", "بایگانی کبود پیشین", "archive")
        revised, candidate, digest = build("second", "rename.txt", "بایگانی کبود ویرایش دوم", "archive")
        clean, _, _ = build("third", "current.txt", "کتابخانه امروز باز است", "library")
        review = lambda *_: "isolated lineage fixture"
        move_active(db, old, None, review)
        move_active(db, revised, old, review)
        stale = root / "stale"
        stale_pin = export_active(db, "lineage-dev", stale)
        move_active(db, clean, revised, review, retire_source_hashes=[digest])
        latest = retirement_head(db, "lineage-dev")
        try:
            restore_active(stale, stale_pin, root / "stale-dest", review, latest_retirement_sha=latest, latest_identity_sha=identity_head(db,"lineage-dev"))
        except ValueError as exc:
            assert "trusted current state" in str(exc) and not (root / "stale-dest").exists()
        else:
            raise AssertionError("an old valid backup resurrected retired content")
        try:
            move_active(db, old, clean, review, rollback=True)
        except ValueError as exc:
            assert "retired source" in str(exc)
        else:
            raise AssertionError("revision rollback allowed")
        export = root / "export"
        pin = export_active(db, "lineage-dev", export)
        fresh = root / "fresh"
        restored = restore_active(export, pin, fresh, review, latest_retirement_sha=latest, latest_identity_sha=identity_head(db,"lineage-dev"))
        current, hits = search_active(restored, "lineage-dev", "کتابخانه")
        assert current == clean and hits[0][0].source == "current.txt"
        assert not search_active(restored, "lineage-dev", "کبود")[1]
        d, s, pins = candidate
        restaged = stage_version(restored, fresh / "artifacts", d, s, **pins)
        try:
            move_active(restored, restaged["id"], clean, review)
        except ValueError as exc:
            assert "retired source" in str(exc)
        else:
            raise AssertionError("restore lost retirement ledger")
        try:
            restore_active(export, "0" * 64, root / "bad", review, latest_retirement_sha=latest, latest_identity_sha=identity_head(db,"lineage-dev"))
        except ValueError:
            assert not (root / "bad").exists()
        else:
            raise AssertionError("wrong export pin was accepted")
        print(json.dumps({"exit": 0, "manifest_sha256": pin, "active_id": current,
                          "rollback_of_changed_revision_rejected": True,
                          "restore_fresh_success": True, "retirement_enforced_after_restore": True,
                          "bad_manifest_rejected": True, "old_valid_backup_rejected": True,
                          "trusted_retirement_sha256": latest}, indent=2))


if __name__ == "__main__":
    main()
