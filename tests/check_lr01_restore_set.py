"""Verify two-corpus cold restore, signed authorization and fixture history retention."""

from contextlib import closing
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
from shutil import copytree
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from generation import Claim, GenerationResult
from knowledge_chat import chat_history, chat_turn, prune_inactive_history
from knowledge_dense import build_dense_index
from knowledge_restore import RestoreSource, export_active, restore_active_set, retirement_head, identity_head
from knowledge_snapshot import save_dense_snapshot
from knowledge_sparse import build_sparse_index, save_sparse_index
from knowledge_versions import active_versions, move_active, search_active, stage_version
from release_trust import verified_release_review, verified_restore_source


FIELDS = ("id", "corpus_id", "membership_sha256", "model_revision", "dense_sha256", "sparse_sha256")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def reject(operation, message):
    try:
        operation()
    except (ValueError, FileExistsError) as exc:
        assert message in str(exc), str(exc)
    else:
        raise AssertionError(f"unexpected success (expected {message})")


def fixture_answer(_question, hits, _version):
    chunk = hits[0][0]
    return GenerationResult("local", "fixture", "answered", (Claim(chunk.quote, (chunk,)),), "extractive")


def main():
    import numpy as np

    class FixtureEncoder:
        def encode(self, texts, **_):
            return np.ones((len(texts), 384), dtype=np.float32)

    with TemporaryDirectory() as work:
        root = Path(work)
        db = root / "source.sqlite3"
        key = root / "fixture-reviewer"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
        signers = root / "fixture-signers"
        signers.write_text('reviewer namespaces="local-rag-release-v1" '
                           + key.with_suffix(".pub").read_text())
        policy = sha256(b"disposable restore fixture").hexdigest()

        def review(draft):
            document = root / f"{draft['id']}.json"
            document.write_text(json.dumps({
                "schema": "release-review.v1", "operation": "confirm", "policy_sha256": policy,
                "gates": {"G1": "PASS", "G2": "PASS"}, "review_reference": "isolated restore fixture",
                "reviewer_principal": "reviewer", "target": {field: draft[field] for field in FIELDS},
            }))
            subprocess.run(["ssh-keygen", "-Y", "sign", "-f", str(key), "-n", "local-rag-release-v1",
                            str(document)], check=True, capture_output=True)
            return verified_release_review(document, document.with_suffix(".json.sig"), signers,
                                           review_sha=digest(document), signer_policy_sha=digest(signers),
                                           principal="reviewer", release_policy_sha=policy, operation="confirm")

        def prepare(tag, corpus, filename, text):
            directory = root / tag
            directory.mkdir()
            source = directory / filename
            source.write_text(text, encoding="utf-8")
            dense = build_dense_index(FixtureEncoder(), "fixture-restore-v1", corpus, [source])
            d, s = directory / "dense.zip", directory / "sparse.json"
            pins = {"revision": dense.model_revision, "dense_sha": save_dense_snapshot(dense, d),
                    "sparse_sha": save_sparse_index(build_sparse_index(dense), s)}
            draft = stage_version(db, root / "store", d, s, **pins)
            return draft, (d, s, pins), dense.chunks[0].sha256

        a1, retired_files, retired_hash = prepare("a1", "A", "obsolete.txt", "بایگانی کبود قدیمی")
        a2, _, _ = prepare("a2", "A", "current.txt", "کتابخانه امروز باز است")
        b, _, _ = prepare("b", "B", "current.txt", "موزه فردا باز است")
        a1_review, a2_review, b_review = map(review, (a1, a2, b))
        move_active(db, a1["id"], None, a1_review)
        move_active(db, b["id"], None, b_review)
        chat_turn(db, "A", "بایگانی", fixture_answer)
        chat_turn(db, "B", "موزه", fixture_answer)
        stale_path = root / "stale"
        stale_sha = export_active(db, "A", stale_path)
        move_active(db, a2["id"], a1["id"], a2_review, retire_source_hashes=[retired_hash])
        assert not chat_history(db, "A")
        chat_turn(db, "A", "کتابخانه", fixture_answer)
        with closing(sqlite3.connect(db)) as conn:
            cutoff, = conn.execute("SELECT MAX(seq) FROM chat_history_v1").fetchone()
        assert prune_inactive_history(db, "A", cutoff) == 1
        assert prune_inactive_history(db, "A", cutoff) == 1  # dry run leaves the candidate
        assert prune_inactive_history(db, "A", cutoff, dry_run=False) == 1
        assert prune_inactive_history(db, "A", cutoff) == 0
        assert [x["version_id"] for x in chat_history(db, "A")] == [a2["id"]]
        assert [x["version_id"] for x in chat_history(db, "B")] == [b["id"]]

        a_export, b_export = root / "export-A", root / "export-B"
        head_a, head_b = retirement_head(db, "A"), retirement_head(db, "B")
        a_spec = RestoreSource(a_export, export_active(db, "A", a_export), head_a, a2_review, identity_head(db, "A"))
        b_spec = RestoreSource(b_export, export_active(db, "B", b_export), head_b, b_review, identity_head(db, "B"))
        stale = RestoreSource(stale_path, stale_sha, head_a, a1_review, identity_head(db, "A"))
        destination = root / "restored"
        reject(lambda: restore_active_set([b_spec, stale], destination), "trusted current state")
        assert not destination.exists()
        reject(lambda: restore_active_set([a_spec, replace(b_spec, review=a2_review)], destination),
               "review evidence required")
        assert not destination.exists()
        broken = root / "broken"
        copytree(b_export, broken)
        with (broken / "dense.zip").open("ab") as stream:
            stream.write(b"tamper")
        reject(lambda: restore_active_set([a_spec, replace(b_spec, bundle=broken)], destination),
               "SHA-256 mismatch")
        assert not destination.exists()

        # The restore authority is separate from the release authority, and
        # binds the exact active version plus the three independently pinned heads.
        restore_key = root / "fixture-restore-authority"
        subprocess.run(["ssh-keygen","-q","-t","ed25519","-N","","-f",str(restore_key)],check=True)
        restore_signers = root / "fixture-restore-signers"
        restore_signers.write_text('custodian namespaces="local-rag-restore-v1" '
                                   + restore_key.with_suffix(".pub").read_text())
        restore_policy = sha256(b"disposable signed restore authorization").hexdigest()
        def authorize(spec, corpus, active, tag):
            auth = root / (tag + ".json")
            auth.write_text(json.dumps({"schema":"active-restore-authorization.v1",
                "policy_sha256":restore_policy,"reviewer_principal":"custodian",
                "corpus_id":corpus,"active_id":active,"manifest_sha256":spec.manifest_sha,
                "retirement_sha256":spec.latest_retirement_sha,"identity_sha256":spec.latest_identity_sha}))
            subprocess.run(["ssh-keygen","-Y","sign","-f",str(restore_key),"-n","local-rag-restore-v1",
                            str(auth)],check=True,capture_output=True)
            params=dict(authorization_sha=digest(auth),signer_policy_sha=digest(restore_signers),
                        principal="custodian",restore_policy_sha=restore_policy,review=spec.review)
            sig=auth.with_suffix(".json.sig")
            reject(lambda:verified_restore_source(spec.bundle,auth,sig,restore_signers,
                   **{**params,"authorization_sha":"0"*64}),"SHA-256 mismatch")
            reject(lambda:verified_restore_source(spec.bundle,auth,sig,restore_signers,
                   **{**params,"restore_policy_sha":"0"*64}),"invalid signed restore")
            return verified_restore_source(spec.bundle,auth,sig,restore_signers,**params)
        signed_a=authorize(a_spec,"A",a2["id"],"auth-a")
        signed_b=authorize(b_spec,"B",b["id"],"auth-b")
        wrong=authorize(a_spec,"A",a1["id"],"wrong-target")
        reject(lambda:restore_active_set([wrong,signed_b],destination),"differs from signed authorization")
        assert not destination.exists()
        restored = restore_active_set([signed_a, signed_b], destination)
        with closing(sqlite3.connect(restored)) as conn:
            evidence=conn.execute("SELECT evidence FROM knowledge_events_v1").fetchall()
            assert len(evidence)==2 and all("restore-authorization-sha256=" in e[0] for e in evidence)
        assert active_versions(restored) == [{"corpus_id": "A", "active_id": a2["id"]},
                                             {"corpus_id": "B", "active_id": b["id"]}]
        assert search_active(restored, "A", "کتابخانه")[1] and search_active(restored, "B", "موزه")[1]
        assert not search_active(restored, "A", "بایگانی")[1]
        assert not search_active(restored, "B", "کتابخانه")[1]
        assert retirement_head(restored, "A") == head_a and retirement_head(restored, "B") == head_b
        assert not chat_history(restored, "A") and not chat_history(restored, "B")
        d, s, pins = retired_files
        restaged = stage_version(restored, destination / "artifacts", d, s, **pins)
        reject(lambda: move_active(restored, restaged["id"], a2["id"], a1_review), "retired source")
        reject(lambda: restore_active_set([a_spec, b_spec], destination), "restored")
        print(json.dumps({"exit": 0, "restored_corpora": active_versions(restored),
                          "stale_manifest_rejected": True, "wrong_signed_review_rejected": True, "separate_restore_authority": True,
                          "wrong_restore_target_rejected": True, "restore_authority_pins_recorded": True,
                          "no_registry_on_partial_failure": True, "retry_on_same_path": True,
                          "restored_store_accepts_staging": True, "retirement_survives_restore": True,
                          "fixture_inactive_rows_pruned": 1, "active_and_other_corpus_history_preserved": True,
                          "backup_scope": "active only"}, indent=2))


if __name__ == "__main__":
    main()
