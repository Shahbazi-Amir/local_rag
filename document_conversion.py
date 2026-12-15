"""Deterministic document conversion. This module has no model or index dependency."""

from hashlib import sha256
from pathlib import Path
import re
from zipfile import ZipFile

from conversion_archive import ArchiveLimits, _validate
from knowledge_ingest import ExtractedSource, VisibleHTML, _csv, extract_source
from knowledge_quality import inspect_source
from scientific_conversion import (office_math_latex, reconcile_pdf_tables, pdf_superscript_candidates,
                                   has_unmapped_glyphs, pdf_layout_candidates, split_cross_column_blocks)

SCHEMA = "document-conversion.v1"
PARSER = "df-native.v4"
CELL = re.compile(r"(?:(page:\d+):)?(?:(table:\d+):)?row:(\d+):column:(\d+)$")
FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
DIVIDER = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$")


def markdown_blocks(text):
    lines = text.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    i = 0
    while i < len(lines):
        start = i
        line = lines[i].strip()
        i += 1
        if not line:
            continue
        fence = FENCE.match(line)
        cells = None
        if fence or line.startswith(("$$", r"\[")):
            kind = "code" if fence else "formula"
            mark = fence[1] if fence else ("$$" if line.startswith("$$") else r"\]")
            same_line = not fence and (line.count("$$") >= 2 or (mark == r"\]" and line.endswith(mark)))
            if not same_line:
                while i < len(lines):
                    end = lines[i].strip()
                    i += 1
                    if (fence and re.fullmatch(re.escape(mark[0]) + r"{" + str(len(mark)) + r",}", end)
                            or not fence and end.endswith(mark)):
                        break
        elif line.startswith("#") and re.match(r"^#{1,6}\s", line):
            kind = "heading"
        elif i < len(lines) and DIVIDER.fullmatch(lines[i]):
            kind = "table"
            i += 1
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                i += 1
            cells = [[value.strip() for value in re.split(r"(?<!\\)\|", row.strip().strip("|"))]
                     for j, row in enumerate(lines[start:i]) if j != 1]
        else:
            kind = "paragraph"
            while i < len(lines) and lines[i].strip() and not (
                FENCE.match(lines[i]) or lines[i].lstrip().startswith(("#", "$$", r"\["))
                or (i + 1 < len(lines) and DIVIDER.fullmatch(lines[i + 1]))
            ):
                i += 1
        lo, hi = offsets[start], offsets[i]
        row = {"type": kind, "text": text[lo:hi], "part": f"line:{start + 1}",
               "original_range": [lo, hi], "markdown_range": [lo, hi]}
        if cells:
            row["rows"] = cells
        yield row


def table_markdown(rows):
    def line(row):
        cells = [str(x).replace("\\", "\\\\").replace("|", "\\|").replace("\r", "").replace("\n", "<br>")
                 for x in row]
        return "| " + " | ".join(cells) + " |"
    return "\n".join([line(rows[0]), line(["---"] * len(rows[0])), *(line(row) for row in rows[1:])])


def base_row(kind, text, part, bounds=None):
    page = re.match(r"page:(\d+):", part)
    return {"type": kind, "text": text, "part": part, "page": int(page[1]) if page else None,
            "bbox": bounds, "original_range": [0, len(text)]}


class StructuredHTML(VisibleHTML):
    """The existing visible-text policy, with headings and table structure."""

    def __init__(self):
        super().__init__()
        self.heading = None
        self.tables = 0
        self.row = self.column = 0
        self.cell = None
        self.warnings = set()

    def handle_starttag(self, tag, attrs):
        visible = not self.hidden
        super().handle_starttag(tag, attrs)
        if not visible or self.hidden:
            return
        if re.fullmatch(r"h[1-6]", tag):
            self.heading = int(tag[1])
        if tag in ("math", "img", "svg"):
            self.warnings.add("embedded_visual_or_math_requires_review")
        if tag == "table":
            self.tables += 1
            self.row = 0
        elif tag == "tr":
            self.row += 1
            self.column = 0
        elif tag in ("td", "th"):
            self.column += 1
            self.cell = f"table:{self.tables}:row:{self.row}:column:{self.column}"
            if any(name in ("rowspan", "colspan") for name, _ in attrs):
                self.warnings.add("merged_table_cells_require_review")

    def handle_endtag(self, tag):
        super().handle_endtag(tag)
        if re.fullmatch(r"h[1-6]", tag):
            self.heading = None
        if tag in ("td", "th"):
            self.cell = None

    def boundary(self):
        text = "".join(self.pending).strip()
        if text or self.cell and not any(part == self.cell for part, _ in self.parts[-1:]):
            part = self.cell or f"block:{len(self.parts) + 1}"
            if self.heading:
                part += f":heading:{self.heading}"
            if self.cell and self.parts and self.parts[-1][0] == part:
                previous, value = self.parts.pop()
                text = value + "\n" + text
            self.parts.append((part, text))
        self.pending.clear()


