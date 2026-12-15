from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from factory_validation import (check_embedding_limits, has_unconverted_office_math,
                                source_name, verify_private_file, verify_encoder_pins, table_passage_spans)


class FactoryValidationTests(unittest.TestCase):
    def test_original_integrity(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            original = root / 'original.md'
            original.write_bytes(b'original')
            expected = sha256(b'original').hexdigest()
            self.assertEqual(verify_private_file(root, 'original.md', expected), original.resolve())
            original.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'original_sha_mismatch'):
                verify_private_file(root, 'original.md', expected)

    def test_path_escape(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            with self.assertRaisesRegex(ValueError, 'invalid_private_path'):
                verify_private_file(root, '../original.md', '')
            with self.assertRaisesRegex(ValueError, 'invalid_private_path'):
                verify_private_file(root, '/etc/passwd', '')

    def test_duplicate_source_membership(self):
        seen = set()
        self.assertEqual(source_name({'name': 'a/Paper.md', 'archive_name': 'Papers.zip'}, seen),
                         'Papers.zip/a/Paper.md')
        with self.assertRaisesRegex(ValueError, 'duplicate_source_membership'):
            source_name({'name': 'A/paper.MD', 'archive_name': 'papers.ZIP'}, seen)
        self.assertEqual(source_name({'name': 'b/Paper.md', 'archive_name': 'Papers.zip'}, seen),
                         'Papers.zip/b/Paper.md')

    def test_token_limit_and_no_truncation(self):
        calls = []
        def tokenizer(text, **options):
            calls.append((text, options))
            return {'input_ids': list(range(len(text.split()) + 2))}
        model = SimpleNamespace(tokenizer=tokenizer, max_seq_length=5)
        check_embedding_limits(model, ['passage: a b', 'passage: a b'])
        self.assertEqual(len(calls), 1)
        self.assertFalse(calls[0][1]['truncation'])
        with self.assertRaisesRegex(ValueError, 'embedding_block_too_long'):
            check_embedding_limits(model, ['passage: a b c'])

    def test_table_row_spans_preserve_exact_text_and_budget(self):
        def tokenizer(text, **options):
            self.assertFalse(options["truncation"])
            return {"input_ids": list(range(len(text.split()) + 2))}
        model = SimpleNamespace(tokenizer=tokenizer, max_seq_length=16)
        text = "| نمونه | عدد |\n| --- | --- |\n" + "".join(
            f"| ردیف {i} | {100 + i} |\n" for i in range(12))
        spans = table_passage_spans(model, text)
        self.assertGreater(len(spans), 1)
        self.assertEqual("".join(text[a:b] for a, b in spans), text)
        self.assertTrue(all(b == len(text) or text[b-1] == "\n" for a, b in spans))
        self.assertIn("| --- | --- |", text[slice(*spans[0])])
        for a, b in spans:
            check_embedding_limits(model, ["passage: " + text[a:b]])
        with self.assertRaisesRegex(ValueError, "embedding_table_row_too_long"):
            table_passage_spans(model, text + "| " + "واژه " * 25 + "| عدد |\n")
        short = "| نمونه | عدد |\n| --- | --- |\n"
        self.assertEqual(table_passage_spans(model, short), [(0, len(short))])
        with self.assertRaisesRegex(ValueError, "embedding_table_structure_unverified"):
            table_passage_spans(model, "not a table " * 30)

    def test_raw_office_math_not_validated_as_latex(self):
        self.assertTrue(has_unconverted_office_math([{"part": "paragraph:1:office-math:1", "text": "raw"}]))
        self.assertTrue(has_unconverted_office_math([{"part": "line:1", "text": "<m:oMath>raw</m:oMath>"}]))
        self.assertFalse(has_unconverted_office_math([{"part": "line:1", "text": "$$x^2$$"}]))

    def test_missing_tokenizer(self):
        with self.assertRaisesRegex(ValueError, 'index_tokenizer_unavailable'):
            check_embedding_limits(object(), ['passage: x'])

    def test_encoder_pins(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "pinned"
            path.mkdir()
            (path / "weights").write_bytes(b"fixture")
            pins = sha256(b"fixture").hexdigest() + "  weights"
            verify_encoder_pins(path, "pinned", pins)
            with self.assertRaisesRegex(ValueError, "encoder_revision_mismatch"):
                verify_encoder_pins(path, "other", pins)
            (path / "weights").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "encoder_sha_mismatch"):
                verify_encoder_pins(path, "pinned", pins)
            (path / "weights").unlink()
            with self.assertRaisesRegex(ValueError, "encoder_file_missing"):
                verify_encoder_pins(path, "pinned", pins)

    def test_cancellation(self):
        def stop():
            raise RuntimeError('cancelled')
        model = SimpleNamespace(tokenizer=lambda *a, **k: self.fail('unexpected tokenization'),
                                max_seq_length=512)
        with self.assertRaisesRegex(RuntimeError, 'cancelled'):
            check_embedding_limits(model, ['passage: x'], check=stop)


if __name__ == '__main__':
    unittest.main()
