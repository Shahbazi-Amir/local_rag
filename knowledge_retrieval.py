"""R1 TXT lineage integration with the existing E5/NumPy retriever."""

from dataclasses import replace
from pathlib import Path

from knowledge import Document, TextChunk, normalize_persian
from local_rag import Chunk, load_chunks, retrieve


def prepare_txt(corpus_id: str, paths: list[Path]):
    """Pair original spans with NB08-style normalized retrieval copies."""
    documents = {
        path.name: Document.from_txt(corpus_id, path.name, path.read_bytes()) for path in paths
    }
    prepared = []
    for existing in load_chunks(paths):
        document = documents[existing.source]
        chunk = TextChunk.from_span(document, existing.start, existing.end)
        if (existing.sha256 != document.content_sha256 or existing.quote != chunk.text):
            raise ValueError("TXT changed during ingest")
        normalized = normalize_persian(chunk.text)
        if normalized.text:
            original = replace(existing, id=chunk.id)
            prepared.append((original, replace(original, quote=normalized.text)))
    if not prepared:
        raise ValueError("no chunks after normalization")
    return prepared


def retrieve_txt(embedder, prepared, questions, top_k):
    originals = {original.id: original for original, _ in prepared}
    normalized = [copy for _, copy in prepared]
    queries = [normalize_persian(question).text for question in questions]
    if any(not question for question in queries):
        raise ValueError("question is empty after normalization")
    for hits in retrieve(embedder, normalized, queries, top_k):
        yield [(originals[chunk.id], score) for chunk, score in hits]