def structured_parts(parts, bounds):
    groups, output = {}, []
    for part, value in parts:
        cell = CELL.fullmatch(part)
        if cell:
            parent = ":".join(x for x in cell.groups()[:2] if x) or "csv"
            if parent not in groups:
                groups[parent] = []
                output.append(parent)
            groups[parent].append({"part": part, "row": int(cell[3]), "column": int(cell[4]),
                                   "text": value, "bbox": bounds.get(part), "original_range": [0, len(value)]})
            continue
        kind = "heading" if ":heading:" in part else "paragraph"
        if value.strip().startswith(("$$", r"\[")):
            kind = "formula"
        native_math = value if ":office-math:" in part else None
        latex = office_math_latex(native_math) if native_math is not None else None
        if native_math is not None:
            kind = "formula" if latex else "code"
            value = "$$" + latex + "$$" if latex else "```xml\n" + value + "\n```"
        row = base_row(kind, value, part, bounds.get(part))
        if native_math is not None:
            row.update(original_range=None, native_text=native_math, native_range=[0, len(native_math)],
                       math_method="omml-safe-v1" if latex else "omml-raw-review")
        if kind == "heading":
            row["level"] = int(part.rsplit(":", 1)[1])
        output.append(row)
    for item in output:
        if not isinstance(item, str):
            yield item
            continue
        cells = groups[item]
        width = max(cell["column"] for cell in cells)
        if width * len({cell["row"] for cell in cells}) > 100_000:
            raise ValueError("table_cell_limit")
        rows = {}
        for cell in cells:
            rows.setdefault(cell["row"], [""] * width)[cell["column"] - 1] = cell["text"]
        grid = [row for _, row in sorted(rows.items())]
        boxes = [cell["bbox"] for cell in cells if cell["bbox"]]
        bbox = [min(b[0] for b in boxes), min(b[1] for b in boxes),
                max(b[2] for b in boxes), max(b[3] for b in boxes)] if boxes else None
        result = base_row("table", table_markdown(grid), item, bbox)
        result.update(rows=grid, cells=cells, original_range=None)
        yield result


def render_blocks(blocks):
    out, end = [], 0
    for block in blocks:
        text = block["text"]
        rendered = "#" * block.get("level", 1) + " " + text if block["type"] == "heading" and not block.get("manual_page_repair") else text
        block["markdown_range"] = [end, end + len(rendered)]
        out.append(rendered + "\n\n")
        end += len(rendered) + 2
    return "".join(out)


