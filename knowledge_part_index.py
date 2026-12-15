"""Connect extracted-part locators to the shared versioned retrieval pipeline."""

from dataclasses import replace
from hashlib import sha256
import json

from knowledge import Document, TextChunk, normalize_persian
from knowledge_dense import build_prepared_index
from knowledge_ingest import extract_source, is_ocr_part, QuarantinedSource
from knowledge_quality import inspect_source
from light_runtime import BATCH_SIZE
from local_rag import Chunk, chunk_spans


def build_part_index(embedder, model_revision, corpus_id, paths, previous=None, *,
                     checkpoint=None, batch_size=BATCH_SIZE, quality_report=None, pdf_tables=False, pdf_ocr_language=None, pdf_order="native", normalization="persian.v1",
                     pdf_ocr_backend=None, quarantine_scans=False, check_cancel=None):
    paths = sorted(paths, key=lambda path: path.name)
    if not corpus_id.strip() or len({path.name for path in paths}) != len(paths):
        raise ValueError("require a corpus identity and unique source names")
    prepared, quarantined = [], []
    for path in paths:
        if check_cancel is not None:
            check_cancel()
        result = extract_source(path, pdf_tables=pdf_tables, pdf_ocr_language=pdf_ocr_language,
                                pdf_order=pdf_order, pdf_ocr_backend=pdf_ocr_backend,
                                quarantine_scans=quarantine_scans)
        if isinstance(result, QuarantinedSource):
            quarantined.append(result)
            continue
        if quarantine_scans:
            pages = set(result.pages_without_text)
            pages.update(int(part.split(":")[1]) for part, _ in result.parts if is_ocr_part(part))
            if pages:
                quarantined.append(QuarantinedSource(result.source, result.source_sha256,
                                                     "ocr_review_required", tuple(sorted(pages))))
        else:
            pages = set()
        quality = inspect_source(result)
        if quality_report is not None:
            quality_report(quality)
        accepted = set(quality.accepted_parts)
        start_count = len(prepared)
        bounds = dict(result.bounds)
        for number, (part, text) in enumerate(result.parts, 1):
            if part not in accepted or (pages and part.startswith("page:")
                                        and int(part.split(":")[1]) in pages):
                continue
            document = Document.from_extracted_part(
                corpus_id, result.source, result.source_sha256, result.extractor, part, text,
            ) if part in bounds else None
            for start, end in chunk_spans(text, 320, 48):
                quote = text[start:end]
                normalized = normalize_persian(quote, normalization).text
                if not normalized:
                    continue
                identity = [corpus_id, result.source, result.source_sha256,
                            result.extractor, part, start, end]
                chunk_id = sha256(json.dumps(identity, ensure_ascii=False).encode()).hexdigest()
                if document is not None:
                    span = TextChunk.from_span(document, start, end)
                    chunk_id, quote = span.id, span.text
                chunk = Chunk(chunk_id, result.source, result.source_sha256, number,
                              start, end, quote, part, result.extractor, bounds.get(part))
                prepared.append((chunk, replace(chunk, quote=normalized)))
        if start_count == len(prepared) and not pages:
            quarantined.append(QuarantinedSource(result.source, result.source_sha256,
                                                 "quality_rejected"))
    return (build_prepared_index(embedder, model_revision, corpus_id, prepared, previous,
                                 checkpoint=checkpoint, batch_size=batch_size,
                                 schema="part-membership.v1", normalization=normalization),
            tuple(quarantined))
