"""Portable active-only export with retirement ledger and pinned artifact digests."""

from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from knowledge_versions import (_lineage, _load_active, _pin, _retirement_tables,
                                move_active, stage_version)


def _retirement_ledger(db, corpus):
    ledger = {}
    for table, field in (("knowledge_retired_sources_v1", "sha"),
                         ("knowledge_retired_lineage_v1", "lineage")):
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE name=?", (table,)).fetchone()
        ledger[field] = sorted(value for value, in db.execute(
            f"SELECT {field} FROM {table} WHERE corpus=?", (corpus,)
        )) if exists else []
    return ledger


def _retirement_digest(corpus, ledger):
    encoded = json.dumps([corpus, ledger], ensure_ascii=False, sort_keys=True).encode()
    return sha256(encoded).hexdigest()


def retirement_head(db_path, corpus):
    """Read the current ledger pin from a separately trusted authority."""
    with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        return _retirement_digest(corpus, _retirement_ledger(db, corpus))


def export_active(db_path, corpus, folder):
    with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        identifier, dense, _ = _load_active(db, corpus)
        old_dense, old_sparse, encoded = db.execute(
            "SELECT dense,sparse,receipt FROM knowledge_versions_v1 "
            "JOIN knowledge_drafts_v1 USING(id) WHERE id=?", (identifier,)
        ).fetchone()
        ledger = _retirement_ledger(db, corpus)
        receipt = json.loads(encoded)
        manifest = {"schema": "active-export.v1", "active_id": identifier, "receipt": receipt,
                    "lineage": {name: key for name, key, _ in _lineage(db, identifier, dense)},
                    "retirements": ledger}
        folder.mkdir(mode=0o700)
        _pin(Path(old_dense), folder / "dense.zip", receipt["dense_sha256"])
        _pin(Path(old_sparse), folder / "sparse.json", receipt["sparse_sha256"])
        raw = json.dumps(manifest, ensure_ascii=False, sort_keys=True).encode()
        with (folder / "manifest.json").open("xb") as stream:
            stream.write(raw)
    return sha256(raw).hexdigest()


def restore_active(bundle, manifest_sha, destination, review, *, latest_retirement_sha):
    raw = (bundle / "manifest.json").read_bytes()
    if sha256(raw).hexdigest() != manifest_sha:
        raise ValueError("restore manifest SHA-256 mismatch")
    manifest = json.loads(raw)
    if manifest["schema"] != "active-export.v1":
        raise ValueError("unsupported restore schema")
    receipt = manifest["receipt"]
    if _retirement_digest(receipt["corpus_id"], manifest["retirements"]) != latest_retirement_sha:
        raise ValueError("restore retirement ledger does not match trusted current state")
    destination.mkdir(mode=0o700)
    db_path = destination / "registry.sqlite3"
    draft = stage_version(db_path, destination / "artifacts", bundle / "dense.zip",
                          bundle / "sparse.json", revision=receipt["model_revision"],
                          dense_sha=receipt["dense_sha256"], sparse_sha=receipt["sparse_sha256"],
                          source_lineage=manifest["lineage"])
    if draft != {"id": manifest["active_id"], **receipt}:
        raise ValueError("restore receipt mismatch")
    corpus = receipt["corpus_id"]
    with closing(sqlite3.connect(db_path)) as db, db:
        _retirement_tables(db)
        db.executemany("INSERT INTO knowledge_retired_sources_v1 VALUES (?, ?)",
                       ((corpus, value) for value in manifest["retirements"]["sha"]))
        db.executemany("INSERT INTO knowledge_retired_lineage_v1 VALUES (?, ?)",
                       ((corpus, value) for value in manifest["retirements"]["lineage"]))
    move_active(db_path, draft["id"], None, review)
    return db_path
