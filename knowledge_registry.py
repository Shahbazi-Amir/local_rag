"""Local draft registry for validated knowledge snapshots."""

from contextlib import closing
from hashlib import sha256
import json
import sqlite3

from knowledge_snapshot import load_dense_snapshot
from knowledge_sparse import load_sparse_index


def stage_draft(db_path, dense_path, sparse_path, *, revision, dense_sha, sparse_sha):
    dense = load_dense_snapshot(dense_path, revision, dense_sha)
    load_sparse_index(dense, sparse_path, sparse_sha)
    with closing(sqlite3.connect(db_path)) as db, db:
        return register_draft(db, dense, dense_sha, sparse_sha)


def register_draft(db, dense, dense_sha, sparse_sha):
    manifest = dense.manifest
    row = {
        "corpus_id": manifest["corpus_id"],
        "membership_sha256": manifest["version_sha256"],
        "model_revision": dense.model_revision,
        "dense_sha256": dense_sha,
        "sparse_sha256": sparse_sha,
        "state": "draft",
        "members": len(dense.chunks),
    }
    encoded = json.dumps(row, ensure_ascii=False, sort_keys=True)
    identifier = sha256(encoded.encode()).hexdigest()
    db.execute("""CREATE TABLE IF NOT EXISTS knowledge_drafts_v1 (
               id TEXT PRIMARY KEY, receipt TEXT NOT NULL)""")
    db.execute("INSERT OR IGNORE INTO knowledge_drafts_v1 VALUES (?, ?)", (identifier, encoded))
    return {"id": identifier, **row}


def list_drafts(db_path):
    with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='knowledge_drafts_v1'").fetchone():
            return []
        return [{"id": identifier, **json.loads(receipt)} for identifier, receipt in
                db.execute("SELECT id, receipt FROM knowledge_drafts_v1 ORDER BY id")]
