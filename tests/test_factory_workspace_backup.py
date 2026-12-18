"""Private full-workspace recovery: real conversion, model-free embeddings/generation."""
from contextlib import closing
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

import numpy as np

from factory_jobs import FactoryJobs
from factory_workspace import backup_factory, restore_factory, AUTH_SCHEMA, NAMESPACE, MANIFEST
from generation import Claim, GenerationResult
from knowledge_chat import chat_turn, chat_history
from knowledge_restore import identity_head, retirement_head
from knowledge_versions import active_dense_index, move_active, retirement_preview, search_active
from owner_pilot import own_workspace

ROOT = Path(__file__).resolve().parents[1]
REVIEW = lambda *_: "disposable technical fixture, not owner approval"


class Encoder:
    max_seq_length = 512
    def tokenizer(self, text, **kwargs):
        return {"input_ids": list(range(len(text.split()) + 2))}
    def encode(self, inputs, **kwargs):
        result = np.zeros((len(inputs), 384), dtype=np.float32)
        result[:, 0] = 1
        return result


def generate(_question, hits, _version):
    chunk = hits[0][0]
    return GenerationResult("fixture", "fixture", "answered", (Claim(chunk.quote, (chunk,)),), "extractive")


def workspace(root):
    root.mkdir()
    (root / "factory-pilot.json").write_text(json.dumps({"schema": "local-rag-factory-pilot.v1"}))
    return FactoryJobs(root / "factory", root / "registry.sqlite3", root / "fixture", loader=Encoder)


def upload(service, corpus, names):
    job = service.new_upload(corpus)
    for name in names:
        raw = (ROOT / "packaging" / name).read_bytes()
        service.upload(job["id"], name, len(raw), BytesIO(raw))
    service.start_conversion(job["id"])
    service.worker.join(timeout=60)
    job = service.get(job["id"])
    if job["phase"] != "converted":
        raise AssertionError(job)
    docs = {}
    for value in job["documents"]:
        doc, _, _ = service.get_document(value)
        service.review(value, doc["revision"], reviewer="test fixture", note="review path only", approve=True)
        docs[doc["source"]["name"]] = value
    return docs


def activate(service, corpus, mode, ids, expected, *, retire=False):
    job = service.build(corpus, mode, ids, expected)
    service.worker.join(timeout=60)
    job = service.get(job["id"])
    if job["phase"] != "staged":
        raise AssertionError(job)
    version = job["draft"]["id"]
    service.activation_guard(version, expected, False)
    pin = retirement_preview(service.db, version, expected)["sha256"] if retire else None
    move_active(service.db, version, expected, REVIEW, retire_removed_pin=pin)
    return version


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


