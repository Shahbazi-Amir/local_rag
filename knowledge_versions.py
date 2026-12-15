"""Transactional experimental version pointers for validated local drafts."""

from contextlib import closing, contextmanager
import fcntl
from hashlib import file_digest, sha256
import json
from pathlib import Path
import shutil
import sqlite3

from knowledge_ingest import is_ocr_part
from knowledge_registry import register_draft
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


@contextmanager
def _store_guard(store, db_path, *, initialize=False):
    """Serialize stage and retention for one dedicated artifact store."""
    owner = store / ".registry-owner"
    with (store / ".store.lock").open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        expected = str(db_path.resolve())
        if initialize and not owner.exists():
            publish_artifact(owner, lambda stream: stream.write(expected.encode()))
        if owner.read_text(encoding="utf-8") != expected:
            raise ValueError("artifact store belongs to a different registry")
        yield


def stage_version(db_path, store, dense_path, sparse_path, *, revision, dense_sha, sparse_sha, source_lineage=None):
    # Parse and check membership before storing either artifact.
    dense = load_dense_snapshot(dense_path, revision, dense_sha)
    load_sparse_index(dense, sparse_path, sparse_sha)
    members = {(chunk.source, chunk.sha256) for chunk in dense.chunks}
    names = {name for name, _ in members}
    source_lineage = source_lineage or {}
    if source_lineage.keys() - names or any(not isinstance(key, str) or not key.strip()
                                             for key in source_lineage.values()):
        raise ValueError("invalid source lineage declaration")
    lineage = {(name, source_lineage.get(name, name), digest) for name, digest in members}
    store = store.resolve()
    store.mkdir(mode=0o700, parents=True, exist_ok=True)
    with _store_guard(store, db_path, initialize=True):
        artifact_names = (store / f"{dense_sha}.zip", store / f"{sparse_sha}.json")
        with closing(sqlite3.connect(db_path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            # An inert restage of already retired identities is permitted, but
            # never create a new alias bridge from retired to live identities.
            blocked_keys, blocked_hashes = _retirement_state(db, dense.manifest["corpus_id"])
            if any((key in blocked_keys) != (digest in blocked_hashes)
                   for _, key, digest in lineage):
                raise ValueError("retired source alias cannot acquire a new identity")
            _pin(dense_path, artifact_names[0], dense_sha)
            _pin(sparse_path, artifact_names[1], sparse_sha)
            draft = register_draft(db, dense, dense_sha, sparse_sha)
            db.execute("""CREATE TABLE IF NOT EXISTS knowledge_versions_v1 (
                       id TEXT PRIMARY KEY, corpus TEXT NOT NULL, dense TEXT NOT NULL,
                       sparse TEXT NOT NULL, confirmed INTEGER NOT NULL DEFAULT 0)""")
            db.execute("""CREATE TABLE IF NOT EXISTS knowledge_active_v1 (
                       corpus TEXT PRIMARY KEY, id TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS knowledge_events_v1 (
                       seq INTEGER PRIMARY KEY, corpus TEXT NOT NULL, previous TEXT,
                       target TEXT NOT NULL, operation TEXT NOT NULL, evidence TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS knowledge_source_lineage_v1 (
                       version TEXT NOT NULL, source TEXT NOT NULL, lineage TEXT NOT NULL,
                       sha TEXT NOT NULL, PRIMARY KEY(version, source, sha))""")
            recorded = set(db.execute("SELECT source,lineage,sha FROM knowledge_source_lineage_v1 "
                                      "WHERE version=?", (draft["id"],)))
            if recorded and recorded != lineage:
                raise ValueError("version lineage declaration differs from recorded identity")
            db.executemany("INSERT OR IGNORE INTO knowledge_source_lineage_v1 VALUES (?, ?, ?, ?)",
                           ((draft["id"], *entry) for entry in lineage))
            db.execute("INSERT OR IGNORE INTO knowledge_versions_v1 VALUES (?, ?, ?, ?, 0)",
                       (draft["id"], draft["corpus_id"], *(str(path) for path in artifact_names)))
            # Keep identity edges independent of retained version artifacts.
            _remember_identity_edges(db, draft["corpus_id"], _identity_edges(db, draft["corpus_id"]))
    return draft


def _lineage(db, version, dense):
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='knowledge_source_lineage_v1'").fetchone():
        rows = set(db.execute("SELECT source,lineage,sha FROM knowledge_source_lineage_v1 "
                              "WHERE version=?", (version,)))
        if rows:
            if {(source, digest) for source, _, digest in rows} != {
                (chunk.source, chunk.sha256) for chunk in dense.chunks
            }:
                raise ValueError("version lineage differs from index membership")
            return rows
    return {(chunk.source, chunk.source, chunk.sha256) for chunk in dense.chunks}


def _retirement_tables(db):
    db.execute("""CREATE TABLE IF NOT EXISTS knowledge_retired_sources_v1 (
               corpus TEXT NOT NULL, sha TEXT NOT NULL, PRIMARY KEY (corpus, sha))""")
    db.execute("""CREATE TABLE IF NOT EXISTS knowledge_retired_lineage_v1 (
               corpus TEXT NOT NULL, lineage TEXT NOT NULL, PRIMARY KEY (corpus, lineage))""")


def _identity_edges(db, corpus):
    """Deduplicated lineage/hash links, including metadata-only restored history."""
    result = set()
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='knowledge_identity_edges_v1'").fetchone():
        result.update(db.execute(
            "SELECT lineage,sha FROM knowledge_identity_edges_v1 WHERE corpus=?", (corpus,)))
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='knowledge_source_lineage_v1'").fetchone():
        result.update(db.execute(
            "SELECT DISTINCT l.lineage,l.sha FROM knowledge_source_lineage_v1 l "
            "JOIN knowledge_versions_v1 v ON v.id=l.version WHERE v.corpus=?", (corpus,)))
    return result


def _remember_identity_edges(db, corpus, edges):
    db.execute("""CREATE TABLE IF NOT EXISTS knowledge_identity_edges_v1 (
               corpus TEXT NOT NULL, lineage TEXT NOT NULL, sha TEXT NOT NULL,
               PRIMARY KEY(corpus,lineage,sha))""")
    db.executemany("INSERT OR IGNORE INTO knowledge_identity_edges_v1 VALUES (?, ?, ?)",
                   ((corpus, key, digest) for key, digest in edges))


def _lineage_closure(db, corpus, keys=(), hashes=(), *, extra=()):
    """Connected component(s) of declared lineage keys and exact source hashes.

    Scope is one corpus and recorded edges, including drafts, not semantic
    similarity. Distinct namespaces avoid a lineage string colliding with a hash.
    """
    from collections import defaultdict
    edges = defaultdict(set)
    for key, digest in _identity_edges(db, corpus):
        a, b = ("lineage", key), ("sha", digest)
        edges[a].add(b)
        edges[b].add(a)
    for _, key, digest in extra:
        a, b = ("lineage", key), ("sha", digest)
        edges[a].add(b)
        edges[b].add(a)
    seen = {("lineage", key) for key in keys} | {("sha", digest) for digest in hashes}
    pending = list(seen)
    while pending:
        for node in edges[pending.pop()] - seen:
            seen.add(node)
            pending.append(node)
    return ({value for kind, value in seen if kind == "lineage"},
            {value for kind, value in seen if kind == "sha"})


def _retirement_state(db, corpus):
    """Effective ledger, including aliases recorded by older registry versions."""
    seeds = []
    for table, field in (("knowledge_retired_lineage_v1", "lineage"),
                         ("knowledge_retired_sources_v1", "sha")):
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE name=?", (table,)).fetchone()
        seeds.append({value for value, in db.execute(
            f"SELECT {field} FROM {table} WHERE corpus=?", (corpus,)
        )} if exists else set())
    if not any(seeds):
        return set(), set()
    return _lineage_closure(db, corpus, *seeds)


def _reject_retired(members, keys, hashes):
    if keys & {key for _, key, _ in members}:
        raise ValueError("target version contains a retired source lineage")
    if hashes & {digest for _, _, digest in members}:
        raise ValueError("target version contains a retired source")


def _checked_target(db, identifier):
    row = db.execute("""SELECT corpus,dense,sparse,confirmed,receipt
                        FROM knowledge_versions_v1 JOIN knowledge_drafts_v1 USING(id)
                        WHERE id=?""", (identifier,)).fetchone()
    if row is None:
        raise ValueError("unknown staged version")
    corpus, dense_path, sparse_path, confirmed, encoded = row
    if sha256(encoded.encode()).hexdigest() != identifier:
        raise ValueError("staged receipt SHA-256 mismatch")
    receipt = json.loads(encoded)
    dense = load_dense_snapshot(Path(dense_path), receipt["model_revision"], receipt["dense_sha256"])
    load_sparse_index(dense, Path(sparse_path), receipt["sparse_sha256"])
    if (dense.manifest["corpus_id"] != corpus
            or dense.manifest["version_sha256"] != receipt["membership_sha256"]):
        raise ValueError("staged receipt does not match artifact")
    if any(is_ocr_part(chunk.part) for chunk in dense.chunks):
        raise ValueError("unreviewed OCR evidence cannot become active")
    return corpus, dense, confirmed, receipt


def _retirement_plan(db, corpus, identifier, expected, dense):
    epoch = active_epoch(db, corpus)
    if not expected or epoch is None or epoch[0] != expected or identifier == expected:
        raise ValueError("active version conflict")
    _, old, _ = _load_active(db, corpus)
    target = _lineage(db, identifier, dense)
    retained_keys = {key for _, key, _ in target}
    old_members = _lineage(db, expected, old)
    removed = sorted(row for row in old_members if row[1] not in retained_keys)
    if not removed:
        raise ValueError("no removed source lineage")
    keys, hashes = _lineage_closure(db, corpus, {key for _, key, _ in removed},
                                   {digest for _, _, digest in removed},
                                   extra=old_members | target)
    # Include historical aliases and their other revisions, not just immediate
    # hashes. Reject any plan that would invalidate a retained target member.
    if keys & retained_keys or hashes & {digest for _, _, digest in target}:
        raise ValueError("retirement conflicts with retained source")
    blocked_keys, blocked_hashes = _retirement_state(db, corpus)
    _reject_retired(target, blocked_keys, blocked_hashes)
    plan = {"corpus_id": corpus, "target_id": identifier, "previous_id": expected,
            "epoch": epoch[1], "removed": [list(row) for row in removed],
            "retired_lineages": sorted(keys), "retired_hashes": sorted(hashes)}
    pin = sha256(json.dumps(plan, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return {**plan, "sha256": pin}


def retirement_preview(db_path, identifier, expected_current):
    """Read-only plan for retiring all lineages removed by one explicit release."""
    with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        corpus, dense, _, _ = _checked_target(db, identifier)
        return _retirement_plan(db, corpus, identifier, expected_current, dense)


def move_active(db_path, identifier, expected_current, review, *, rollback=False,
                retire_source_hashes=(), retire_removed_pin=None):
    """Compare-and-swap a pointer after revalidation and independent gate callback."""
    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        corpus, dense, confirmed, receipt = _checked_target(db, identifier)
        current = db.execute("SELECT id FROM knowledge_active_v1 WHERE corpus=?",
                             (corpus,)).fetchone()
        previous = current[0] if current else None
        if previous != expected_current or previous == identifier:
            raise ValueError("active version conflict")
        if rollback and not confirmed:
            raise ValueError("rollback target was never confirmed")
        if retire_removed_pin is not None:
            if rollback or retire_source_hashes:
                raise ValueError("retirement requires an explicit replacement")
            plan = _retirement_plan(db, corpus, identifier, previous, dense)
            if plan["sha256"] != retire_removed_pin:
                raise ValueError("stale retirement preview")
            retire_source_hashes = [digest for _, _, digest in plan["removed"]]
        _retirement_tables(db)
        retired_lineage, retired = _retirement_state(db, corpus)
        target_members = _lineage(db, identifier, dense)
        additions = set(retire_source_hashes)
        lineage_additions = set()
        if additions and (rollback or previous is None):
            raise ValueError("retirement requires replacement of an active version")
        if additions:
            _, old_dense, _ = _load_active(db, corpus)
            if not additions <= {chunk.sha256 for chunk in old_dense.chunks}:
                raise ValueError("retirement must reference active source hashes")
            old_members = _lineage(db, previous, old_dense)
            lineage_additions, additions = _lineage_closure(
                db, corpus, {key for _, key, digest in old_members if digest in additions},
                additions, extra=old_members | target_members)
        _reject_retired(target_members, retired_lineage | lineage_additions, retired | additions)
        evidence = review({"id": identifier, **receipt}, rollback)
        if not isinstance(evidence, str) or not evidence.strip():
            raise ValueError("release review evidence required")
        db.executemany("INSERT OR IGNORE INTO knowledge_retired_sources_v1 VALUES (?, ?)",
                       ((corpus, digest) for digest in retired | additions))
        db.executemany("INSERT OR IGNORE INTO knowledge_retired_lineage_v1 VALUES (?, ?)",
                       ((corpus, key) for key in retired_lineage | lineage_additions))
        db.execute("UPDATE knowledge_versions_v1 SET confirmed=1 WHERE id=?", (identifier,))
        db.execute("INSERT OR REPLACE INTO knowledge_active_v1 VALUES (?, ?)", (corpus, identifier))
        db.execute("INSERT INTO knowledge_events_v1(corpus,previous,target,operation,evidence) VALUES (?,?,?,?,?)",
                   (corpus, previous, identifier, "rollback" if rollback else "confirm",
                    evidence if retire_removed_pin is None else
                    f"{evidence}; retirement-preview-sha256={retire_removed_pin}"))
    return {"corpus_id": corpus, "active_id": identifier, "previous_id": previous}


def active_versions(db_path):
    with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='knowledge_active_v1'").fetchone():
            return []
        rows = db.execute("SELECT corpus,id FROM knowledge_active_v1 ORDER BY corpus").fetchall()
    return [{"corpus_id": corpus, "active_id": identifier} for corpus, identifier in rows]



def _load_active(db, corpus):
    row = db.execute("""SELECT a.id, v.dense, v.sparse, d.receipt
                        FROM knowledge_active_v1 a
                        JOIN knowledge_versions_v1 v ON v.id=a.id AND v.corpus=a.corpus
                        JOIN knowledge_drafts_v1 d ON d.id=a.id
                        WHERE a.corpus=? AND v.confirmed=1""", (corpus,)).fetchone()
    if row is None:
        raise LookupError("active corpus unavailable")
    identifier, dense_path, sparse_path, encoded = row
    if sha256(encoded.encode()).hexdigest() != identifier:
        raise ValueError("active receipt SHA-256 mismatch")
    receipt = json.loads(encoded)
    dense = load_dense_snapshot(Path(dense_path), receipt["model_revision"], receipt["dense_sha256"])
    sparse = load_sparse_index(dense, Path(sparse_path), receipt["sparse_sha256"])
    if (dense.manifest["corpus_id"] != corpus
            or dense.manifest["version_sha256"] != receipt["membership_sha256"]):
        raise ValueError("active membership mismatch")
    keys, hashes = _retirement_state(db, corpus)
    _reject_retired(_lineage(db, identifier, dense), keys, hashes)
    return identifier, dense, sparse


def active_dense_index(db_path, corpus):
    """Return the validated active index for a versioned update, if one exists."""
    with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='knowledge_active_v1'").fetchone():
            return None
        try:
            _, dense, _ = _load_active(db, corpus)
        except LookupError:
            return None
        return dense


def active_epoch(db, corpus):
    row = db.execute("""SELECT a.id, (SELECT MAX(seq) FROM knowledge_events_v1 WHERE corpus=a.corpus)
                        FROM knowledge_active_v1 a WHERE a.corpus=?""", (corpus,)).fetchone()
    return row


def active_witness(db_path, corpus, version, chunk_id):
    """Resolve an exact chunk in the active, validated and non-retired snapshot."""
    with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        epoch = active_epoch(db, corpus)
        if epoch is None or epoch[0] != version:
            raise LookupError("witness_version_not_active")
        ident, dense, _ = _load_active(db, corpus)
        if ident != version:
            raise LookupError("witness_version_not_active")
        matches = [c for c in dense.chunks if c.id == chunk_id]
        if len(matches) != 1:
            raise LookupError("witness_not_found")
        return matches[0], epoch


def search_active(db_path, corpus, question, top_k=5, *, embedder=None, revision=None,
                  with_epoch=False, mode=None, validate_query=None, include_table_headers=False, score_pairs=None, rerank_with_header=True):
    """Retrieve from one committed version. Legacy callers keep their prior policy."""
    from knowledge_hybrid import HybridIndex

    if mode is None:
        mode = "sparse" if embedder is None else "hybrid"
    if mode not in ("sparse", "dense", "hybrid", "reranked"):
        raise ValueError("invalid_retrieval_mode")
    if type(top_k) is not int or top_k < 1:
        raise ValueError("invalid_retrieval_limit")
    if mode == "reranked" and (score_pairs is None or top_k > 20):
        raise ValueError("reranker_unconfigured")
    if mode != "sparse" and embedder is None:
        raise ValueError("index_model_unconfigured")
    with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='knowledge_active_v1'").fetchone():
            raise LookupError("active corpus unavailable")
        identifier, dense, sparse = _load_active(db, corpus)
        if mode == "sparse":
            hits = sparse.search(question, top_k)
        else:
            if dense.model_revision != revision:
                raise ValueError("encoder_revision_mismatch")
            if validate_query is not None:
                validate_query(embedder, question, dense.manifest["normalization"])
            if mode == "dense":
                hits = next(dense.search(embedder, revision, [question], top_k))
            else:
                hits = HybridIndex(dense, sparse).search(embedder, revision, question,
                                                        20 if mode == "reranked" else top_k,
                                                        candidate_k=max(top_k, 20))
                if mode == "reranked":
                    from knowledge_rerank import rerank, table_passage_for
                    hits = rerank(question, hits, score_pairs, top_k,
                                  passage_for=table_passage_for(dense.chunks) if rerank_with_header
                                  else lambda c: c.quote)
        if include_table_headers:
            from table_context import append_linked_headers
            hits = append_linked_headers(hits, dense.chunks)
        return (identifier, hits, active_epoch(db, corpus)) if with_epoch else (identifier, hits)


def unreferenced_artifacts(db_path, store):
    """Report unreferenced content-addressed files without deleting or changing them."""
    import re

    with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        refs = {Path(path).resolve() for row in db.execute(
            "SELECT dense,sparse FROM knowledge_versions_v1"
        ) for path in row}
        return sorted(path.name for path in store.iterdir()
                      if not path.is_symlink() and path.is_file()
                      and re.fullmatch(r"[a-f0-9]{64}\.(zip|json)", path.name)
                      and path.resolve() not in refs)



def _orphan_plan(db_path, store, candidates, older_than_ns):
    from time import time_ns
    import stat

    if type(older_than_ns) is not int or not 0 < older_than_ns <= time_ns():
        raise ValueError("retention cutoff must be in the past")
    unused = set(unreferenced_artifacts(db_path, store))
    chosen = unused if candidates is None else unused & set(candidates)
    entries = []
    for name in sorted(chosen):
        path = store / name
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode) or before.st_mtime_ns >= older_than_ns:
            continue
        # Reject hard links: an orphan name is not proof of a separate copy.
        if before.st_nlink != 1:
            continue
        import os
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as stream:
            actual = os.fstat(stream.fileno())
            if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
                    actual.st_dev, actual.st_ino, actual.st_size, actual.st_mtime_ns, actual.st_ctime_ns):
                raise ValueError("orphan changed during audit")
            if file_digest(stream, "sha256").hexdigest() != path.stem:
                raise ValueError("orphan content does not match its pin")
            after = os.fstat(stream.fileno())
            if (actual.st_size, actual.st_mtime_ns, actual.st_ctime_ns) != (
                    after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                raise ValueError("orphan changed during audit")
        entries.append({"name": name, "bytes": before.st_size, "mtime_ns": before.st_mtime_ns,
                        "ctime_ns": before.st_ctime_ns, "device": before.st_dev, "inode": before.st_ino})
    plan = {"schema": "orphan-retention.v1", "registry": str(db_path.resolve()),
            "store": str(store), "older_than_ns": older_than_ns, "entries": entries,
            "total_bytes": sum(item["bytes"] for item in entries)}
    pin = sha256(json.dumps(plan, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return {**plan, "sha256": pin}


def orphan_retention_preview(db_path, store, *, older_than_ns):
    """Audit the whole dedicated store; no deletion."""
    store = store.resolve()
    with _store_guard(store, db_path):
        return _orphan_plan(db_path, store, None, older_than_ns)


def _unlink_plan(store, plan):
    # Preflight the full set before any unlink. The store guard prevents
    # supported staging and other retention commands from racing this check.
    for item in plan["entries"]:
        path = store / item["name"]
        now = path.lstat()
        if (now.st_dev, now.st_ino, now.st_size, now.st_mtime_ns, now.st_ctime_ns, now.st_nlink) != (
                item["device"], item["inode"], item["bytes"], item["mtime_ns"], item["ctime_ns"], 1):
            raise ValueError("orphan changed since audit")
    for item in plan["entries"]:
        (store / item["name"]).unlink()


def apply_orphan_retention(db_path, store, *, older_than_ns, preview_sha):
    """Explicitly apply exactly the current audited set, never new orphans."""
    store = store.resolve()
    with _store_guard(store, db_path):
        plan = _orphan_plan(db_path, store, None, older_than_ns)
        if plan["sha256"] != preview_sha:
            raise ValueError("stale orphan retention preview")
        _unlink_plan(store, plan)
        return plan


def purge_unreferenced_artifacts(db_path, store, candidates, *, older_than_ns, dry_run=True):
    """Legacy explicit-candidate API; default is audit only."""
    store = store.resolve()
    with _store_guard(store, db_path):
        plan = _orphan_plan(db_path, store, candidates, older_than_ns)
        if not dry_run:
            _unlink_plan(store, plan)
        return [item["name"] for item in plan["entries"]]
