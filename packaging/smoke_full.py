"""Exercise the full Intel Mac install with pinned local models and blocked network."""

import argparse
from base64 import b64encode
from contextlib import closing
from gc import collect
from hashlib import file_digest
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep

from smoke_core import ROOT, require_network_denied, verify_sources

from ingest_jobs import IngestJobs
from knowledge_ingest import ExtractedSource, extract_source
from knowledge_versions import move_active, search_active
from light_runtime import BATCH_SIZE, THREADS, configure_torch, run_experiment
from local_rag import answer
from persian_ocr import TesseractPersian


def verify_hash(path, expected):
    with path.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError(f"incorrect SHA-256 for {path.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("e5", "gguf", "ocr-runtime"):
        parser.add_argument(f"--{arg}", type=Path, required=True)
    args = parser.parse_args()
    require_network_denied()
    verify_sources()
    manifest = json.loads((ROOT / "packaging/model-manifest.json").read_bytes())["models"]
    e5 = manifest["e5"]
    assert args.e5.name == e5["revision"]
    for row in (ROOT / e5["files_sha256"]).read_text().splitlines():
        digest, relative = row.split(maxsplit=1)
        verify_hash(args.e5 / relative, digest)
    verify_hash(args.gguf, manifest["qwen"]["sha256"])

    torch = configure_torch()
    from sentence_transformers import SentenceTransformer

    assert torch.get_num_threads() == THREADS and torch.get_num_interop_threads() == 1
    question = "کتابخانهٔ خیالی سرو چه روز و ساعتی باز می‌شود؟"
    with TemporaryDirectory() as work:
        root = Path(work)
        db = root / "registry.sqlite3"
        embedder = SentenceTransformer(str(args.e5.resolve()), local_files_only=True,
                                        trust_remote_code=False, device="cpu")
        jobs = IngestJobs(db, root / "ingest", embedder, e5["revision"])
        corpus = "installation-fixture"
        sources = [{"name": p.name, "base64": b64encode(p.read_bytes()).decode()}
                   for p in sorted((ROOT / "fixtures/m00").glob("*.txt"))]
        job = jobs.start(corpus, sources)
        deadline = monotonic() + 40
        state = jobs.get(job)
        while state["phase"] in ("queued", "indexing", "staging") and monotonic() < deadline:
            sleep(0.1)
            state = jobs.get(job)
        assert state["phase"] == "staged", state["phase"]
        draft = state["result"]["draft"]
        move_active(db, draft["id"], None, lambda *_: "isolated installation fixture")
        version, hits = search_active(db, corpus, question, top_k=3, embedder=embedder,
                                      revision=e5["revision"])
        assert version == draft["id"] and hits[0][0].source == "library.txt"
        del jobs, embedder
        collect()

        from llama_cpp import Llama

        with closing(Llama(model_path=str(args.gguf.resolve()), n_ctx=1024, n_threads=THREADS,
                           n_threads_batch=THREADS, n_batch=BATCH_SIZE, n_gpu_layers=0,
                           seed=0, verbose=False)) as llm:
            generated = answer(llm, question, hits)
        assert generated["status"] == "answered" and generated["citations"][0]["source"] == "library.txt"

        import fitz

        scan = root / "installation-scan.pdf"
        with fitz.open() as vector, fitz.open() as raster:
            page = vector.new_page(width=400, height=280)
            page.insert_htmlbox(fitz.Rect(20, 40, 380, 100),
                                '<p dir="rtl" style="font-size:28px">کتابخانه امروز باز است</p>')
            target = raster.new_page(width=400, height=280)
            target.insert_image(target.rect, pixmap=page.get_pixmap(dpi=200, alpha=False))
            raster.save(scan)
        ocr = TesseractPersian(args.ocr_runtime, manifest["ocr_fas"]["sha256"], dpi=200)
        extracted = extract_source(scan, pdf_ocr_language="fas", pdf_ocr_backend=ocr)
        assert isinstance(extracted, ExtractedSource) and extracted.bounds, extracted
        print(json.dumps({"exit": 0, "network_denied": True, "fresh_venv": sys.prefix != sys.base_prefix,
                          "members": draft["members"], "hybrid_first_source": hits[0][0].source,
                          "gguf_status": generated["status"], "ocr_locators": len(extracted.bounds),
                          "cpu_threads": THREADS, "batch_size": BATCH_SIZE}, indent=2))


if __name__ == "__main__":
    raise SystemExit(run_experiment(main))
