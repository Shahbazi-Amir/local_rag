"""Bounded raster preview and exact original preservation."""
from hashlib import sha256
from pathlib import Path
from struct import unpack
from tempfile import TemporaryDirectory
from unittest import TestCase
import pymupdf
from factory_preview import render,MAX_EDGE,MAX_PNG,PNG

class FactoryPDFPreviewTests(TestCase):
    def test_render_two_pages_and_large_geometry(self):
        with TemporaryDirectory() as temp:
            path=Path(temp)/"source.pdf"
            with pymupdf.open() as pdf:
                p=pdf.new_page()
                p.insert_text((50,50),"Native 42 kg")
                p=pdf.new_page(width=8000,height=10000)
                p.draw_rect(pymupdf.Rect(100,100,1000,1000),fill=(0,0,0))
                pdf.save(path)
            before=sha256(path.read_bytes()).hexdigest()
            a,b=render(path,1),render(path,2)
            self.assertNotEqual(a,b)
            for raw in (a,b):
                self.assertTrue(raw.startswith(PNG))
                self.assertLessEqual(len(raw),MAX_PNG)
                width,height=unpack(">II",raw[16:24])
                self.assertGreater(min(width,height),0)
                self.assertLessEqual(max(width,height),MAX_EDGE+1)
            for bad in (0,-1,3,True,10001):
                with self.assertRaisesRegex(ValueError,"pdf_preview_page_unavailable"):
                    render(path,bad)
            self.assertEqual(sha256(path.read_bytes()).hexdigest(),before)
