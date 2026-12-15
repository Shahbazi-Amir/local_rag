"""Audit structured PDF lineage on a pinned Persian engineering document."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from light_runtime import configure_torch, run_experiment
from knowledge import Document, TextChunk
from knowledge_ingest import extract_source, ExtractedSource
from knowledge_part_index import build_part_index
from knowledge_snapshot import load_dense_snapshot, save_dense_snapshot
from knowledge_sparse import build_sparse_index, load_sparse_index, save_sparse_index


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", type=Path, required=True)
    parser.add_argument("--e5", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    import fitz
    configure_torch()
    from sentence_transformers import SentenceTransformer

    start = perf_counter()
    source = extract_source(args.pdf)
    assert isinstance(source, ExtractedSource) and source.extractor == "pdf.v2"
    assert sha256(args.pdf.read_bytes()).hexdigest() == source.source_sha256
    parts, bounds = dict(source.parts), dict(source.bounds)
    assert len(parts) == len(bounds) == len(source.parts)
    assert len({part.split(":")[1] for part in parts}) > 1
    persian = sum(bool(re.search(r"[\u0600-\u06ff]", text)) for text in parts.values())
    assert persian
    revision = args.e5.name
    model = SentenceTransformer(str(args.e5.resolve()), device="cpu",
                                local_files_only=True, trust_remote_code=False)
    args.output.mkdir()
    ledger = args.output / "embedding.sqlite3"
    dense, quarantined = build_part_index(model, revision, "finance-roadmap-pdf-dev",
                                         [args.pdf], checkpoint=ledger)
    assert not quarantined
    for chunk in dense.chunks:
        doc = Document.from_extracted_part(dense.manifest["corpus_id"], chunk.source,
                                           chunk.sha256, chunk.extractor, chunk.part,
                                           parts[chunk.part])
        span = TextChunk.from_span(doc, chunk.start, chunk.end)
        assert span.id == chunk.id and span.locator.quote(doc) == chunk.quote
        assert span.locator.part == chunk.part and chunk.part_bbox == bounds[chunk.part]
    dense_path, sparse_path = args.output / "dense.zip", args.output / "sparse.json"
    dense_digest = save_dense_snapshot(dense, dense_path)
    sparse_digest = save_sparse_index(build_sparse_index(dense), sparse_path)
    restored = load_dense_snapshot(dense_path, revision, dense_digest)
    sparse = load_sparse_index(restored, sparse_path, sparse_digest)
    assert restored.chunks == sparse.chunks == dense.chunks
    legacy_receipt = json.loads((ROOT / "docs/reports/execution/"
                                 "2026-12-14_022_R1_OFFICE_INDEX.json").read_bytes())
    legacy = load_dense_snapshot(ROOT / ".m00-runtime/r1-022/dense.zip",
                                 legacy_receipt["revision"], legacy_receipt["artifacts"]["dense.zip"])
    assert any(chunk.extractor == "pdf.v1" and chunk.part_bbox is None for chunk in legacy.chunks)
    print(json.dumps({
        "exit": 0, "source_sha256": source.source_sha256, "extractor": source.extractor,
        "pymupdf": fitz.VersionBind, "text_pages": len({p.split(":")[1] for p in parts}),
        "pages_without_text": source.pages_without_text,
        "text_blocks": len(parts), "blocks_with_arabic_script": persian,
        "validated_chunk_locators": len(dense.chunks),
        "legacy_snapshot_read": True, "membership_sha256": dense.manifest["version_sha256"],
        "encoder_revision": revision, "elapsed_seconds": round(perf_counter() - start, 3),
        "artifacts": {"dense.zip": dense_digest, "sparse.json": sparse_digest,
                      ledger.name: sha256(ledger.read_bytes()).hexdigest()},
    }, indent=2))


if __name__ == "__main__":
    raise SystemExit(run_experiment(main))
