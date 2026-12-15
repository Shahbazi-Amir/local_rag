from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import numpy as np

from knowledge import normalize_persian
from knowledge_dense import DenseIndex
from knowledge_manifest import manifest_for_prepared
from knowledge_snapshot import save_dense_snapshot, load_dense_snapshot
from local_rag import Chunk


class FactorySnapshotTests(TestCase):
    def index(self, chunk):
        prepared = [(chunk, replace(chunk, quote=normalize_persian(chunk.quote, "persian.v2").text))]
        manifest = manifest_for_prepared("fixture", prepared, "part-membership.v1", "persian.v2")
        return DenseIndex("fixture-encoder", manifest, (chunk,), np.ones((1, 384), dtype=np.float32))

    def test_native_pdf_locator_and_corrected_markdown(self):
        for version in (1, 2, 3, 4):
            native = Chunk("c", "paper.pdf", "a" * 64, 1, 0, 3, "42\n",
                           "page:1:block:1", f"df-native.v{version}:pdf.v4:tables=1:ocr=none",
                           (10., 20., 50., 30.))
            derived = replace(native, part="page:1:table:1:derived-markdown")
            reviewed = replace(native, part="line:1:review:1", part_bbox=None)
            with TemporaryDirectory() as temp:
                for i, chunk in enumerate((native, derived, reviewed)):
                    path = Path(temp) / f"{i}.zip"
                    digest = save_dense_snapshot(self.index(chunk), path)
                    self.assertEqual(load_dense_snapshot(path, "fixture-encoder", digest).chunks, (chunk,))
                with self.assertRaisesRegex(ValueError, "invalid PDF snapshot bounds"):
                    save_dense_snapshot(self.index(replace(native, part_bbox=None)), Path(temp) / "missing.zip")
                with self.assertRaisesRegex(ValueError, "unexpected snapshot bounds"):
                    save_dense_snapshot(self.index(replace(reviewed, part_bbox=native.part_bbox)), Path(temp) / "wrong.zip")
