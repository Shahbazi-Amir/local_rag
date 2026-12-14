"""Atomic, versioned DenseIndex snapshots for local storage."""

from dataclasses import asdict, replace
from hashlib import file_digest, sha256
from io import BytesIO
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZIP_STORED, BadZipFile, ZipFile

from knowledge import normalize_persian
from knowledge_dense import DenseIndex
from knowledge_manifest import manifest_for_prepared, verify_manifest
from local_rag import Chunk


SCHEMA = "dense-snapshot.v1"


def _validate(index):
    import numpy as np

    if not isinstance(index.model_revision, str) or not index.model_revision.strip():
        raise ValueError("snapshot requires an encoder revision")
    verify_manifest(index.manifest)
    for chunk in index.chunks:
        if (type(chunk.line) is not int or chunk.line < 1
                or type(chunk.start) is not int or type(chunk.end) is not int
                or chunk.start < 0 or chunk.end <= chunk.start
                or chunk.end - chunk.start != len(chunk.quote)):
            raise ValueError("invalid snapshot locator")
    prepared = [(chunk, replace(chunk, quote=normalize_persian(chunk.quote).text))
                for chunk in index.chunks]
    if manifest_for_prepared(index.manifest["corpus_id"], prepared) != index.manifest:
        raise ValueError("snapshot chunks differ from ordered membership manifest")
    vectors = index.vectors
    if (vectors.shape != (len(index.chunks), 384) or vectors.dtype.kind != "f"
            or not np.isfinite(vectors).all()):
        raise ValueError("invalid snapshot vectors")


def save_dense_snapshot(index, path: Path):
    """Publish a new snapshot without replacing any existing path. Return its SHA-256."""
    import numpy as np

    _validate(index)
    with NamedTemporaryFile(dir=path.parent, prefix=".dense-", delete=False) as staged:
        temp_path = Path(staged.name)
        try:
            with ZipFile(staged, "w", compression=ZIP_STORED) as archive:
                with archive.open("vectors.npy", "w", force_zip64=True) as vectors:
                    np.save(vectors, index.vectors, allow_pickle=False)
                with archive.open("vectors.npy") as vectors:
                    vector_sha = file_digest(vectors, "sha256").hexdigest()
                archive.writestr("metadata.json", json.dumps({
                    "schema": SCHEMA,
                    "model_revision": index.model_revision,
                    "manifest": index.manifest,
                    "chunks": [asdict(chunk) for chunk in index.chunks],
                    "vectors_sha256": vector_sha,
                }, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
            staged.flush()
            os.fsync(staged.fileno())
            staged.seek(0)
            digest = file_digest(staged, "sha256").hexdigest()
            os.link(temp_path, path)
            directory = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            temp_path.unlink()
    return digest


def load_dense_snapshot(path: Path, model_revision: str, expected_sha256: str):
    """Load a pinned artifact and validate its model, locators and ordered vector rows."""
    import numpy as np

    with path.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != expected_sha256:
            raise ValueError("snapshot SHA-256 mismatch")
        stream.seek(0)
        try:
            with ZipFile(stream) as archive:
                if sorted(archive.namelist()) != ["metadata.json", "vectors.npy"]:
                    raise ValueError("invalid snapshot members")
                metadata = json.loads(archive.read("metadata.json"))
                if metadata["schema"] != SCHEMA:
                    raise ValueError("unsupported dense snapshot schema")
                if metadata["model_revision"] != model_revision:
                    raise ValueError("snapshot encoder revision mismatch")
                raw_vectors = archive.read("vectors.npy")
                if sha256(raw_vectors).hexdigest() != metadata["vectors_sha256"]:
                    raise ValueError("snapshot vector SHA-256 mismatch")
                vectors = np.load(BytesIO(raw_vectors), allow_pickle=False)
                index = DenseIndex(model_revision, metadata["manifest"],
                                   tuple(Chunk(**row) for row in metadata["chunks"]), vectors)
                _validate(index)
        except (BadZipFile, EOFError, KeyError, TypeError, AttributeError) as exc:
            raise ValueError("invalid dense snapshot") from exc
    vectors.setflags(write=False)
    return index
