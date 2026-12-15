"""Competing confirms and ABA during chat generation with bound review fixtures."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Barrier

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from generation import GenerationResult
from knowledge_chat import chat_history, chat_turn
from knowledge_dense import build_dense_index
from knowledge_snapshot import save_dense_snapshot
from knowledge_sparse import build_sparse_index, save_sparse_index
from knowledge_versions import active_versions, move_active, stage_version
from release_review import pinned_release_review


def main():
    import numpy as np

    class Encoder:
        def encode(self, texts, **kwargs):
            return np.ones((len(texts), 384), dtype=np.float32)

    with TemporaryDirectory() as work:
        root = Path(work)
        db = root / "registry.sqlite3"

        def stage(tag):
            txt, dense, sparse = [root / f"{tag}.{suffix}" for suffix in ("txt", "zip", "json")]
            txt.write_text(f"کتابخانه نسخه {tag}", encoding="utf-8")
            index = build_dense_index(Encoder(), "contract", "race-dev", [txt])
            return stage_version(db, root / "store", dense, sparse, revision="contract",
                                 dense_sha=save_dense_snapshot(index, dense),
                                 sparse_sha=save_sparse_index(build_sparse_index(index), sparse))

        a, b, c = [stage(tag) for tag in ("a", "b", "c")]

        def attest(row, op="confirm"):
            policy = sha256(b"isolated test gates").hexdigest()
            keys = ("id", "corpus_id", "membership_sha256", "model_revision", "dense_sha256", "sparse_sha256")
            doc = {"schema": "release-review.v1", "operation": op, "policy_sha256": policy,
                   "gates": {"G1": "PASS", "G2": "PASS"}, "review_reference": "isolated fixture",
                   "target": {key: row[key] for key in keys}}
            data = json.dumps(doc).encode()
            path = root / f'{row["id"]}-{op}.json'
            path.write_bytes(data)
            return pinned_release_review(path, sha256(data).hexdigest(), policy, op)

        move_active(db, a["id"], None, attest(a))
        bad_review = attest(a)
        try:
            move_active(db, b["id"], a["id"], bad_review)
        except ValueError as exc:
            assert "review evidence" in str(exc)
        else:
            raise AssertionError("Mismatched review approved a draft")
        ready = Barrier(2)

        def compete(row):
            review = attest(row)
            ready.wait(timeout=5)
            try:
                move_active(db, row["id"], a["id"], review)
                return "confirmed"
            except ValueError as exc:
                assert "active version conflict" in str(exc)
                return "conflict"

        with ThreadPoolExecutor(2) as pool:
            outcomes = sorted(pool.map(compete, (b, c)))
        assert outcomes == ["confirmed", "conflict"]
        pointer = active_versions(db)[0]["active_id"]
        winner = next(row for row in (b, c) if row["id"] == pointer)

        def interrupt(_question, _hits, _version):
            move_active(db, a["id"], pointer, attest(a, "rollback"), rollback=True)
            move_active(db, pointer, a["id"], attest(winner, "rollback"), rollback=True)
            return GenerationResult("fixture", "contract", "no_evidence", (), "extractive")

        try:
            chat_turn(db, "race-dev", "کتابخانه", interrupt)
        except ValueError as exc:
            assert "changed during generation" in str(exc)
        else:
            raise AssertionError("ABA switch let stale generation into history")
        assert not chat_history(db, "race-dev")
        print(json.dumps({"exit": 0, "race_outcomes": outcomes, "wrong_target_review_rejected": True,
                          "aba_inference_discarded": True, "history_rows": 0,
                          "gate_evidence": "fixture only"}, indent=2))


if __name__ == "__main__":
    main()
