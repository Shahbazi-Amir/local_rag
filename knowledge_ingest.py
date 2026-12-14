"""Source-preserving extraction for R1, with per-file quarantine."""

from dataclasses import dataclass
import csv
from hashlib import sha256
from html.parser import HTMLParser
from io import BytesIO, StringIO
from math import isfinite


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


def _pdf(raw):
    import fitz

    parts, bounds, without_text = [], [], []
    with fitz.open(stream=raw, filetype="pdf") as doc:
        if doc.needs_pass:
            raise ValueError("encrypted PDF")
        for number, page in enumerate(doc, 1):
            count = len(parts)
            # Native content order avoids imposing a left-to-right column sort.
            for x0, y0, x1, y1, text, block, kind in page.get_text("blocks", sort=False):
                if kind != 0 or not text.strip():
                    continue
                bbox = (x0, y0, x1, y1)
                if not all(isfinite(value) for value in bbox) or not (x0 < x1 and y0 < y1):
                    raise ValueError("invalid PDF text block bounds")
                part = f"page:{number}:block:{block + 1}"
                parts.append((part, text))
                bounds.append((part, bbox))
            if len(parts) == count:
                without_text.append(number)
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


def _txt(raw):
    return (("text:1", raw.decode("utf-8")),)


EXTRACTORS = {".txt": _txt, ".html": _html, ".htm": _html, ".csv": _csv,
              ".pdf": _pdf, ".docx": _docx}


def extract_source(path):
    """Keep offsets relative to the extracted part identified by its locator."""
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
            parts, bounds, without_text = _pdf(raw)
        else:
            parts = tuple((locator, text) for locator, text in EXTRACTORS[extension](raw)
                          if text.strip())
            bounds, without_text = (), ()
    except ImportError:
        return QuarantinedSource(path.name, digest, "missing_parser")
    except Exception:
        # A corrupt third-party document must not terminate a mixed batch.
        return QuarantinedSource(path.name, digest, "invalid_document")
    if not parts:
        return QuarantinedSource(path.name, digest, "no_extractable_text")
    revision = "pdf.v2" if extension == ".pdf" else f"{extension[1:]}.v1"
    return ExtractedSource(path.name, digest, revision, parts, bounds, without_text)
