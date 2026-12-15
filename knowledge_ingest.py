"""Source-preserving extraction for R1, with per-file quarantine."""

from dataclasses import dataclass
import csv
from hashlib import sha256
from html.parser import HTMLParser
from io import BytesIO, StringIO
from math import isfinite
from subprocess import SubprocessError

from light_runtime import SESSION, ResourceStop


@dataclass(frozen=True)
class ExtractedSource:
    source: str
    source_sha256: str
    extractor: str
    parts: tuple[tuple[str, str], ...]
    bounds: tuple[tuple[str, tuple[float, float, float, float]], ...] = ()
    pages_without_text: tuple[int, ...] = ()


@dataclass(frozen=True)
class QuarantinedSource:
    source: str
    source_sha256: str | None
    reason: str
    pages: tuple[int, ...] = ()


def is_ocr_part(part):
    return bool(part and part.startswith("page:") and ":ocr-block:" in part)


class VisibleHTML(HTMLParser):
    BLOCKS = frozenset("article aside br div footer h1 h2 h3 h4 h5 h6 header li main p section td th tr".split())
    HIDDEN = frozenset(("script", "style", "template", "head"))

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = []
        self.pending = []
        self.parts = []

    def boundary(self):
        text = "".join(self.pending).strip()
        if text:
            self.parts.append((f"block:{len(self.parts) + 1}", text))
        self.pending.clear()

    def handle_starttag(self, tag, attrs):
        if tag in self.HIDDEN:
            self.hidden.append(tag)
        elif not self.hidden and tag in self.BLOCKS:
            self.boundary()

    def handle_endtag(self, tag):
        if self.hidden:
            if tag == self.hidden[-1]:
                self.hidden.pop()
        elif tag in self.BLOCKS:
            self.boundary()

    def handle_data(self, data):
        if not self.hidden:
            self.pending.append(data)


def _html(raw):
    parser = VisibleHTML()
    parser.feed(raw.decode("utf-8-sig"))
    parser.close()
    parser.boundary()
    return tuple(parser.parts)


def _csv(raw):
    stream = StringIO(raw.decode("utf-8-sig"), newline="")
    return tuple((f"row:{row_number}:column:{column}", value)
                 for row_number, row in enumerate(csv.reader(stream, strict=True), 1)
                 for column, value in enumerate(row, 1))


def _rtl_two_columns(blocks, split):
    """Read each band right column first, with spanning blocks as separators."""
    text_blocks = [block for block in blocks if block[6] == 0 and block[4].strip()]
    ordered = []
    left, right = [], []
    for block in sorted(text_blocks, key=lambda b: (b[1], -b[0], b[5])):
        if block[0] < split < block[2]:
            ordered.extend(right)
            ordered.extend(left)
            left, right = [], []
            ordered.append(block)
        elif block[0] >= split:
            right.append(block)
        else:
            left.append(block)
    return ordered + right + left


def _pdf(raw, tables=False, ocr_language=None, order="native", ocr_backend=None, page_progress=None,
         keep_empty_cells=False):
    import fitz

    parts, bounds, without_text = [], [], []
    with fitz.open(stream=raw, filetype="pdf") as doc:
        if doc.needs_pass:
            raise ValueError("encrypted PDF")
        for number, page in enumerate(doc, 1):
            if page_progress:
                page_progress(number - 1, len(doc))
            count = len(parts)
            # Native content order avoids imposing a left-to-right column sort.
            blocks = page.get_text("blocks", sort=False)
            prefix = "block"
            if ocr_language and not any(b[6] == 0 and b[4].strip() for b in blocks):
                try:
                    if ocr_backend is None:
                        with SESSION.work():
                            textpage = page.get_textpage_ocr(language=ocr_language, dpi=300, full=True)
                            blocks = page.get_text("blocks", textpage=textpage, sort=False)
                    else:
                        blocks = ocr_backend(page, ocr_language, order)
                except ResourceStop:
                    raise
                except (OSError, RuntimeError, SubprocessError, ValueError) as exc:
                    raise OCRUnavailable from exc
                prefix = "ocr-block"
            if order == "rtl-two-columns" and (prefix == "block" or ocr_backend is None):
                blocks = _rtl_two_columns(blocks, page.rect.width / 2)
            for x0, y0, x1, y1, text, block, kind in blocks:
                if kind != 0 or not text.strip():
                    continue
                bbox = (x0, y0, x1, y1)
                if not all(isfinite(value) for value in bbox) or not (x0 < x1 and y0 < y1):
                    raise ValueError("invalid PDF text block bounds")
                part = f"page:{number}:{prefix}:{block + 1}"
                parts.append((part, text))
                bounds.append((part, bbox))
            if len(parts) == count:
                without_text.append(number)
            if tables and prefix == "block":
                for t, table in enumerate(page.find_tables().tables, 1):
                    for r, row in enumerate(table.rows, 1):
                        for c, bbox in enumerate(row.cells, 1):
                            if bbox is None:
                                continue
                            # The table detector supplies geometry; native textbox
                            # extraction preserves RTL runs better than visual-order cells.
                            x0, y0, x1, y1 = bbox
                            if not all(isfinite(value) for value in bbox) or not (x0 < x1 and y0 < y1):
                                continue
                            text = page.get_textbox(fitz.Rect(bbox))
                            if not text.strip() and not keep_empty_cells:
                                continue
                            part = f"page:{number}:table:{t}:row:{r}:column:{c}"
                            parts.append((part, text))
                            bounds.append((part, tuple(bbox)))
        if page_progress:
            page_progress(len(doc), len(doc))
    return tuple(parts), tuple(bounds), tuple(without_text)


