"""Portable active-only export with retirement ledger and pinned artifact digests."""

from contextlib import closing, suppress
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from typing import Callable

from knowledge_versions import (_lineage, _load_active, _pin, _retirement_tables,
                                _retirement_state, _identity_edges, _remember_identity_edges,
                                move_active, stage_version)

SCHEMA = "active-export.v2"
MAX_MANIFEST_BYTES = 32 * 1024**2
MAX_IDENTITY_EDGES = 100_000


def _validate_edges(edges):
    import re
    if not isinstance(edges, list) or not 1 <= len(edges) <= MAX_IDENTITY_EDGES:
        raise ValueError("invalid restore identity edge count")
    for row in edges:
        if (not isinstance(row, list) or len(row) != 2 or not isinstance(row[0], str)
                or not row[0].strip() or len(row[0].encode("utf-8")) > 4096
                or not isinstance(row[1], str) or not re.fullmatch(r"[a-f0-9]{64}", row[1])):
            raise ValueError("invalid restore identity edge")
    if edges != [list(row) for row in sorted(set(map(tuple, edges)))]:
        raise ValueError("noncanonical restore identity edges")
    return edges


def _identity_digest(corpus, edges):
    encoded = json.dumps(["identity-history.v1", corpus, edges], ensure_ascii=False,
                         sort_keys=True).encode()
    return sha256(encoded).hexdigest()


def _history(db, corpus, identifier, dense):
    # Legacy active versions may predate the per-version lineage table.
    edges = _identity_edges(db, corpus) | {
        (key, digest) for _, key, digest in _lineage(db, identifier, dense)}
    return _validate_edges([list(row) for row in sorted(edges)])


def identity_head(db_path, corpus):
    """Pin identity history independently of the backup and retirement head."""
    with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        identifier, dense, _ = _load_active(db, corpus)
        return _identity_digest(corpus, _history(db, corpus, identifier, dense))


def _retirement_ledger(db, corpus):
    keys, hashes = _retirement_state(db, corpus)
    return {"lineage": sorted(keys), "sha": sorted(hashes)}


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
        manifest = {"schema": SCHEMA, "active_id": identifier, "receipt": receipt,
                    "lineage": {name: key for name, key, _ in _lineage(db, identifier, dense)},
                    "retirements": ledger,
                    "identity_edges": _history(db, corpus, identifier, dense)}
        raw = json.dumps(manifest, ensure_ascii=False, sort_keys=True).encode()
        if len(raw) > MAX_MANIFEST_BYTES:
            raise ValueError("restore manifest size limit")
        folder.mkdir(mode=0o700)
        _pin(Path(old_dense), folder / "dense.zip", receipt["dense_sha256"])
        _pin(Path(old_sparse), folder / "sparse.json", receipt["sparse_sha256"])
        with (folder / "manifest.json").open("xb") as stream:
            stream.write(raw)
    return sha256(raw).hexdigest()


@dataclass(frozen=True)
class RestoreSource:
    bundle: Path
    manifest_sha: str
    latest_retirement_sha: str
    review: Callable[[dict, bool], str | None]
    latest_identity_sha: str | None = None
    authorized_active_id: str | None = None
    authorized_corpus: str | None = None


def _checked_manifest(source):
    with (source.bundle / "manifest.json").open("rb") as stream:
        raw = stream.read(MAX_MANIFEST_BYTES + 1)
    if len(raw) > MAX_MANIFEST_BYTES:
        raise ValueError("restore manifest size limit")
    if sha256(raw).hexdigest() != source.manifest_sha:
        raise ValueError("restore manifest SHA-256 mismatch")
    manifest = json.loads(raw)
    if manifest.get("schema") != SCHEMA:
        raise ValueError("unsupported restore schema; re-export from a trusted source with identity history")
    if set(manifest) != {"schema", "active_id", "receipt", "lineage", "retirements", "identity_edges"}:
        raise ValueError("invalid restore manifest fields")
    if (source.authorized_active_id is not None and manifest["active_id"] != source.authorized_active_id
            or source.authorized_corpus is not None and manifest["receipt"]["corpus_id"] != source.authorized_corpus):
        raise ValueError("restore target differs from signed authorization")
    edges = _validate_edges(manifest["identity_edges"])
    if _identity_digest(manifest["receipt"]["corpus_id"], edges) != source.latest_identity_sha:
        raise ValueError("restore identity history does not match trusted current state")
    if (_retirement_digest(manifest["receipt"]["corpus_id"], manifest["retirements"])
            != source.latest_retirement_sha):
        raise ValueError("restore retirement ledger does not match trusted current state")
    return manifest


