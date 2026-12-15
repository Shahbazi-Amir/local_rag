"""Transactional checkpoints for complete E5 passage batches."""

from contextlib import closing
from hashlib import sha256
from io import BytesIO
import json
import sqlite3

from light_runtime import checkpoint
from local_rag import encode_e5


def encode_passages(embedder, inputs, revision, membership_sha, path, batch_size, *, progress=None):
    import numpy as np

    if type(batch_size) is not int or batch_size < 1:
        raise ValueError("embedding batch size must be a positive integer")
    if not inputs:
        return encode_e5(embedder, [])
    batches = []
    cache_hits = 0
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS embedding_batches_v1 (
                    key TEXT PRIMARY KEY, digest TEXT NOT NULL, vectors BLOB NOT NULL
                )
            """)
        for start in range(0, len(inputs), batch_size):
            checkpoint()
            batch = inputs[start:start + batch_size]
            key = sha256(json.dumps([revision, membership_sha, batch],
                                   ensure_ascii=False).encode()).hexdigest()
            row = db.execute("SELECT digest, vectors FROM embedding_batches_v1 WHERE key = ?",
                             (key,)).fetchone()
            if row is not None:
                cache_hits += len(batch)
            if row is None:
                vectors = encode_e5(embedder, batch)
                stream = BytesIO()
                np.save(stream, vectors, allow_pickle=False)
                raw = stream.getvalue()
                with db:
                    db.execute("INSERT OR IGNORE INTO embedding_batches_v1 VALUES (?, ?, ?)",
                               (key, sha256(raw).hexdigest(), raw))
                row = db.execute("SELECT digest, vectors FROM embedding_batches_v1 WHERE key = ?",
                                 (key,)).fetchone()
            digest, raw = row
            if sha256(raw).hexdigest() != digest:
                raise ValueError("embedding checkpoint SHA-256 mismatch")
            vectors = np.load(BytesIO(raw), allow_pickle=False)
            if (vectors.shape != (len(batch), 384) or vectors.dtype.kind != "f"
                    or not np.isfinite(vectors).all()):
                raise ValueError("invalid embedding checkpoint vectors")
            batches.append(vectors)
            if progress is not None:
                progress({"inputs_done": start + len(batch), "batches_done": len(batches),
                          "cache_hits": cache_hits})
    return np.concatenate(batches)
