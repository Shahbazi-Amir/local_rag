"""Bounded local upload jobs that publish only validated drafts."""

from base64 import b64decode
from contextlib import closing, nullcontext
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from threading import Event, Lock, Thread

from knowledge_ingest import EXTRACTORS
from knowledge_part_index import build_part_index
from knowledge_snapshot import save_dense_snapshot
from knowledge_sparse import build_sparse_index, save_sparse_index
from knowledge_versions import active_dense_index, stage_version
from light_runtime import ResourceStop

MAX_UPLOAD_FILES = 200
MAX_UPLOAD_BYTES = 2_000_000


class IngestCancelled(Exception):
    pass


class CancellableEncoder:
    def __init__(self, encoder, check):
        self.encoder = encoder
        self.check = check

    def encode(self, *args, **kwargs):
        self.check()
        return self.encoder.encode(*args, **kwargs)


class IngestJobs:
    def __init__(self, db, runtime, embedder, revision, *, work=nullcontext):
        self.db = db
        self.runtime = runtime
        self.embedder = embedder
        self.revision = revision
        self.work = work
        self._lock = Lock()
        self._closed = False
        self._cancelled = Event()
        self._worker = None
        self._identifier = None
        runtime.mkdir(mode=0o700, parents=True, exist_ok=True)
        with closing(sqlite3.connect(db)) as conn, conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS ingest_jobs_v1 (
                         id TEXT PRIMARY KEY, phase TEXT NOT NULL, result TEXT)""")
            conn.execute("UPDATE ingest_jobs_v1 SET phase='interrupted' "
                         "WHERE phase IN ('queued','indexing','staging','cancelling')")

    def get(self, identifier):
        with closing(sqlite3.connect(self.db)) as conn:
            row = conn.execute("SELECT phase,result FROM ingest_jobs_v1 WHERE id=?",
                               (identifier,)).fetchone()
        if row is None:
            raise LookupError("unknown job")
        return {"id": identifier, "phase": row[0], "result": json.loads(row[1]) if row[1] else None}

    def start(self, corpus, entries):
        if not isinstance(corpus, str) or not corpus.strip() or len(corpus) > 160 or (
            not isinstance(entries, list) or not 1 <= len(entries) <= MAX_UPLOAD_FILES
        ):
            raise ValueError("invalid batch")
        files = {}
        for entry in entries:
            name, encoded = entry["name"], entry["base64"]
            if (not isinstance(name, str) or Path(name).name != name or name in files
                    or Path(name).suffix.lower() not in EXTRACTORS or len(name.encode()) > 200
                    or any(char in name for char in "\\/:\x00") or not isinstance(encoded, str)):
                raise ValueError("invalid filename")
            files[name] = b64decode(encoded, validate=True)
        if sum(map(len, files.values())) > MAX_UPLOAD_BYTES:
            raise ValueError("batch too large")
        identity = [corpus, self.revision, [(name, sha256(raw).hexdigest())
                                             for name, raw in sorted(files.items())]]
        identifier = sha256(json.dumps(identity, ensure_ascii=False).encode()).hexdigest()
        with self._lock:
            if self._closed:
                raise RuntimeError("import service is stopping")
            with closing(sqlite3.connect(self.db)) as conn, conn:
                conn.execute("BEGIN IMMEDIATE")
                existing = conn.execute("SELECT phase FROM ingest_jobs_v1 WHERE id=?",
                                        (identifier,)).fetchone()
                if existing and existing[0] in ("queued", "indexing", "staging", "cancelling", "staged"):
                    return identifier
                if (self._worker is not None and self._worker.is_alive()) or conn.execute(
                    "SELECT 1 FROM ingest_jobs_v1 WHERE phase IN ('queued','indexing','staging','cancelling')"
                ).fetchone():
                    raise RuntimeError("another import is running")
                conn.execute("INSERT OR REPLACE INTO ingest_jobs_v1 VALUES (?, 'queued', NULL)",
                             (identifier,))
            self._cancelled.clear()
            self._identifier = identifier
            self._worker = Thread(target=self._run, args=(identifier, corpus, files), daemon=True)
            self._worker.start()
        return identifier

    def cancel(self, identifier):
        with self._lock, closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT phase FROM ingest_jobs_v1 WHERE id=?", (identifier,)).fetchone()
            if row is None:
                raise LookupError("unknown job")
            if row[0] not in ("queued", "indexing", "cancelling"):
                raise RuntimeError("job no longer cancellable")
            conn.execute("UPDATE ingest_jobs_v1 SET phase='cancelling' WHERE id=?", (identifier,))
            if identifier == self._identifier:
                self._cancelled.set()

    def close(self):
        with self._lock:
            self._closed = True
            self._cancelled.set()
            worker = self._worker
        if worker is not None:
            worker.join()

    def _check_cancel(self):
        if self._cancelled.is_set():
            raise IngestCancelled

    def _advance(self, identifier, expected, target):
        with closing(sqlite3.connect(self.db)) as conn, conn:
            cursor = conn.execute("UPDATE ingest_jobs_v1 SET phase=? WHERE id=? AND phase=?",
                                  (target, identifier, expected))
            if cursor.rowcount:
                return True
            conn.execute("UPDATE ingest_jobs_v1 SET phase='cancelled' WHERE id=? AND phase='cancelling'",
                         (identifier,))
            return False

    def _update(self, identifier, phase, result=None):
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("UPDATE ingest_jobs_v1 SET phase=CASE WHEN phase='cancelling' THEN 'cancelled' ELSE ? END,result=? WHERE id=?",
                         (phase, json.dumps(result, ensure_ascii=False) if result else None, identifier))

    def _run(self, identifier, corpus, files):
        from tempfile import TemporaryDirectory
        from dataclasses import asdict

        try:
            if not self._advance(identifier, "queued", "indexing"):
                return
            with TemporaryDirectory(dir=self.runtime) as work:
                source = Path(work)
                paths = []
                for name, raw in files.items():
                    self._check_cancel()
                    path = source / name
                    path.write_bytes(raw)
                    paths.append(path)
                with self.work():
                    try:
                        previous = active_dense_index(self.db, corpus)
                    except (OSError, sqlite3.Error, ValueError):
                        # Rebuild a draft even when the previous snapshot cannot be read.
                        previous = None
                    if previous is not None and (previous.manifest["schema_version"] != "part-membership.v1"
                                                 or previous.manifest["normalization"] != "persian.v2"):
                        previous = None
                    encoder = CancellableEncoder(self.embedder, self._check_cancel)
                    dense, rejects = build_part_index(encoder, self.revision, corpus, paths,
                                                      previous=previous,
                                                      checkpoint=self.runtime / "embedding.sqlite3",
                                                      normalization="persian.v2", quarantine_scans=True,
                                                      check_cancel=self._check_cancel)
                    sparse = build_sparse_index(dense) if dense.chunks else None
                quarantine = [asdict(item) for item in rejects]
                if not dense.chunks:
                    self._update(identifier, "failed", {"quarantine": quarantine})
                    return
                self._check_cancel()
                if not self._advance(identifier, "indexing", "staging"):
                    return
                dense_path, sparse_path = source / "dense.zip", source / "sparse.json"
                draft = stage_version(self.db, self.runtime / "artifacts", dense_path, sparse_path,
                                      revision=self.revision,
                                      dense_sha=save_dense_snapshot(dense, dense_path),
                                      sparse_sha=save_sparse_index(sparse, sparse_path))
                self._update(identifier, "staged", {"draft": draft, "quarantine": quarantine})
        except IngestCancelled:
            self._update(identifier, "cancelled")
        except ResourceStop:
            self._update(identifier, "failed", {"error": "resource_limit"})
        except Exception:
            self._update(identifier, "failed", {"error": "ingest_failed"})