def _restore_one(source, manifest, db_path, store):
    receipt = manifest["receipt"]
    draft = stage_version(db_path, store, source.bundle / "dense.zip", source.bundle / "sparse.json",
                          revision=receipt["model_revision"], dense_sha=receipt["dense_sha256"],
                          sparse_sha=receipt["sparse_sha256"], source_lineage=manifest["lineage"])
    if draft != {"id": manifest["active_id"], **receipt}:
        raise ValueError("restore receipt mismatch")
    corpus = receipt["corpus_id"]
    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        edges = set(map(tuple, manifest["identity_edges"]))
        if not _identity_edges(db, corpus) <= edges:
            raise ValueError("restore identity history omits active membership")
        _remember_identity_edges(db, corpus, edges)
        _retirement_tables(db)
        db.executemany("INSERT INTO knowledge_retired_sources_v1 VALUES (?, ?)",
                       ((corpus, value) for value in manifest["retirements"]["sha"]))
        db.executemany("INSERT INTO knowledge_retired_lineage_v1 VALUES (?, ?)",
                       ((corpus, value) for value in manifest["retirements"]["lineage"]))
        if _retirement_digest(corpus, _retirement_ledger(db, corpus)) != source.latest_retirement_sha:
            raise ValueError("restore retirement history is inconsistent")
        if _identity_digest(corpus, [list(row) for row in sorted(_identity_edges(db, corpus))]) != source.latest_identity_sha:
            raise ValueError("restore identity history is inconsistent")
    move_active(db_path, draft["id"], None, source.review)


def restore_active_set(sources, destination):
    """Restore independently pinned active exports into one fresh registry."""
    checked = [(source, _checked_manifest(source)) for source in sources]
    corpora = {manifest["receipt"]["corpus_id"] for _, manifest in checked}
    if not checked or len(checked) != len(corpora):
        raise ValueError("restore requires at least one source and unique corpora")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    destination = destination.resolve()
    db_path, store = destination / "registry.sqlite3", destination / "artifacts"
    with TemporaryDirectory(prefix=".restore-", dir=destination.parent) as work:
        staged_db, staged_store = Path(work) / "registry.sqlite3", Path(work) / "artifacts"
        for source, manifest in checked:
            _restore_one(source, manifest, staged_db, staged_store)
        with closing(sqlite3.connect(staged_db)) as db, db:
            rows = db.execute("SELECT id,dense,sparse FROM knowledge_versions_v1").fetchall()
            db.executemany("UPDATE knowledge_versions_v1 SET dense=?,sparse=? WHERE id=?",
                           ((str(store / Path(dense).name), str(store / Path(sparse).name), ident)
                            for ident, dense, sparse in rows))
        (staged_store / ".registry-owner").write_text(str(db_path), encoding="utf-8")
        destination.mkdir(mode=0o700)
        moved_store = False
        try:
            staged_store.rename(store)
            moved_store = True
            # The registry becomes discoverable only after every artifact is in place.
            os.link(staged_db, db_path)
        except BaseException:
            if moved_store:
                with suppress(OSError):
                    store.rename(staged_store)
            with suppress(OSError):
                destination.rmdir()
            raise
    return db_path


def restore_active(bundle, manifest_sha, destination, review, *, latest_retirement_sha,
                   latest_identity_sha=None):
    return restore_active_set((RestoreSource(bundle, manifest_sha, latest_retirement_sha, review,
                                             latest_identity_sha),), destination)
