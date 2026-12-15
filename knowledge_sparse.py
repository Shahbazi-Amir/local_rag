"""Version-bound Persian BM25 postings over the same chunks as DenseIndex."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from math import log1p
import re

from knowledge import normalize_persian
from knowledge_manifest import compare_membership, verify_manifest


TOKENIZER = "persian-lexical.v1"


def tokens(text, policy="persian.v1"):
    return re.findall(r"[^\W_]+", normalize_persian(text, policy).text.casefold())


@dataclass(frozen=True)
class SparseIndex:
    manifest: dict
    chunks: tuple
    term_counts: dict
    postings: dict
    lengths: dict

    def search(self, question, top_k):
        scores = defaultdict(float)
        k1, b = 1.2, 0.30
        size = len(self.chunks)
        average = sum(self.lengths.values()) / size if size else 0
        for term in sorted(set(tokens(question, self.manifest["normalization"]))):
            postings = self.postings.get(term, {})
            df = len(postings)
            if not df:
                continue
            idf = log1p((size - df + 0.5) / (df + 0.5))
            for chunk_id, count in postings.items():
                length_factor = 1 - b + b * self.lengths[chunk_id] / average
                scores[chunk_id] += idf * count * (k1 + 1) / (count + k1 * length_factor)
        chunks = {chunk.id: chunk for chunk in self.chunks}
        return [(chunks[chunk_id], scores[chunk_id]) for chunk_id in
                sorted(scores, key=lambda key: (-scores[key], key))[:top_k]]


def build_sparse_index(dense, previous=None):
    verify_manifest(dense.manifest)
    if [chunk.id for chunk in dense.chunks] != [row["id"] for row in dense.manifest["members"]]:
        raise ValueError("sparse chunks differ from ordered Dense membership")
    reusable = {}
    if previous is not None:
        delta = compare_membership(previous.manifest, dense.manifest)
        old = {chunk.id: chunk for chunk in previous.chunks}
        reusable = {chunk_id: old[chunk_id] for chunk_id in delta["unchanged"]}
    counts = {
        chunk.id: (previous.term_counts[chunk.id] if reusable.get(chunk.id) == chunk
                   else Counter(tokens(chunk.quote, dense.manifest["normalization"])))
        for chunk in dense.chunks
    }
    return _assemble(dense, counts)


def _assemble(dense, counts):
    postings = defaultdict(dict)
    lengths = {}
    for chunk_id, terms in counts.items():
        lengths[chunk_id] = sum(terms.values())
        for term, count in terms.items():
            postings[term][chunk_id] = count
    return SparseIndex(dense.manifest, dense.chunks, counts, dict(postings), lengths)


def save_sparse_index(index, path):
    import json
    from local_artifact import publish_artifact

    data = {"schema": "sparse-index.v1", "tokenizer": TOKENIZER,
            "membership_sha256": index.manifest["version_sha256"],
            "term_counts": index.term_counts}
    payload = json.dumps(data, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":")).encode()
    return publish_artifact(path, lambda stream: stream.write(payload))


def load_sparse_index(dense, path, expected_sha256):
    from hashlib import sha256
    import json

    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("sparse snapshot SHA-256 mismatch")
    data = json.loads(raw)
    if (data["schema"] != "sparse-index.v1" or data["tokenizer"] != TOKENIZER
            or data["membership_sha256"] != dense.manifest["version_sha256"]):
        raise ValueError("sparse snapshot differs from Dense membership or tokenizer")
    verify_manifest(dense.manifest)
    if [chunk.id for chunk in dense.chunks] != [row["id"] for row in dense.manifest["members"]]:
        raise ValueError("sparse chunks differ from ordered Dense membership")
    counts = data["term_counts"]
    if set(counts) != {chunk.id for chunk in dense.chunks} or any(
        not isinstance(terms, dict) or any(not term or type(n) is not int or n < 1
                                          for term, n in terms.items())
        for terms in counts.values()
    ):
        raise ValueError("invalid sparse term counts")
    return _assemble(dense, counts)
