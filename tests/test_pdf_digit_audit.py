"""Real PDF: corrupt only ToUnicode mapping while preserving rendered glyphs."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import pymupdf
from pdf_digit_audit import audit_pdf,digit_map,font_key


class PDFDigitAuditTests(TestCase):
    def test_font_key_and_known_decimal_map(self):
        self.assertEqual(font_key("ABCDEF+Nimbus Sans-Regular"),"nimbussansregular")
        self.assertEqual(set(digit_map(pymupdf.Font("helv")).values()),set(range(10)))

    def test_incorrect_text_mapping_detected_without_image_change(self):
        with TemporaryDirectory() as temp:
            normal=Path(temp)/"normal.pdf"
            broken=Path(temp)/"broken.pdf"
            font=pymupdf.Font("helv")
            with pymupdf.open() as pdf:
                page=pdf.new_page()
                xref=page.insert_font(fontname="AuditFont",fontbuffer=font.buffer)
                page.insert_text((40,60),"1234567890",fontname="AuditFont")
                pdf.save(normal)
                ref=int(pdf.xref_get_key(xref,"ToUnicode")[1].split()[0])
                # Keep the actual glyph 6, but map its code to text 1.
                header=b"/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n/CIDSystemInfo <</Registry(Adobe)/Ordering(UCS)/Supplement 0>> def\n/CMapName /Adobe-Identity-UCS def\n/CMapType 2 def\n1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n10 beginbfchar\n"
                body=b"".join(f"<{font.has_glyph(cp,fallback=False):04X}> <{(49 if cp==54 else cp):04X}>\n".encode() for cp in range(48,58))
                pdf.update_stream(ref,header+body+b"endbfchar\nendcmap\nCMapName currentdict /CMap defineresource pop\nend\nend\n")
                pdf.save(broken)
            with pymupdf.open(normal) as a,pymupdf.open(broken) as b:
                self.assertEqual(a[0].get_text().strip(),"1234567890")
                self.assertEqual(b[0].get_text().strip(),"1234517890")
                self.assertEqual(a[0].get_pixmap().samples,b[0].get_pixmap().samples)
            good=audit_pdf(normal)["pages"][0]
            bad=audit_pdf(broken)["pages"][0]
            self.assertEqual(good["eligible_decimal_glyphs"],10)
            self.assertFalse(good["disagreements"])
            self.assertEqual(bad["eligible_decimal_glyphs"],10)
            row,=bad["disagreements"]
            self.assertEqual((row["extracted_decimal"],row["embedded_map_decimal"]),(1,6))
            self.assertEqual(row["page"],1)