class FactoryWorkspaceBackupTests(TestCase):
    def authority(self, root, receipt, tag):
        if not (root / "key").exists():
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(root / "key")], check=True)
            (root / "signers").write_text("fixture " + (root / "key.pub").read_text())
        doc = root / (tag + ".json")
        policy = "1" * 64
        doc.write_text(json.dumps({"schema": AUTH_SCHEMA, "reviewer_principal": "fixture",
                                   "policy_sha256": policy, "manifest_sha256": receipt["manifest_sha256"],
                                   "states_sha256": receipt["states_sha256"]}))
        subprocess.run(["ssh-keygen", "-Y", "sign", "-f", str(root / "key"), "-n", NAMESPACE, str(doc)],
                       check=True, capture_output=True)
        return (doc, doc.with_suffix(".json.sig"), root / "signers"), {
            "authorization_sha": digest(doc), "signer_policy_sha": digest(root / "signers"),
            "principal": "fixture", "restore_policy_sha": policy}

    def backup(self, source, dest):
        return backup_factory(source, dest)

    def test_full_private_recovery_and_fresh_current_authority(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            source, old, latest, restored = (root / n for n in ("source", "old", "latest", "restored"))
            service = workspace(source)
            service.create_corpus("lab", "مجموعهٔ اول")
            service.create_corpus("other", "مجموعهٔ دوم")
            names = ("QUICKSTART_FA.md", "REVIEWER_FA.md")
            docs = upload(service, "lab", names)
            first = activate(service, "lab", "replace", list(docs.values()), None)
            old_chunk = next(c for c in active_dense_index(service.db, "lab").chunks if c.source == names[0])
            chat_turn(service.db, "lab", "snapshot", generate)
            other_docs = upload(service, "other", [names[0]])
            other = activate(service, "other", "replace", list(other_docs.values()), None)
            service.close()
            old_receipt = self.backup(source, old)
            old_auth, old_pins = self.authority(root, old_receipt, "old-auth")

            service = FactoryJobs(source / "factory", source / "registry.sqlite3", source / "fixture", loader=Encoder)
            second = activate(service, "lab", "remove", [docs[names[0]]], first, retire=True)
            current = chat_turn(service.db, "lab", "داوری", generate)
            chunk = search_active(service.db, "lab", "داوری")[1][0][0]
            witness = service.witness_detail("lab", second, chunk.id)
            jobs, documents = service.recent(), service.documents()
            history = chat_history(service.db, "lab")
            heads = {c: (identity_head(service.db, c), retirement_head(service.db, c)) for c in ("lab", "other")}
            service.close()
            source_sha = digest(service.db)
            latest_receipt = self.backup(source, latest)
            self.assertEqual(source_sha, digest(service.db))
            auth, pins = self.authority(root, latest_receipt, "latest-auth")
            self.assertNotEqual(old_receipt["states_sha256"], latest_receipt["states_sha256"])
            with self.assertRaisesRegex(ValueError, "currently authorized"):
                restore_factory(old, restored, *auth, **pins)
            with self.assertRaisesRegex(ValueError, "review SHA-256 mismatch"):
                restore_factory(old, restored, *old_auth, **pins)
            with self.assertRaisesRegex(ValueError, "signature not trusted"):
                restore_factory(latest, restored, auth[0], old_auth[1], auth[2], **pins)
            self.assertFalse(restored.exists())
            manifest = json.loads((latest / MANIFEST).read_bytes())
            altered = latest / "factory" / "docs" / docs[names[1]] / "0.md"
            raw = altered.read_bytes()
            altered.write_bytes(raw + b"bad")
            with self.assertRaisesRegex(ValueError, "metadata mismatch"):
                restore_factory(latest, restored, *auth, **pins)
            self.assertFalse(restored.exists())
            altered.write_bytes(bytes([raw[0] ^ 1]) + raw[1:])
            with self.assertRaisesRegex(ValueError, "file digest mismatch"):
                restore_factory(latest, restored, *auth, **pins)
            self.assertFalse(restored.exists())
            altered.write_bytes(raw)
            (latest / "unexpected.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "unexpected workspace file"):
                restore_factory(latest, restored, *auth, **pins)
            (latest / "unexpected.json").unlink()
            with self.assertRaisesRegex(ValueError, "signer policy SHA-256 mismatch"):
                restore_factory(latest, restored, *auth, **{**pins, "signer_policy_sha": "0"*64})
            restore_factory(latest, restored, *auth, **pins)
            self.assertEqual((restored / "factory/artifacts/.registry-owner").read_text(),
                             str(restored.resolve() / "registry.sqlite3"))
            copy = FactoryJobs(restored / "factory", restored / "registry.sqlite3", restored / "fixture", loader=Encoder)
            try:
                self.assertEqual(copy.recent(), jobs)
                self.assertEqual(copy.documents(), documents)
                self.assertEqual(chat_history(copy.db, "lab"), history)
                self.assertEqual(history, [json.loads(json.dumps(current))])
                self.assertEqual(copy.witness_detail("lab", second, chunk.id), witness)
                for c in ("lab", "other"):
                    self.assertEqual((identity_head(copy.db, c), retirement_head(copy.db, c)), heads[c])
                self.assertEqual(search_active(copy.db, "other", "snapshot")[0], other)
                self.assertEqual(search_active(copy.db, "lab", "داوری")[0], second)
                self.assertNotIn(old_chunk.sha256, {c.sha256 for c in active_dense_index(copy.db, "lab").chunks})
                with self.assertRaises(LookupError):
                    copy.witness_detail("lab", first, old_chunk.id)
                copy.activation_guard(first, second, True)
                with self.assertRaisesRegex(ValueError, "retired source"):
                    move_active(copy.db, first, second, REVIEW, rollback=True)
                # History is retained but the prior version is not exposed as active chat.
                with closing(sqlite3.connect(copy.db)) as db:
                    self.assertEqual(db.execute("SELECT COUNT(*) FROM chat_history_v1 WHERE corpus='lab'").fetchone()[0], 2)
                    self.assertEqual(db.execute("SELECT COUNT(*) FROM knowledge_events_v1").fetchone()[0], 3)
                for doc in documents:
                    self.assertEqual(copy.get_document(doc["id"])[0], doc)
                for path, ref in manifest["files"].items():
                    if path not in ("registry.sqlite3", "factory/embedding.sqlite3"):
                        self.assertEqual(digest(restored / ("factory-pilot.json" if path == "backup-factory-marker.json" else path)), ref["sha256"])
                # New staged revision on the rebound store does not touch the old registry.
                doc = docs[names[1]]
                current_doc, _, md = copy.get_document(doc)
                new = copy.review(doc, current_doc["revision"],
                                  edited=md.read_text() + "\n\nنسخهٔ بازیابی شده.\n",
                                  reviewer="fixture", note="fixture revision")
                copy.review(doc, new["revision"], reviewer="fixture", note="fixture", approve=True)
                third = activate(copy, "lab", "replace", [doc], second)
                self.assertNotEqual(second, third)
                copy.activation_guard(second, third, True)
                move_active(copy.db, second, third, REVIEW, rollback=True)
                self.assertEqual(chat_history(copy.db, "lab"), history)
                self.assertEqual(digest(service.db), source_sha)
            finally:
                copy.close()
            with self.assertRaises(FileExistsError):
                restore_factory(latest, restored, *auth, **pins)

    def test_cli_lock_secret_and_symlink_rejected(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            source = root / "source"
            service = workspace(source)
            service.create_corpus("empty", "empty")
            service.close()
            dest = root / "backup"
            cmd = [sys.executable, "-B", str(ROOT / "owner_pilot.py"), "backup-factory",
                   "--workspace", str(source), "--destination", str(dest)]
            with own_workspace(source):
                process = subprocess.run(cmd, capture_output=True, text=True)
                self.assertNotEqual(process.returncode, 0)
                self.assertIn("already in use", process.stderr)
            secret = source / ".env"
            secret.write_text("test-only")
            with self.assertRaisesRegex(ValueError, "unexpected workspace file"):
                self.backup(source, dest)
            secret.unlink()
            (source / "factory/corpora/link.json").symlink_to(root / "absent")
            with self.assertRaisesRegex(ValueError, "unsafe workspace file"):
                self.backup(source, dest)
            (source / "factory/corpora/link.json").unlink()
            from os import link
            link(source / "factory/corpora/empty.json", source / "factory/corpora/alias.json")
            with self.assertRaisesRegex(ValueError, "unsafe workspace file"):
                self.backup(source, dest)
            (source / "factory/corpora/alias.json").unlink()
            receipt = json.loads(subprocess.check_output(cmd))
            self.assertFalse((dest / "factory-pilot.json").exists())
            auth, pins = self.authority(root, receipt, "auth")
            target = root / "destination"
            restore_cmd = [sys.executable, "-B", str(ROOT / "owner_pilot.py"), "restore-factory",
                           "--backup", str(dest), "--destination", str(target),
                           "--authorization", str(auth[0]), "--signature", str(auth[1]),
                           "--allowed-signers", str(auth[2])]
            for key, value in pins.items():
                restore_cmd.extend(["--" + key.replace("_", "-"), value])
            subprocess.run(restore_cmd, check=True, capture_output=True)
            self.assertEqual((target / "factory/corpora/empty.json").read_bytes(),
                             (source / "factory/corpora/empty.json").read_bytes())

    def test_committed_wal_and_zip_originals_are_preserved(self):
        from zipfile import ZipFile
        with TemporaryDirectory() as work:
            root = Path(work)
            source, backup, target = root / "source", root / "backup", root / "target"
            service = workspace(source)
            service.create_corpus("lab", "lab")
            data = BytesIO()
            with ZipFile(data, "w") as archive:
                archive.write(ROOT / "packaging/QUICKSTART_FA.md", "nested/original.md")
            raw = data.getvalue()
            job = service.new_upload("lab")
            service.upload(job["id"], "docs.zip", len(raw), BytesIO(raw))
            service.start_conversion(job["id"])
            service.worker.join(timeout=60)
            job = service.get(job["id"])
            self.assertEqual(job["phase"], "converted", job)
            doc = service.get_document(job["documents"][0])[0]
            receiving = service.new_upload("lab")
            payload = b"pending input"
            service.upload(receiving["id"], "pending.txt", len(payload), BytesIO(payload))
            service.close()
            # A committed WAL can be present without an active Factory worker.
            with closing(sqlite3.connect(service.db)) as db:
                db.execute("PRAGMA journal_mode=WAL")
                db.execute("CREATE TABLE fixture_wal (value TEXT)")
                db.execute("INSERT INTO fixture_wal VALUES ('committed')")
                db.commit()
                self.assertGreater((source / "registry.sqlite3-wal").stat().st_size, 0)
                receipt = self.backup(source, backup)
                self.assertFalse((backup / "registry.sqlite3-wal").exists())
            auth, pins = self.authority(root, receipt, "auth")
            restore_factory(backup, target, *auth, **pins)
            with closing(sqlite3.connect(target / "registry.sqlite3")) as db:
                self.assertEqual(db.execute("SELECT value FROM fixture_wal").fetchall(), [("committed",)])
            reopened = FactoryJobs(target / "factory", target / "registry.sqlite3")
            try:
                self.assertEqual(reopened.get(receiving["id"])["phase"], "receiving")
                self.assertEqual(reopened.get_document(doc["id"])[0], doc)
                self.assertEqual((reopened.root / doc["stored"]).read_bytes(),
                                 (ROOT / "packaging/QUICKSTART_FA.md").read_bytes())
            finally:
                reopened.close()
