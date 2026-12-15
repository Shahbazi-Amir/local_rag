"""Verify Dense snapshots across processes using the local E5 snapshot."""

import argparse
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from light_runtime import configure_torch, run_experiment
from knowledge_dense import build_dense_index
from knowledge_snapshot import load_dense_snapshot, save_dense_snapshot


QUESTIONS = ["مهلت ثبت نام چقدر است؟", "کتابخانه چه روزی باز است؟"]


def search(index, model, revision):
    return [[{"chunk": asdict(chunk), "score": score} for chunk, score in hits]
            for hits in index.search(model, revision, QUESTIONS, 3)]


def expect_error(error, operation, message=None):
    try:
        operation()
    except error as exc:
        if message is not None:
            assert message in str(exc), str(exc)
    else:
        raise AssertionError(f"expected {error.__name__}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--e5", type=Path, required=True)
    parser.add_argument("--read", type=Path)
    parser.add_argument("--sha256")
    args = parser.parse_args()
    import numpy as np
    configure_torch()
    from sentence_transformers import SentenceTransformer

    revision = args.e5.name
    model = SentenceTransformer(str(args.e5.resolve()), device="cpu",
                                local_files_only=True, trust_remote_code=False)
    if args.read:
        loaded = load_dense_snapshot(args.read, revision, args.sha256)
        print(json.dumps(search(loaded, model, revision), ensure_ascii=False))
        return

    with TemporaryDirectory() as directory:
        root = Path(directory)
        keep, edit, removed, added = [root / f"{name}.txt"
                                     for name in ("keep", "edit", "removed", "added")]
        for path, content in (
            (keep, "کتابخانه روز شنبه باز است."),
            (edit, "مهلت ثبت نام ده روز است."),
            (removed, "بایگانی قدیمی بسته شد."),
            (added, "نشریه هر ماه منتشر می‌شود."),
        ):
            path.write_text(content, encoding="utf-8")
        old = build_dense_index(model, revision, "dev-snapshot", [keep, edit, removed])
        first = root / "first.zip"
        digest = save_dense_snapshot(old, first)
        assert sha256(first.read_bytes()).hexdigest() == digest
        child = subprocess.run([sys.executable, "-B", __file__, "--e5", str(args.e5),
                                "--read", str(first), "--sha256", digest],
                               check=True, stdout=subprocess.PIPE, text=True)
        assert json.loads(child.stdout) == search(old, model, revision)
        expect_error(FileExistsError, lambda: save_dense_snapshot(old, first))
        restored = load_dense_snapshot(first, revision, digest)
        assert restored.manifest == old.manifest
        np.testing.assert_array_equal(restored.vectors, old.vectors)

        # Transform a restored index and compare against an uninterrupted update.
        edit.write_text("مهلت ثبت نام بیست روز است.", encoding="utf-8")
        paths = [keep, edit, added]
        updated = build_dense_index(model, revision, "dev-snapshot", paths, restored)
        uninterrupted = build_dense_index(model, revision, "dev-snapshot", paths, old)
        assert updated.manifest == uninterrupted.manifest
        assert search(updated, model, revision) == search(uninterrupted, model, revision)
        second = root / "second.zip"
        second_sha = save_dense_snapshot(updated, second)
        loaded_update = load_dense_snapshot(second, revision, second_sha)
        np.testing.assert_array_equal(loaded_update.vectors, updated.vectors)
        assert search(loaded_update, model, revision) == search(updated, model, revision)
        assert sha256(first.read_bytes()).hexdigest() == digest

        expect_error(ValueError, lambda: load_dense_snapshot(first, "wrong", digest),
                     "revision mismatch")
        incomplete = root / "incomplete.zip"
        incomplete.write_bytes(first.read_bytes()[:64])
        expect_error(ValueError, lambda: load_dense_snapshot(incomplete, revision, digest),
                     "snapshot SHA-256 mismatch")
        with ZipFile(first) as archive:
            metadata = json.loads(archive.read("metadata.json"))
            vector_bytes = archive.read("vectors.npy")
        changed = root / "changed.zip"
        output = bytearray(vector_bytes)
        output[-1] ^= 1
        with ZipFile(changed, "w") as archive:
            archive.writestr("metadata.json", json.dumps(metadata))
            archive.writestr("vectors.npy", output)
        changed_sha = sha256(changed.read_bytes()).hexdigest()
        expect_error(ValueError, lambda: load_dense_snapshot(changed, revision, changed_sha),
                     "vector SHA-256 mismatch")
        metadata["chunks"].reverse()
        with ZipFile(changed, "w") as archive:
            archive.writestr("metadata.json", json.dumps(metadata))
            archive.writestr("vectors.npy", vector_bytes)
        changed_sha = sha256(changed.read_bytes()).hexdigest()
        expect_error(ValueError, lambda: load_dense_snapshot(changed, revision, changed_sha),
                     "ordered membership")
        print(json.dumps({
            "schema": "dense-snapshot.v1",
            "model_revision": revision,
            "snapshot_sha256": [digest, second_sha],
            "membership_sha256": [old.manifest["version_sha256"],
                                  updated.manifest["version_sha256"]],
            "independent_process_exit": child.returncode,
            "queries_exactly_preserved": len(QUESTIONS),
            "updated_queries_exactly_preserved": len(QUESTIONS),
            "negative_checks": ["existing_snapshot", "revision", "truncation",
                                "vector_digest", "chunk_order"],
        }, indent=2))


if __name__ == "__main__":
    raise SystemExit(run_experiment(main))
