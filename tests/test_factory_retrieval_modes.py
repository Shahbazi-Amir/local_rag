"""Strict local retrieval dispatch, no fallback, bounded query tokenizer."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from factory_jobs import FactoryJobs
from factory_validation import check_query_limits
from knowledge_dense import build_prepared_index
from knowledge_sparse import build_sparse_index, save_sparse_index
from knowledge_snapshot import save_dense_snapshot
from knowledge_versions import stage_version, move_active
from knowledge import normalize_persian
from local_rag import Chunk


class Encoder:
    max_seq_length = 8

    def __init__(self):
        self.calls = []

    def tokenizer(self, text, **opts):
        assert opts["truncation"] is False
        return {"input_ids": list(range(len(text.split()) + 2))}

    def encode(self, inputs, **opts):
        self.calls.extend(inputs)
        v = np.zeros((len(inputs), 384), dtype=np.float32)
        v[:, 0] = 1
        return v


class RetrievalModeTests(TestCase):
    def test_explicit_mode_and_no_fallback(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            model = Encoder()
            chunks = [Chunk("a", "sample.txt", "a" * 64, 1, 0, 3, "جرم"),
                      Chunk("b", "other.txt", "b" * 64, 1, 0, 3, "نور")]
            prepared = [(c, replace(c, quote=normalize_persian(c.quote).text)) for c in chunks]
            dense = build_prepared_index(model, "fixture", "physics", prepared)
            d, s = root / "dense.zip", root / "sparse.json"
            a, b = save_dense_snapshot(dense, d), save_sparse_index(build_sparse_index(dense), s)
            db = root / "registry.sqlite3"
            draft = stage_version(db, root / "store", d, s, revision="fixture", dense_sha=a, sparse_sha=b)
            move_active(db, draft["id"], None, lambda *_: "fixture")
            loads = []
            service = FactoryJobs(root / "factory", db, e5=root / "fixture",
                                  loader=lambda: (loads.append(True) or model))
            try:
                model.calls.clear()
                ident, hits = service.search_evidence("physics", "جرم")
                self.assertEqual(ident, draft["id"])
                self.assertEqual([c.id for c, _ in hits], ["a"])
                self.assertFalse(loads or model.calls)
                for mode in ("dense", "hybrid"):
                    ident, hits = service.search_evidence("physics", "جرم", mode, 1)
                    self.assertEqual(ident, draft["id"])
                    self.assertEqual(len(hits), 1)
                    self.assertEqual(hits[0][0], chunks[0])
                self.assertEqual(loads, [True])
                self.assertEqual(model.calls, ["query: جرم", "query: جرم"])
                with self.assertRaisesRegex(ValueError, "embedding_query_too_long"):
                    service.search_evidence("physics", "جرم " * 20, "dense")
                with self.assertRaisesRegex(ValueError, "invalid_retrieval_mode"):
                    service.search_evidence("physics", "جرم", "automatic")
                with self.assertRaisesRegex(ValueError, "invalid_retrieval_limit"):
                    service.search_evidence("physics", "جرم", "sparse", True)
                with self.assertRaisesRegex(ValueError, "invalid_question"):
                    service.search_evidence("physics", "\u200f", "dense")
                self.assertEqual(len(model.calls), 2)
                with patch.object(service, "worker", SimpleNamespace(is_alive=lambda: True)):
                    with self.assertRaisesRegex(ValueError, "factory_busy"):
                        service.search_evidence("physics", "جرم", "hybrid")
                    self.assertEqual(service.search_evidence("physics", "جرم")[0], ident)
                service.e5 = root / "wrong"
                with self.assertRaisesRegex(ValueError, "encoder_revision_mismatch"):
                    service.search_evidence("physics", "جرم", "dense")
                service.e5 = None
                with self.assertRaisesRegex(ValueError, "index_model_unconfigured"):
                    service.search_evidence("physics", "جرم", "hybrid")
                self.assertEqual(len(model.calls), 2)
            finally:
                service.close()

    def test_query_guard_normalization_and_missing_tokenizer(self):
        model = Encoder()
        check_query_limits(model, "كتاب", "persian.v2")
        with self.assertRaisesRegex(ValueError, "index_tokenizer_unavailable"):
            check_query_limits(object(), "کتاب", "persian.v2")
