"""Verify PDF page and DOCX table locators through the production part index."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from light_runtime import configure_torch, run_experiment
from knowledge_hybrid import HybridIndex
from knowledge_ingest import extract_source
from knowledge_part_index import build_part_index
from knowledge_snapshot import load_dense_snapshot, save_dense_snapshot
from knowledge_sparse import build_sparse_index, load_sparse_index, save_sparse_index


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--e5", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    import fitz
    from docx import Document
    configure_torch()
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(str(args.e5.resolve()), device="cpu",
                                local_files_only=True, trust_remote_code=False)
    args.output.mkdir()
    with TemporaryDirectory() as work:
        source_dir = Path(work)
        pdf, docx = source_dir / "handbook.pdf", source_dir / "فهرست.docx"
        with fitz.open() as doc:
            doc.new_page().insert_text((72, 72), "First page: public catalog")
            doc.new_page().insert_text((72, 72), "Octopus archive is open on Friday.")
            doc.save(pdf)
        doc = Document()
        doc.add_paragraph("کتابخانهٔ محله")
        doc.add_table(rows=1, cols=1).cell(0, 0).text = "مرمت نسخهٔ خطی چهارشنبه آغاز می‌شود."
        doc.save(docx)
        revision = args.e5.name
        db = args.output / "embedding.sqlite3"
        dense, rejects = build_part_index(model, revision, "office-dev", [pdf, docx], checkpoint=db)
        assert not rejects and len(dense.chunks) == 4
        raw = {p.name: extract_source(p) for p in (pdf, docx)}
        for chunk in dense.chunks:
            source = raw[chunk.source]
            assert source.source_sha256 == chunk.sha256
            assert dict(source.parts)[chunk.part][chunk.start:chunk.end] == chunk.quote
        dense_path, sparse_path = args.output / "dense.zip", args.output / "sparse.json"
        dense_sha = save_dense_snapshot(dense, dense_path)
        sparse_sha = save_sparse_index(build_sparse_index(dense), sparse_path)
        restored = load_dense_snapshot(dense_path, revision, dense_sha)
        sparse = load_sparse_index(restored, sparse_path, sparse_sha)
        hybrid = HybridIndex(restored, sparse)
        results = []
        for query, source, part in (
            ("Octopus archive Friday", pdf.name, "page:2:block:1"),
            ("مرمت نسخهٔ خطی چه روزی آغاز می‌شود؟", docx.name, "table:1:row:1:column:1"),
        ):
            hits = hybrid.search(model, revision, query, 4, candidate_k=4)
            first = hits[0][0]
            assert (first.source, first.part) == (source, part)
            results.append({"source": first.source, "part": first.part, "quote": first.quote,
                            "chunk_id": first.id, "offset": [first.start, first.end]})
        assert restored.chunks == dense.chunks
        print(json.dumps({"exit": 0, "revision": revision, "parts_verified": len(dense.chunks),
                          "hybrid_top1_checks": results, "manifest": restored.manifest,
                          "artifacts": {"dense.zip": dense_sha, "sparse.json": sparse_sha,
                                        db.name: sha256(db.read_bytes()).hexdigest()}},
                         ensure_ascii=False, indent=2))


if __name__ == "__main__":
    raise SystemExit(run_experiment(main))
