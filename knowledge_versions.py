"""Transactional experimental version pointers for validated local drafts."""

from contextlib import closing
from hashlib import file_digest, sha256
import json
from pathlib import Path
import shutil
import sqlite3

from knowledge_registry import stage_draft
from knowledge_snapshot import load_dense_snapshot
from knowledge_sparse import load_sparse_index
from local_artifact import publish_artifact


def _pin(path, target, digest):
    if not target.exists():
        def copy(stream):
            with path.open("rb") as source:
                shutil.copyfileobj(source, stream)
            stream.seek(0)
            if file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError("artifact SHA-256 mismatch before publication")

        try:
            publish_artifact(target, copy)
        except FileExistsError:
            pass
    with target.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError("stored artifact SHA-256 mismatch")


def stage_version(db_path, store, dense_path, sparse_path, *, revision, dense_sha, sparse_sha):
    # Parse and check membership before storing either artifact.
    dense = load_dense_snapshot(dense_path, revision, dense_sha)
    load_sparse_index(dense, sparse_path, sparse_sha)
    store = store.resolve()
    store.mkdir(mode=0o700, parents=True, exist_ok=True)
    artifact_names = (store / f"{dense_sha}.zip", store / f"{sparse_sha}.json")
    _pin(dense_path, artifact_names[0], dense_sha)
    _pin(sparse_path, artifact_names[1], sparse_sha)
    draft = stage_draft(db_path, *artifact_names, revision=revision, dense_sha=dense_sha,
                        sparse_sha=sparse_sha)
    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS knowledge_versions_v1 (
                   id TEXT PRIMARY KEY, corpus TEXT NOT NULL, dense TEXT NOT NULL,
                   sparse TEXT NOT NULL, confirmed INTEGER NOT NULL DEFAULT 0)""")
        db.execute("""CREATE TABLE IF NOT EXISTS knowledge_active_v1 (
                   corpus TEXT PRIMARY KEY, id TEXT NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS knowledge_events_v1 (
                   seq INTEGER PRIMARY KEY, corpus TEXT NOT NULL, previous TEXT,
                   target TEXT NOT NULL, operation TEXT NOT NULL, evidence TEXT NOT NULL)""")
        db.execute("INSERT OR IGNORE INTO knowledge_versions_v1 VALUES (?, ?, ?, ?, 0)",
                   (draft["id"], draft["corpus_id"], *(str(path) for path in artifact_names)))
    return draft


def move_active(db_path, identifier, expected_current, review, *, rollback=False):
    """Compare-and-swap a pointer after revalidation and independent gate callback."""
    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""SELECT corpus,dense,sparse,confirmed,receipt
                            FROM knowledge_versions_v1 JOIN knowledge_drafts_v1 USING(id)
                            WHERE id=?""", (identifier,)).fetchone()
        if row is None:
            raise ValueError("unknown staged version")
        corpus, dense_path, sparse_path, confirmed, encoded = row
        if sha256(encoded.encode()).hexdigest() != identifier:
            raise ValueError("staged receipt SHA-256 mismatch")
        receipt = json.loads(encoded)
        current = db.execute("SELECT id FROM knowledge_active_v1 WHERE corpus=?",
                             (corpus,)).fetchone()
        previous = current[0] if current else None
        if previous != expected_current or previous == identifier:
            raise ValueError("active version conflict")
        if rollback and not confirmed:
            raise ValueError("rollback target was never confirmed")
        dense = load_dense_snapshot(Path(dense_path), receipt["model_revision"], receipt["dense_sha256"])
        load_sparse_index(dense, Path(sparse_path), receipt["sparse_sha256"])
        if (dense.manifest["corpus_id"] != corpus
                or dense.manifest["version_sha256"] != receipt["membership_sha256"]):
            raise ValueError("staged receipt does not match artifact")
        evidence = review({"id": identifier, **receipt}, rollback)
        if not isinstance(evidence, str) or not evidence.strip():
            raise ValueError("release review evidence required")
        db.execute("UPDATE knowledge_versions_v1 SET confirmed=1 WHERE id=?", (identifier,))
        db.execute("INSERT OR REPLACE INTO knowledge_active_v1 VALUES (?, ?)", (corpus, identifier))
        db.execute("INSERT INTO knowledge_events_v1(corpus,previous,target,operation,evidence) VALUES (?,?,?,?,?)",
                   (corpus, previous, identifier, "rollback" if rollback else "confirm", evidence))
    return {"corpus_id": corpus, "active_id": identifier, "previous_id": previous}


def active_versions(db_path):
    with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='knowledge_active_v1'").fetchone():
            return []
        rows = db.execute("SELECT corpus,id FROM knowledge_active_v1 ORDER BY corpus").fetchall()
    return [{"corpus_id": corpus, "active_id": identifier} for corpus, identifier in rows]
