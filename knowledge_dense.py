"""Incremental, in-memory E5 index for versioned TXT corpora."""

from dataclasses import dataclass

from embedding_checkpoint import encode_passages
from knowledge import normalize_persian
from knowledge_manifest import compare_membership, manifest_for_prepared
from knowledge_retrieval import prepare_txt
from local_rag import Chunk, encode_e5, normalize, rank_dense


@dataclass(frozen=True)
class DenseIndex:
    model_revision: str
    manifest: dict
    chunks: tuple[Chunk, ...]
    vectors: object

    def search(self, embedder, model_revision, questions, top_k):
        if model_revision != self.model_revision:
            raise ValueError("query encoder revision differs from index revision")
        normalized = [normalize_persian(question).text for question in questions]
        if any(not question for question in normalized):
            raise ValueError("question is empty after normalization")
        queries = encode_e5(embedder, ["query: " + normalize(q) for q in normalized])
        yield from rank_dense(self.chunks, self.vectors, queries, top_k)


def build_dense_index(embedder, model_revision, corpus_id, paths, previous=None, *,
                      checkpoint=None, batch_size=32):
    import numpy as np

    if not model_revision:
        raise ValueError("an encoder revision is required")
    prepared = prepare_txt(corpus_id, paths) if paths else []
    manifest = manifest_for_prepared(corpus_id, prepared)
    chunks = tuple(original for original, _ in prepared)
    reusable = {}
    if previous is not None:
        delta = compare_membership(previous.manifest, manifest)
        if previous.model_revision == model_revision:
            unchanged = set(delta["unchanged"])
            old_hashes = {row["id"]: row["normalized_sha256"]
                          for row in previous.manifest["members"]}
            matching = {row["id"] for row in manifest["members"]
                        if row["normalized_sha256"] == old_hashes.get(row["id"])}
            reusable = {chunk.id: vector for chunk, vector in
                        zip(previous.chunks, previous.vectors, strict=True)
                        if chunk.id in unchanged and chunk.id in matching}
    inputs = [
        "passage: " + normalize(copy.quote) for original, copy in prepared
        if original.id not in reusable
    ]
    fresh = (encode_e5(embedder, inputs) if checkpoint is None else
             encode_passages(embedder, inputs, model_revision, manifest["version_sha256"],
                             checkpoint, batch_size))
    encoded = iter(fresh)
    vectors = np.stack([reusable[chunk.id] if chunk.id in reusable else next(encoded)
                        for chunk in chunks]) if chunks else fresh
    vectors.setflags(write=False)
    return DenseIndex(model_revision, manifest, chunks, vectors)
