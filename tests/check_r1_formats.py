"""Exercise the actual PDF, DOCX, CSV and HTML readers with generated files."""

from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from knowledge_ingest import extract_source, ExtractedSource, QuarantinedSource


def main():
    import fitz
    import docx
    from docx import Document

    with TemporaryDirectory() as work:
        root = Path(work)
        entries = {
            "valid.txt": ("\ufeffکودک\r\nدوم", "text:1", "کودک"),
            "valid.html": ("<head><title>ignore</title></head><p>کتاب <b>اول</b>&amp;دوم</p>"
                           "<script>ignore</script><p>باغ</p>", "block:1", "کتاب اول&دوم"),
            "valid.csv": ('\ufeffنام,شرح\r\nیک,"سطر اول\nسطر دوم"\r\n',
                          "row:2:column:2", "سطر اول\nسطر دوم"),
        }
        for name, (payload, _, _) in entries.items():
            (root / name).write_bytes(payload.encode())
        with fitz.open() as pdf:
            pdf.new_page().insert_text((72, 72), "First page")
            pdf.new_page().insert_text((72, 72), "Second page")
            pdf.save(root / "valid.pdf")
        entries["valid.pdf"] = ("", "page:2:block:1", "Second page")
        doc = Document()
        doc.add_paragraph("یک پاراگراف")
        doc.add_table(rows=1, cols=1).cell(0, 0).text = "سلول فارسی"
        doc.save(root / "valid.docx")
        entries["valid.docx"] = ("", "table:1:row:1:column:1", "سلول فارسی")
        outcomes = {}
        for name, (_, locator, quote) in entries.items():
            path = root / name
            result = extract_source(path)
            assert isinstance(result, ExtractedSource), result
            assert result.source_sha256 == sha256(path.read_bytes()).hexdigest()
            text = dict(result.parts)[locator]
            start = text.index(quote)
            assert text[start:start + len(quote)] == quote
            assert "ignore" not in repr(result.parts)
            outcomes[name] = {"parts": len(result.parts), "locator": locator,
                              "sha256": result.source_sha256, "offset": start}
        for name, raw, expected in (
            ("broken.pdf", b"not a pdf", "invalid_document"),
            ("broken.docx", b"not a zip", "invalid_document"),
            ("broken.csv", b'\"unclosed', "invalid_document"),
            ("broken.txt", b"\xff", "invalid_document"),
            ("unknown.bin", b"bytes", "unsupported_format"),
            ("empty.html", b"<script>hidden</script>", "no_extractable_text"),
        ):
            path = root / name
            path.write_bytes(raw)
            result = extract_source(path)
            assert isinstance(result, QuarantinedSource) and result.reason == expected, result
            outcomes[name] = {"quarantine": result.reason, "sha256": result.source_sha256}
        print(json.dumps({"test_exit": 0, "pymupdf": fitz.VersionBind,
                          "python_docx": docx.__version__, "outcomes": outcomes}, indent=2))


if __name__ == "__main__":
    main()
