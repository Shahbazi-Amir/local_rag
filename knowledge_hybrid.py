"""Reciprocal Rank Fusion for the version-aligned Dense and Sparse indexes."""

from collections import defaultdict
from dataclasses import dataclass


RRF_K = 60


def reciprocal_rank_fusion(rankings, top_k, *, rank_constant=RRF_K):
    if type(rank_constant) is not int or rank_constant < 1:
        raise ValueError("RRF requires a positive rank constant")
    scores = defaultdict(float)
    chunks = {}
    for ranking in rankings:
        for rank, (chunk, _) in enumerate(ranking, 1):
            scores[chunk.id] += 1 / (rank_constant + rank)
            chunks[chunk.id] = chunk
    ids = sorted(scores, key=lambda key: (-scores[key], key))
    return [(chunks[key], scores[key]) for key in ids[:top_k]]


@dataclass(frozen=True)
class HybridIndex:
    dense: object
    sparse: object

    def __post_init__(self):
        if self.dense.manifest != self.sparse.manifest or self.dense.chunks != self.sparse.chunks:
            raise ValueError("Hybrid requires identical Dense and Sparse membership")

    def search(self, embedder, revision, question, top_k, *, candidate_k):
        if type(top_k) is not int or type(candidate_k) is not int or not 1 <= top_k <= candidate_k:
            raise ValueError("require 1 <= top_k <= candidate_k")
        dense = next(self.dense.search(embedder, revision, [question], candidate_k))
        sparse = self.sparse.search(question, candidate_k)
        return reciprocal_rank_fusion((dense, sparse), top_k)
