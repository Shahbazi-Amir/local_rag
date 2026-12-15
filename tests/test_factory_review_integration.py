"""Small model-free regressions; run in the actual Local RAG checkout."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from document_conversion import convert_document
from factory_jobs import FactoryJobs, digest, write_json
from knowledge_ingest import ExtractedSource


class FactoryReviewIntegrationTests(TestCase):
    def test_markdown_is_preserved(self):
        with TemporaryDirectory() as temp:
            original = Path(temp) / 'source.md'
            raw = '# فرمول\n\n$$x^2$$\n\n| عدد | واحد |\n| --- | --- |\n| ۱۲ | kg |\n'.encode()
            original.write_bytes(raw)
            result, sidecar = convert_document(original, {'name': original.name, 'sha256': sha256(raw).hexdigest()})
            self.assertEqual(result.encode(), raw)
            self.assertEqual([x['type'] for x in sidecar['blocks']], ['heading', 'formula', 'table'])
            self.assertEqual(sidecar['blocks'][2]['rows'][1], ['۱۲', 'kg'])

    def test_pdf_table_from_no_text_page_is_quarantined(self):
        with TemporaryDirectory() as temp:
            original = Path(temp) / 'source.pdf'
            original.write_bytes(b'fixture')
            h = digest(original)
            source = ExtractedSource('source.pdf', h, 'pdf.fixture', (
                ('page:1:block:1', 'native text'),
                ('page:2:table:1:row:1:column:1', 'untrusted 99'),
            ), pages_without_text=(2,))
            with patch('document_conversion.extract_source', return_value=source):
                md, sidecar = convert_document(original, {'name': original.name, 'sha256': h})
            self.assertNotIn('untrusted', md)
            self.assertIn('ocr_review_required', sidecar['warnings'])
            self.assertEqual(sidecar['status'], 'review_required')

    def test_review_checks_original_and_rejects_raw_math(self):
        with TemporaryDirectory() as temp:
            root = Path(temp) / 'factory'
            service = FactoryJobs(root, Path(temp) / 'registry.sqlite3')
            original = root / 'original.docx'
            original.write_bytes(b'fixture')
            ident = 'a' * 64
            folder = root / 'docs' / ident
            folder.mkdir()
            source = {'name': original.name, 'sha256': digest(original)}
            md = folder / '0.md'
            md.write_text('<m:oMath>raw</m:oMath>', encoding='utf-8')
            write_json(folder / '0.json', {'source': source, 'blocks': [{'part': 'paragraph:1:office-math:1', 'text': md.read_text()}],
                       'warnings': ['office_math_requires_review'], 'markdown_sha256': digest(md)})
            write_json(folder / 'doc.json', {'source': source, 'stored': original.name, 'revision': 0,
                       'sidecar_sha256': digest(folder / '0.json'), 'status': 'review_required', 'approved': None})
            with self.assertRaisesRegex(ValueError, 'office_math_correction_required'):
                service.review(ident, 0, reviewer='fixture', note='checked', approve=True)
            revised = service.review(ident, 0, edited='$$x^2$$', reviewer='fixture', note='corrected')
            self.assertEqual(revised['revision'], 1)
            result = service.review(ident, 1, reviewer='fixture', note='checked against source', approve=True)
            self.assertEqual(result['status'], 'approved')
            original.write_bytes(b'tampered')
            with self.assertRaisesRegex(ValueError, 'original_sha_mismatch'):
                service.get_document(ident)
