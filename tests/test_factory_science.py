"""Real small PDF/DOCX fixtures; no model, external service, or personal corpus."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import pymupdf
from docx import Document
from docx.oxml import parse_xml

from document_conversion import convert_document
from factory_validation import has_unconverted_office_math
from scientific_conversion import office_math_latex

NS = 'http://schemas.openxmlformats.org/officeDocument/2006/math'


def source(path):
    return {"name": path.name, "sha256": sha256(path.read_bytes()).hexdigest()}


class ScientificFactoryTests(TestCase):
    def test_pdf_table_and_explicit_superscript_preserve_locators(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "table.pdf"
            rows = [["Item", "Value", "Unit"], ["Mass", "42", "kg"], ["Rate", "1.25", ""]]
            with pymupdf.open() as pdf:
                page = pdf.new_page(width=500, height=420)
                for x in (45, 170, 295, 420):
                    page.draw_line((x, 65), (x, 155))
                for y in (65, 95, 125, 155):
                    page.draw_line((45, y), (420, y))
                for i, row in enumerate(rows):
                    for j, text in enumerate(row):
                        if text:
                            page.insert_text((55 + j * 125, 85 + i * 30), text, fontsize=12)
                page.insert_htmlbox(pymupdf.Rect(45, 180, 400, 240), "<p>E = mc<sup>2</sup></p>")
                pdf.save(path)
            markdown, sidecar = convert_document(path, source(path))
            self.assertEqual(sidecar["status"], "review_required")
            table, = [b for b in sidecar["blocks"] if b["type"] == "table"]
            self.assertEqual([[v.strip() for v in row] for row in table["rows"]], rows)
            self.assertEqual(len(table["cells"]), 9)
            self.assertTrue(all(c["bbox"] and c["part"].startswith("page:1:table:") for c in table["cells"]))
            self.assertTrue(table["suppressed_text_blocks"])
            self.assertEqual(markdown.count("1.25"), 1)
            formula, = [b for b in sidecar["blocks"] if b["type"] == "formula"]
            self.assertEqual(formula["text"], "$$E = mc^{2}$$")
            self.assertEqual(formula["native_text"].strip(), "E = mc2")
            self.assertIsNone(formula["original_range"])
            self.assertEqual(formula["page"], 1)
            self.assertTrue(formula["bbox"] and formula["source_spans"])
            self.assertIn("pdf_formula_candidate_requires_review", sidecar["warnings"])

    def test_real_docx_formula_and_unsupported_structure(self):
        fraction = f'<m:oMath xmlns:m="{NS}"><m:f><m:num><m:sSup><m:e><m:r><m:t>x</m:t></m:r></m:e><m:sup><m:r><m:t>2</m:t></m:r></m:sup></m:sSup></m:num><m:den><m:r><m:t>2</m:t></m:r></m:den></m:f></m:oMath>'
        unsupported = f'<m:oMath xmlns:m="{NS}"><m:nary><m:e><m:r><m:t>x</m:t></m:r></m:e></m:nary></m:oMath>'
        self.assertIsNone(office_math_latex(unsupported))
        with TemporaryDirectory() as temp:
            path = Path(temp) / "math.docx"
            doc = Document()
            doc.add_paragraph("متن فارسی با عدد ۱۲۳")
            doc.add_paragraph()._p.append(parse_xml(fraction))
            doc.save(path)
            markdown, sidecar = convert_document(path, source(path))
            self.assertIn(r"$$\frac{{x}^{2}}{2}$$", markdown)
            self.assertIn("متن فارسی با عدد ۱۲۳", markdown)
            self.assertIn("office_math_transcribed_review_required", sidecar["warnings"])
            self.assertNotIn("office_math_requires_review", sidecar["warnings"])
            self.assertEqual(sidecar["status"], "review_required")
            self.assertFalse(has_unconverted_office_math(sidecar["blocks"]))
            formula, = [b for b in sidecar["blocks"] if b["type"] == "formula"]
            self.assertIsNone(formula["original_range"])
            self.assertIn("oMath", formula["native_text"])
            doc.add_paragraph()._p.append(parse_xml(unsupported))
            doc.save(path)
            _, sidecar = convert_document(path, source(path))
            self.assertIn("office_math_requires_review", sidecar["warnings"])
            self.assertTrue(has_unconverted_office_math(sidecar["blocks"]))

    def test_unknown_math_style_not_silently_transcribed(self):
        self.assertIsNone(office_math_latex(f'<m:oMath xmlns:m="{NS}"><m:f><m:fPr><m:type m:val="noBar"/></m:fPr><m:num><m:r><m:t>1</m:t></m:r></m:num><m:den><m:r><m:t>2</m:t></m:r></m:den></m:f></m:oMath>'))
