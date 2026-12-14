"""Cross-encoder reranking without changing retrieval membership or locators."""

from math import isfinite


def rerank(question, candidates, score_pairs, top_k):
    candidates = tuple(candidates)
    if type(top_k) is not int or top_k < 1:
        raise ValueError("rerank requires a positive top_k")
    if len({chunk.id for chunk, _ in candidates}) != len(candidates):
        raise ValueError("rerank requires distinct candidate IDs")
    if not candidates:
        return []
    scores = list(score_pairs([(question, chunk.quote) for chunk, _ in candidates]))
    if len(scores) != len(candidates) or any(not isfinite(score) for score in scores):
        raise ValueError("reranker returned invalid scores")
    order = sorted(range(len(scores)), key=lambda index: (-scores[index], index))
    return [(candidates[index][0], float(scores[index])) for index in order[:top_k]]