def _docx(raw):
    from docx import Document

    doc = Document(BytesIO(raw))
    paragraphs = tuple((f"paragraph:{i}", p.text) for i, p in enumerate(doc.paragraphs, 1))
    cells = tuple((f"table:{t}:row:{r}:column:{c}", cell.text)
                  for t, table in enumerate(doc.tables, 1)
                  for r, row in enumerate(table.rows, 1)
                  for c, cell in enumerate(row.cells, 1))
    return paragraphs + cells


def _docx_structured(raw):
    from docx import Document
    from docx.text.paragraph import Paragraph
    from lxml.etree import tostring

    doc = Document(BytesIO(raw))
    parts = []
    paragraphs, tables = 0, 0
    for item in doc.iter_inner_content():
        if isinstance(item, Paragraph):
            paragraphs += 1
            part = f"paragraph:{paragraphs}"
            style = item.style.name if item.style else ""
            if style.startswith("Heading ") and style[-1:] in "123456":
                part += f":heading:{style[-1]}"
            parts.append((part, item.text))
            for i, formula in enumerate(item._p.xpath(".//m:oMath"), 1):
                parts.append((f"paragraph:{paragraphs}:office-math:{i}", tostring(formula, encoding="unicode")))
        else:
            tables += 1
            parts.extend((f"table:{tables}:row:{r}:column:{c}", cell.text)
                         for r, row in enumerate(item.rows, 1) for c, cell in enumerate(row.cells, 1))
    return tuple(parts)


def _txt(raw):
    return (("text:1", raw.decode("utf-8")),)


EXTRACTORS = {".txt": _txt, ".html": _html, ".htm": _html, ".csv": _csv,
              ".pdf": _pdf, ".docx": _docx}


class OCRUnavailable(RuntimeError):
    """The configured OCR backend or language data could not be used."""


def extract_source(path, *, pdf_tables=False, pdf_ocr_language=None, pdf_order="native",
                   pdf_ocr_backend=None, quarantine_scans=False, page_progress=None, docx_structure=False,
                   pdf_keep_empty_cells=False):
    """Keep offsets relative to the extracted part identified by its locator."""
    if pdf_order not in ("native", "rtl-two-columns"):
        raise ValueError("unsupported PDF reading order")
    try:
        raw = path.read_bytes()
    except OSError:
        return QuarantinedSource(path.name, None, "source_unreadable")
    digest = sha256(raw).hexdigest()
    extension = path.suffix.casefold()
    if extension not in EXTRACTORS:
        return QuarantinedSource(path.name, digest, "unsupported_format")
    try:
        if extension == ".pdf":
            parts, bounds, without_text = _pdf(raw, pdf_tables, pdf_ocr_language, pdf_order, pdf_ocr_backend,
                                                page_progress, pdf_keep_empty_cells)
        else:
            extractor = _docx_structured if docx_structure and extension == ".docx" else EXTRACTORS[extension]
            parts = tuple((locator, text) for locator, text in extractor(raw)
                          if text.strip() or (docx_structure and extension == ".docx" and ":column:" in locator))
            bounds, without_text = (), ()
    except ResourceStop:
        raise
    except OCRUnavailable:
        return QuarantinedSource(path.name, digest, "ocr_unavailable")
    except ImportError:
        return QuarantinedSource(path.name, digest, "missing_parser")
    except Exception:
        # A corrupt third-party document must not terminate a mixed batch.
        return QuarantinedSource(path.name, digest, "invalid_document")
    if not parts:
        if quarantine_scans and without_text:
            return QuarantinedSource(path.name, digest, "ocr_review_required", without_text)
        return QuarantinedSource(path.name, digest, "no_extractable_text")
    revision = "pdf.v2" if extension == ".pdf" else f"{extension[1:]}.v1"
    if extension == ".pdf" and (pdf_tables or pdf_ocr_language or pdf_order != "native"):
        revision = f"pdf.v{4 if pdf_tables else 3}:tables={int(pdf_tables)}:ocr={pdf_ocr_language or 'none'}"
    if extension == ".pdf" and pdf_order != "native":
        revision += f":order={pdf_order}"
    if extension == ".pdf" and pdf_ocr_language and pdf_ocr_backend is not None:
        revision += f":backend={pdf_ocr_backend.revision}"
    return ExtractedSource(path.name, digest, revision, parts, bounds, without_text)
