"""Bounded public-model cloud smoke, not a relevance benchmark or owner acceptance."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import resource
import sys
from tempfile import TemporaryDirectory
from time import monotonic

from factory_jobs import FactoryJobs
from factory_validation import verify_encoder_pins
from knowledge_versions import active_versions, move_active, search_active

ROOT = Path(__file__).resolve().parents[1]
MODEL = json.loads((ROOT / "packaging/model-manifest.json").read_text())["models"]["e5"]
PINS = (ROOT / MODEL["files_sha256"]).read_text()


def download(target):
    from huggingface_hub import HfApi, snapshot_download
    files = [line.split(maxsplit=1)[1] for line in PINS.splitlines() if line.strip()]
    info = HfApi().model_info(MODEL["repository"], revision=MODEL["revision"],
                              files_metadata=True, token=False)
    assert info.sha == MODEL["revision"]
    assert info.card_data and info.card_data.license == "mit", "model license not verified"
    sizes = {item.rfilename: item.size for item in info.siblings if item.rfilename in files}
    assert set(sizes) == set(files)
    assert all(type(size) is int and size >= 0 for size in sizes.values())
    assert sum(sizes.values()) <= 600 * 1024**2
    path = target / MODEL["revision"]
    snapshot_download(MODEL["repository"], revision=MODEL["revision"], token=False,
                      allow_patterns=files, local_dir=path, max_workers=2)
    verify_encoder_pins(path, MODEL["revision"], PINS)
    print(json.dumps({"revision": MODEL["revision"], "files": len(files), "download_bytes": sum(sizes.values())}))


def run(target, receipt):
    model = target / MODEL["revision"]
    verify_encoder_pins(model, MODEL["revision"], PINS)
    begin = monotonic()
    with TemporaryDirectory() as temp:
        base = Path(temp)
        db = base / "registry.sqlite3"
        service = FactoryJobs(base / "factory", db, e5=model)
        try:
            service.create_corpus("fixture", "public synthetic")
            job = service.new_upload("fixture")
            for name, text in [("mass.md", "جرم آزمایش خیالی ۱۲ کیلوگرم است.\n"),
                               ("garden.md", "باغ خیالی در فصل بهار شکوفه می‌دهد.\n")]:
                raw = text.encode()
                service.upload(job["id"], name, len(raw), BytesIO(raw))
            service.start_conversion(job["id"])
            service.worker.join(timeout=45)
            conversion = service.get(job["id"])
            assert conversion["phase"] == "converted", conversion
            assert not db.exists() and service.embedder is None
            docs = service.documents()
            assert len(docs) == 2
            for doc in docs:
                service.review(doc["id"], doc["revision"], reviewer="CI fixture",
                               note="Synthetic fixture only", approve=True)
            index_start = monotonic()
            index = service.build("fixture", "replace", [d["id"] for d in docs], None)
            service.worker.join(timeout=120)
            index = service.get(index["id"])
            assert index["phase"] == "staged", index
            assert service.embedder is not None
            assert active_versions(db) == []
            stage_seconds = monotonic() - index_start
            draft = index["draft"]
            service.activation_guard(draft["id"], None, False)
            move_active(db, draft["id"], None, lambda *_: "CI synthetic fixture")
            query_start = monotonic()
            question = "جرم آزمایش خیالی چند کیلوگرم است؟"
            version, sparse = search_active(db, "fixture", question, top_k=2)
            hybrid_version, hybrid = search_active(db, "fixture", question, top_k=2,
                                                   embedder=service.embedder, revision=MODEL["revision"])
            assert version == hybrid_version == draft["id"]
            assert sparse and sparse[0][0].source == "mass.md"
            assert hybrid and hybrid[0][0].source == "mass.md"
            result = {"scope": "public synthetic two-document smoke; no generator",
                      "model": MODEL["repository"], "revision": MODEL["revision"],
                      "verified_files": len(PINS.splitlines()), "members": draft["members"],
                      "dimensions": service.embedder.get_sentence_embedding_dimension(),
                      "token_limit": service.embedder.max_seq_length,
                      "stage_seconds": stage_seconds, "query_seconds": monotonic()-query_start,
                      "elapsed_seconds": monotonic()-begin,
                      "peak_rss_kib_linux": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                      "sparse_first": sparse[0][0].source, "hybrid_first": hybrid[0][0].source}
            assert result["dimensions"] == 384
            receipt.parent.mkdir(parents=True, exist_ok=True)
            receipt.write_text(json.dumps(result, indent=2))
            print(json.dumps(result))
            print("PASS: real pinned E5 Factory conversion -> review -> index -> confirm -> sparse/hybrid evidence")
        finally:
            service.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["download", "run"])
    parser.add_argument("--target", type=Path, required=True)
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args()
    if args.action == "download":
        download(args.target)
    else:
        run(args.target, args.receipt)
