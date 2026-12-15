"""Different-content releases, interruption, retirement and active lookup."""
import argparse
import json
from pathlib import Path
import sqlite3
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from knowledge_dense import build_dense_index
from knowledge_snapshot import save_dense_snapshot
from knowledge_sparse import build_sparse_index, save_sparse_index
from knowledge_versions import active_versions, move_active, search_active, stage_version


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    import numpy as np

    class Encoder:
        def encode(self, texts, **kwargs):
            return np.ones((len(texts), 384), dtype=np.float32)

    root = args.output.resolve()
    root.mkdir()
    db = root / "registry.sqlite3"
    store = root / "artifacts"
    retired, revised, added = [root / name for name in ("retired.txt", "revised.txt", "added.txt")]
    retired.write_text("بایگانی کبود بسته شد.", encoding="utf-8")
    revised.write_text("ساعت کتابخانه هشت است.", encoding="utf-8")

    def build(tag, paths, previous=None):
        dense = build_dense_index(Encoder(), "contract", "lifecycle-dev", paths, previous)
        d, s = root / f"{tag}.zip", root / f"{tag}.json"
        staged = stage_version(db, store, d, s, revision="contract",
                               dense_sha=save_dense_snapshot(dense, d),
                               sparse_sha=save_sparse_index(build_sparse_index(dense), s))
        return staged["id"], dense

    first, a = build("first", [retired, revised])
    added.write_text("مرکز مرمت باز است.", encoding="utf-8")
    second, b = build("addition", [retired, revised, added], a)
    revised.write_text("ساعت کتابخانه نه است.", encoding="utf-8")
    third, c = build("replacement", [revised, added], b)
    assert len({index.manifest["version_sha256"] for index in (a, b, c)}) == 3
    review = lambda *_: "isolated lifecycle fixture"
    move_active(db, first, None, review)
    move_active(db, second, first, review)
    assert search_active(db, "lifecycle-dev", "مرمت")[1][0][0].source == added.name
    move_active(db, first, second, review, rollback=True)
    assert not search_active(db, "lifecycle-dev", "مرمت")[1]
    # Abort after the pointer write, while the history row is inserted.
    with sqlite3.connect(db) as connection:
        connection.execute("""CREATE TRIGGER fixture_abort BEFORE INSERT ON knowledge_events_v1
                              BEGIN SELECT RAISE(ABORT, 'fixture interruption'); END""")
    try:
        move_active(db, third, first, review)
    except sqlite3.IntegrityError:
        assert active_versions(db)[0]["active_id"] == first
    else:
        raise AssertionError("transaction was not interrupted")
    with sqlite3.connect(db) as connection:
        connection.execute("DROP TRIGGER fixture_abort")
    digest = next(chunk.sha256 for chunk in a.chunks if chunk.source == retired.name)
    move_active(db, third, first, review, retire_source_hashes=[digest])
    assert not search_active(db, "lifecycle-dev", "کبود")[1]
    try:
        move_active(db, first, third, review, rollback=True)
    except ValueError as exc:
        assert "retired source" in str(exc)
    else:
        raise AssertionError("rollback restored a retired source")
    child = subprocess.check_output([sys.executable, "-B", "-c",
        "from pathlib import Path; import sys; from knowledge_versions import search_active;"
        "v,h=search_active(Path(sys.argv[1]),'lifecycle-dev','کتابخانه');"
        "print(v); print(h[0][0].quote)", str(db)], cwd=ROOT, text=True)
    assert child.splitlines() == [third, "ساعت کتابخانه نه است."]
    print(json.dumps({"exit": 0, "memberships": [i.manifest["version_sha256"] for i in (a, b, c)],
                      "active_id": third, "add_and_rollback": True, "interrupted_commit_rejected": True,
                      "retired_rollback_rejected": True, "separate_process_reopen": True,
                      "api_corpus": "lifecycle-dev", "database": str(args.output / db.name)},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
