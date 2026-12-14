import unittest

from knowledge import Document, TextChunk, normalize_persian


class KnowledgeTest(unittest.TestCase):
    def test_source_stable_revision_and_corpus_isolated(self):
        a = Document.from_txt("a", "sample.txt", b"first")
        revision = Document.from_txt("a", "sample.txt", b"second")
        b = Document.from_txt("b", "sample.txt", b"first")
        self.assertEqual(a.source_id, revision.source_id)
        self.assertNotEqual(a.content_sha256, revision.content_sha256)
        self.assertNotEqual(a.source_id, b.source_id)
        for doc in (revision, b):
            with self.assertRaises(ValueError):
                a.locate(0, 3).quote(doc)

    def test_chunk_locator_matches_original(self):
        doc = Document.from_txt("a", "sample.txt", "\ufeffكتاب\r\nمؤلف".encode())
        chunk = TextChunk.from_span(doc, 7, len(doc.text))
        self.assertEqual(chunk.text, "مؤلف")
        self.assertEqual(chunk.locator.quote(doc), "مؤلف")
        self.assertEqual(chunk.id, TextChunk.from_span(doc, 7, len(doc.text)).id)

    def test_nb08_context_and_offsets(self):
        raw = "\ufeff  حوزه\u200eهای\u00a0  مؤلف كتاب ۱۲\u00ad "
        normalized = normalize_persian(raw)
        self.assertEqual(normalized.text, "حوزه‌های مؤلف کتاب ۱۲")
        start = normalized.text.index("مؤلف")
        a, b = normalized.original_span(start, start + len("مؤلف"))
        self.assertEqual(raw[a:b], "مؤلف")
        self.assertEqual(normalize_persian(normalized.text).text, normalized.text)
        self.assertEqual(normalize_persian("پس\u200e\u200cانداز").text, "پس‌انداز")

    def test_noncanonical_path_and_bad_spans_rejected(self):
        with self.assertRaises(ValueError):
            Document.from_txt("a", "../sample.txt", b"abc")
        text = normalize_persian("abc")
        with self.assertRaises(ValueError):
            text.original_span(0, 4)
