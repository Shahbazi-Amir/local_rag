"""Build the portable source-only loopback snapshot runtime bundle."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    ".env.example", "arvan.py", "arvan_chat.py", "arvan_pilot.py", "pilot_budget.py",
    "docs/reports/execution/2026-12-14_003_API_PREFLIGHT.json",
    "fixtures/m00/garden.txt", "fixtures/m00/library.txt",
    "registry_api.py", "owner_pilot.py", "docs/reports/execution/2026-12-15_073_ARVAN.json", "chat_http.py", "generation.py", "generation_context.py", "table_context.py",
    "ingest_http.py", "ingest_jobs.py", "embedding_checkpoint.py", "knowledge.py",
    "conversion_archive.py", "document_conversion.py", "scientific_conversion.py", "factory_corrections.py", "factory_jobs.py", "factory_http.py",
    "factory_validation.py", "factory_storage.py", "factory_workspace.py", "factory_preview.py", "pdf_digit_audit.py", "factory_assets/factory.css", "factory_assets/factory.js",
    "knowledge_chat.py", "knowledge_dense.py", "knowledge_hybrid.py", "knowledge_rerank.py", "knowledge_ingest.py",
    "knowledge_manifest.py", "knowledge_part_index.py", "knowledge_quality.py",
    "knowledge_registry.py", "knowledge_restore.py", "knowledge_retrieval.py",
    "knowledge_snapshot.py", "knowledge_sparse.py", "knowledge_versions.py",
    "light_runtime.py", "local_artifact.py", "local_rag.py", "release_review.py", "release_trust.py",
    "persian_ocr.py", "tesseract_page.cjs", "ocr-runtime/package.json", "ocr-runtime/package-lock.json",
    "docs/m00/e5-snapshot.sha256", "docs/m00/reranker-snapshot.sha256", "packaging/model-manifest.json", "packaging/smoke_core.py",
    "packaging/core-macos-intel-py311.txt", "packaging/full-macos-intel-py311.txt", "packaging/factory-linux-py311.txt", "packaging/factory-linux-py311.sha256.txt",
    "packaging/q07_capacity.py", "packaging/mac_target_preflight.py", "packaging/smoke_full.py", "packaging/smoke_factory_local.py", "packaging/full-linux-py311.txt", "packaging/full-linux-py311.sha256.txt", "packaging/QUICKSTART_FA.md", "packaging/OWNER_PILOT_FA.md", "packaging/FACTORY_PILOT_FA.md",
)


def write_bundle(output, files):
    checksums = {}
    with ZipFile(output, "x", compression=ZIP_DEFLATED) as archive:
        for path in files:
            raw = (ROOT / path).read_bytes()
            checksums[path] = sha256(raw).hexdigest()
            archive.writestr(ZipInfo(path), raw, compress_type=ZIP_DEFLATED)
        archive.writestr(ZipInfo("SOURCE_SHA256.json"), json.dumps(checksums, sort_keys=True))
    return {"zip_sha256": sha256(output.read_bytes()).hexdigest(),
            "files": len(files), "archive_bytes": output.stat().st_size}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(write_bundle(args.output, FILES), indent=2))


if __name__ == "__main__":
    main()
