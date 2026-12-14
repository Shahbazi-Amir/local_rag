from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from knowledge_retrieval import prepare_txt, retrieve_txt


class KnowledgeRetrievalTest(unittest.TestCase):
    def test_normalized_search_returns_original_witness_and_stable_lineage(self):
        with tempfile.TemporaryDirectory() as root:
            txt = Path(root) / "sample.txt"
            raw = "\ufeffكتاب\r\n مؤلف"
            txt.write_bytes(raw.encode())
            prepared = prepare_txt("a", [txt])
            self.assertEqual(prepared, prepare_txt("a", [txt]))
            self.assertNotEqual(prepared[0][0].id, prepare_txt("b", [txt])[0][0].id)
            original, normalized = prepared[0]
            self.assertEqual(normalized.quote, "کتاب")
            self.assertEqual(raw[original.start:original.end], original.quote)
            with patch("knowledge_retrieval.retrieve", return_value=iter([[(normalized, 0.9)]])):
                hit, = next(retrieve_txt(object(), prepared, ["کتاب"], 1))
            self.assertEqual(hit, (original, 0.9))