def convert_document(path, source, check=None, page_progress=None):
    """Convert a privately staged original and return UTF-8 Markdown and a sidecar."""
    suffix = Path(source["name"]).suffix.lower()
    raw = path.read_bytes()
    if suffix in (".txt", ".md", ".markdown", ".html", ".htm", ".csv") and len(raw) > 2 * 1024**2:
        raise ValueError("text_adapter_size_limit")
    if suffix == ".csv" and raw.count(b",") + raw.count(b"\n") > 50_000:
        raise ValueError("csv_cell_limit")
    if sha256(raw).hexdigest() != source["sha256"]:
        raise ValueError("original_sha_mismatch")
    warnings, pages_without_text = set(), []
    pdf_page_count = None

    def report_pages(done,total):
        nonlocal pdf_page_count
        pdf_page_count=total
        if page_progress:
            page_progress(done,total)
    office_math_count = 0
    excluded_parts, quality_audit = [], {}
    if suffix in (".md", ".markdown"):
        md = raw.decode("utf-8")
        blocks = list(markdown_blocks(md))
        adapter = "markdown-native"
    else:
        if suffix == ".docx":
            with ZipFile(path) as office:
                _validate(office.infolist(), ArchiveLimits(), check or (lambda: None))
                docxml = office.read("word/document.xml")
            office_math_count = len(re.findall(rb"<(?:\w+:)?oMath[\s/>]", docxml))
            if any(tag in docxml for tag in (b":gridSpan", b":vMerge")):
                warnings.add("merged_table_cells_require_review")
            if b":drawing" in docxml:
                warnings.add("embedded_visual_or_math_requires_review")
        extracted = extract_source(path, pdf_tables=suffix == ".pdf", quarantine_scans=True,
                                   page_progress=report_pages if suffix==".pdf" else page_progress, docx_structure=True, pdf_keep_empty_cells=True)
        if not isinstance(extracted, ExtractedSource):
            return "", {"schema": SCHEMA, "parser": PARSER + ":pdf.manual-only" if suffix==".pdf" and extracted.pages else PARSER, "source": source, "blocks": [],
                        "warnings": [extracted.reason], "pages_without_text": list(extracted.pages), "pdf_page_count": pdf_page_count,
                        "status": "quarantined"}
        adapter = extracted.extractor
        quality = inspect_source(extracted)
        empty_cells = {part for part, text in extracted.parts if CELL.fullmatch(part) and not text.strip()}
        rejected_reasons = {part: reason for part, reason in quality.rejected_parts if part not in empty_cells}
        rejected_parts = set(rejected_reasons)
        quality_audit = {"duplicate_parts": [list(pair) for pair in quality.duplicate_parts],
                         "mixed_direction_parts": list(quality.mixed_direction_parts)}
        if rejected_parts:
            warnings.add("unreadable_parts_require_review")
        parts = _csv(raw) if suffix == ".csv" else extracted.parts
        if suffix in (".html", ".htm"):
            parser = StructuredHTML()
            parser.feed(raw.decode("utf-8-sig"))
            parser.close()
            parser.boundary()
            parts = tuple(parser.parts)
            warnings.update(parser.warnings)
        bounds = dict(extracted.bounds)
        if suffix == ".pdf":
            warnings.add("pdf_layout_and_formula_require_review")
            pages_without_text = list(extracted.pages_without_text)
            if pages_without_text:
                warnings.add("ocr_review_required")
        # Do not publish even table fragments from pages lacking native text.
        # Raw OCR / layout errors remain review warnings, never inferred text.
        if suffix == ".pdf":
            skipped = set(pages_without_text)
            retained = []
            for part, text in parts:
                page = int(part.split(":")[1]) if part.startswith("page:") else None
                reason = "ocr_page_excluded" if page in skipped else rejected_reasons.get(part)
                if reason:
                    excluded_parts.append({"part": part, "page": page, "text": text,
                                           "bbox": bounds.get(part), "original_range": [0, len(text)],
                                           "reason": reason})
                else:
                    retained.append((part, text))
            if any(has_unmapped_glyphs(text) for _, text in parts):
                warnings.add("pdf_unmapped_glyphs_require_review")
            parts = tuple(retained)
        blocks = list(structured_parts(parts, bounds))
        if suffix == ".pdf":
            blocks, ambiguous = reconcile_pdf_tables(blocks)
            if ambiguous:
                warnings.add("pdf_table_overlap_requires_review")
            if pdf_superscript_candidates(path, blocks):
                warnings.add("pdf_formula_candidate_requires_review")
            if any(has_unmapped_glyphs(b["text"]) for b in blocks):
                warnings.add("pdf_unmapped_glyphs_require_review")
            blocks = split_cross_column_blocks(path, blocks)
        if office_math_count:
            office = [b for b in blocks if ":office-math:" in b["part"]]
            if any(b.get("math_method") == "omml-safe-v1" for b in office):
                warnings.add("office_math_transcribed_review_required")
            if len(office) != office_math_count or any(b.get("math_method") != "omml-safe-v1" for b in office):
                warnings.add("office_math_requires_review")
        md = render_blocks(blocks)
    for index, block in enumerate(blocks, 1):
        if check:
            check()
        block["id"] = sha256(f"{source['sha256']}:{PARSER}:{index}:{block['part']}".encode()).hexdigest()
    layout_candidates = pdf_layout_candidates(path, blocks) if suffix == ".pdf" else []
    if layout_candidates:
        warnings.add("pdf_reading_order_candidate")
    digit_audit = None
    repair_required_pages = []
    if suffix == ".pdf":
        from pdf_digit_audit import audit_pdf
        try:
            digit_audit = audit_pdf(path, check=check)
        except (ValueError, RuntimeError, TypeError, OSError):
            digit_audit = {"status": "incomplete"}
            warnings.add("pdf_digit_audit_incomplete")
        else:
            digit_audit["status"] = "completed"
            flagged = {p["page"] for p in digit_audit["pages"] if p["disagreements"]}
            if flagged:
                warnings.add("pdf_digit_mapping_review_required")
                repair_required_pages = sorted(flagged | set(pages_without_text)
                    | {p["page"] for p in excluded_parts if p.get("page")}
                    | {p["page"] for p in blocks if p.get("page") and has_unmapped_glyphs(p["text"])})
    return md, {"schema": SCHEMA, "parser": f"{PARSER}:{adapter}", "source": source,
                "digit_audit": digit_audit, "repair_required_pages": repair_required_pages,
                "blocks": blocks, "warnings": sorted(warnings), "pages_without_text": pages_without_text,
                "excluded_parts": excluded_parts, "quality_audit": quality_audit,
                "layout_candidates": layout_candidates, "pdf_page_count": pdf_page_count,
                "status": "review_required" if warnings and blocks else "converted" if blocks else "quarantined"}


def _main():
    import json
    import sys

    args=sys.argv[1:]
    if len(args)==4 and args[2]=="--output-file-limit":
        from factory_storage import child_file_limit
        child_file_limit(int(args[3]))
        args=args[:2]
    path, folder = map(Path, args)
    source = json.loads((folder / "source.json").read_bytes())

    def progress(done, total):
        temp = folder / "progress.tmp"
        temp.write_text(json.dumps({"pages_done": done, "pages_total": total}))
        temp.replace(folder / "progress.json")

    md, doc = convert_document(path, source, page_progress=progress)
    (folder / "result.md").write_bytes(md.encode())
    (folder / "result.json").write_text(json.dumps(doc, ensure_ascii=False))


if __name__ == "__main__":
    _main()
