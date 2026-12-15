"""Check quarantine, visible QA signals and exact embedding reuse after edits."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from light_runtime import configure_torch, run_experiment
from knowledge_ingest import extract_source
from knowledge_part_index import build_part_index
from knowledge_quality import inspect_source
from knowledge_snapshot import load_dense_snapshot


class Meter:
    def __init__(self, encoder):
        self.encoder = encoder
        self.rows = 0

    def encode(self, texts, **kwargs):
        self.rows += len(texts)
        return self.encoder.encode(texts, **kwargs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--e5", type=Path, required=True)
    parser.add_argument("--pdf", type=Path, required=True)
    parser.add_argument("--previous", type=Path, required=True)
    args = parser.parse_args()
    configure_torch()
    from sentence_transformers import SentenceTransformer

    revision = args.e5.name
    model = SentenceTransformer(str(args.e5.resolve()), device="cpu",
                                local_files_only=True, trust_remote_code=False)
    scanned = inspect_source(extract_source(args.pdf))
    pin = json.loads(args.previous.read_bytes())
    original = load_dense_snapshot(ROOT / ".m00-runtime/r1-023/dense.zip",
                                   revision, pin["artifacts"]["dense.zip"])
    # The PDF already has vectors. QC scans it and rebuilds membership without another model call.
    audited, rejected = build_part_index(None, revision, original.manifest["corpus_id"],
                                         [args.pdf], original)
    assert not rejected
    assert {chunk.id for chunk in audited.chunks} <= {chunk.id for chunk in original.chunks}

    with TemporaryDirectory() as work:
        root = Path(work)
        path, bad, missing = [root / name for name in ("source.html", "bad.html", "gone.csv")]
        keep = "کتابخانهٔ محله فعال است."
        path.write_text(f"<p>{keep}</p><p>سند قدیمی</p>", encoding="utf-8")
        old, _ = build_part_index(model, revision, "revision-demo", [path])
        path.write_text(f"<p>{keep}</p><p>{keep}</p><p>سندی تازه RAG</p>", encoding="utf-8")
        bad.write_text("<p>\ufffd\ue000</p>", encoding="utf-8")
        meter = Meter(model)
        audits = []
        fresh, quarantine = build_part_index(meter, revision, "revision-demo",
                                              [missing, bad, path], old,
                                              quality_report=audits.append)
        reasons = {row.source: row.reason for row in quarantine}
        assert reasons == {"bad.html": "quality_rejected", "gone.csv": "source_unreadable"}
        assert meter.rows == 1 and len(fresh.chunks) == 3
        assert not {c.id for c in old.chunks} & {c.id for c in fresh.chunks}
        assert fresh.chunks[0].quote == fresh.chunks[1].quote == keep
        assert (fresh.vectors[0] == fresh.vectors[1]).all()
        report = next(item for item in audits if item.source == path.name)
        assert len(report.duplicate_parts) == len(report.mixed_direction_parts) == 1
        print(json.dumps({
            "exit": 0, "source_pdf": scanned.source_sha256,
            "pdf_parts_accepted": len(scanned.accepted_parts),
            "pdf_parts_rejected": len(scanned.rejected_parts),
            "pdf_mixed_direction": len(scanned.mixed_direction_parts),
            "pdf_duplicate_pairs": len(scanned.duplicate_parts),
            "pdf_chunks_retained_without_encoding": len(audited.chunks),
            "changed_revision_encoder_rows": meter.rows,
            "changed_revision_embedding_rows_reused": 2,
            "fixture_audit": asdict(report), "fixture_quarantine": reasons,
        }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    raise SystemExit(run_experiment(main))
