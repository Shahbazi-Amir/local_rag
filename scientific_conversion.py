"""Conservative, review-required scientific structure from native document data.

No model download, OCR, network, or inference from guessed mathematical meaning.
A rejected structure stays native/raw for human correction.
"""
from collections import Counter
import re
import unicodedata
from xml.etree import ElementTree as ET

M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
SYMBOLS = {"×": r"\times ", "÷": r"\div ", "−": "-", "±": r"\pm ",
           "≤": r"\le ", "≥": r"\ge ", "≠": r"\ne ",
           "α": r"\alpha ", "β": r"\beta ", "γ": r"\gamma ",
           "π": r"\pi ", "θ": r"\theta ", "λ": r"\lambda ",
           "∞": r"\infty "}


def has_unmapped_glyphs(text):
    return any(c == "\ufffd" or unicodedata.category(c) == "Co" for c in text)


def office_math_latex(raw):
    """Transcribe a deliberately small, explicit OMML subset, or return None."""
    if len(raw.encode()) > 65536 or "<!DOCTYPE" in raw.upper() or "<!ENTITY" in raw.upper():
        return None

    def reject():
        raise ValueError("unsupported Office Math structure")

    def chars(value):
        if not value:
            reject()
        result = []
        for c in value:
            if c in SYMBOLS:
                result.append(SYMBOLS[c])
            elif re.fullmatch(r"[A-Za-z0-9 .,+\-*/=()<>:;!?|]", c):
                result.append(c)
            elif c == "%":
                result.append(r"\%")
            else:
                reject()
        return "".join(result)

    def render(node, depth=0):
        if depth > 24 or not node.tag.startswith(M):
            reject()
        name = node.tag[len(M):]
        if node.attrib and name not in ("t",):
            reject()
        children = list(node)
        if name == "t":
            if children:
                reject()
            return chars(node.text)
        if name in ("oMath", "e", "num", "den", "sup", "sub", "deg", "r"):
            values = []
            for child in children:
                # A nonempty run property may encode mathematical typography.
                if name == "r" and child.tag == M + "rPr" and not list(child) and not child.attrib:
                    continue
                values.append(render(child, depth + 1))
            result = "".join(values)
            if not result and name != "deg":
                reject()
            return result
        signatures = {"f": ("num", "den"), "sSup": ("e", "sup"), "sSub": ("e", "sub"),
                      "sSubSup": ("e", "sub", "sup"), "rad": ("deg", "e")}
        if name not in signatures:
            reject()
        data = {}
        for child in children:
            if child.tag == M + name + "Pr" and not list(child) and not child.attrib:
                continue
            if name == "f" and child.tag == M + "fPr":
                props = list(child)
                if (len(props) == 1 and props[0].tag == M + "type"
                        and props[0].attrib == {M + "val": "bar"} and not list(props[0])):
                    continue
            if not child.tag.startswith(M):
                reject()
            key = child.tag[len(M):]
            if key not in signatures[name] or key in data:
                reject()
            data[key] = render(child, depth + 1)
        if set(data) != set(signatures[name]):
            reject()
        if name == "f":
            return r"\frac{" + data["num"] + "}{" + data["den"] + "}"
        if name == "rad":
            degree = data["deg"]
            if degree and not re.fullmatch(r"[0-9]+", degree):
                reject()
            return r"\sqrt" + ("[" + degree + "]" if degree else "") + "{" + data["e"] + "}"
        value = "{" + data["e"] + "}"
        if "sub" in data:
            value += "_{" + data["sub"] + "}"
        if "sup" in data:
            value += "^{" + data["sup"] + "}"
        return value

    try:
        root = ET.fromstring(raw)
        if root.tag != M + "oMath" or sum(1 for _ in root.iter()) > 1000:
            return None
        text = render(root)
        return text if text and len(text) <= 16384 else None
    except (ValueError, ET.ParseError, RecursionError):
        return None


def _overlap(a, b):
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


def _inside(a, b):
    return a[0] >= b[0] - 1 and a[1] >= b[1] - 1 and a[2] <= b[2] + 1 and a[3] <= b[3] + 1


def reconcile_pdf_tables(blocks):
    """Avoid indexing a table twice only when geometry and exact token counts agree.

    Retain the suppressed native block, with locator, in the table sidecar.
    Partial/multiple overlaps are not discarded.
    """
    tables = [b for b in blocks if b["type"] == "table" and b.get("bbox")]
    moved, replacement, suppressed = set(), {}, set()
    ambiguous = False
    for i, block in enumerate(blocks):
        if block["type"] != "paragraph" or not block.get("bbox"):
            continue
        overlaps = [t for t in tables if t.get("page") == block.get("page")
                    and _overlap(block["bbox"], t["bbox"])]
        if not overlaps:
            continue
        matches = []
        for table in overlaps:
            if not _inside(block["bbox"], table["bbox"]):
                continue
            cells = [c["text"] for c in table["cells"]
                     if c.get("bbox") and _overlap(block["bbox"], c["bbox"])]
            if block["text"].split() and Counter(block["text"].split()) == Counter(" ".join(cells).split()):
                matches.append(table)
        if len(overlaps) != 1 or len(matches) != 1:
            ambiguous = True
            continue
        table = matches[0]
        table.setdefault("suppressed_text_blocks", []).append({
            k: block[k] for k in ("part", "page", "bbox", "text", "original_range")
        })
        suppressed.add(i)
        if table["part"] not in moved:
            moved.add(table["part"])
            replacement[i] = table
    result = []
    for i, block in enumerate(blocks):
        if i in replacement:
            result.append(replacement[i])
        if i not in suppressed and not (block["type"] == "table" and block["part"] in moved):
            result.append(block)
    return result, ambiguous


def pdf_superscript_candidates(path, blocks):
    """Use explicit superscript flags, never infer missing fraction/radical structure."""
    import fitz

    candidate = re.compile(r"[A-Za-z][A-Za-z0-9 .()+\-*/]*=[A-Za-z0-9 .()+\-*/=]+")
    pages = {}
    for block in blocks:
        if (block["type"] == "paragraph" and block.get("page")
                and candidate.fullmatch(block["text"].strip())):
            pages.setdefault(block["page"], []).append(block)
    if not pages:
        return 0
    converted = 0
    with fitz.open(path) as doc:
        for page_number, candidates in pages.items():
            flags = fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES
            native = {b["number"] + 1: b for b in doc[page_number - 1].get_text("dict", flags=flags)["blocks"]
                      if b.get("type") == 0}
            for block in candidates:
                number = re.fullmatch(r"page:\d+:block:(\d+)", block["part"])
                if not number or int(number[1]) not in native:
                    continue
                lines = native[int(number[1])].get("lines", [])
                if len(lines) != 1 or tuple(lines[0]["dir"]) != (1.0, 0.0):
                    continue
                spans = lines[0]["spans"]
                if "".join(s["text"] for s in spans).strip() != block["text"].strip():
                    continue
                rendered, has_sup, valid = [], False, True
                for span in spans:
                    text = span["text"]
                    if span["flags"] & 1:
                        if (not rendered or not re.search(r"[A-Za-z0-9)]$", rendered[-1])
                                or not re.fullmatch(r"(?:[+-]?[0-9]+|[A-Za-z])", text)):
                            valid = False
                            break
                        rendered.append("^{" + text + "}")
                        has_sup = True
                    elif re.fullmatch(r"[A-Za-z0-9 .()+\-*/=]+", text):
                        rendered.append(text)
                    else:
                        valid = False
                        break
                if not valid or not has_sup:
                    continue
                block["native_text"] = block["text"]
                block["native_range"] = block["original_range"]
                block["source_spans"] = [{k: s[k] for k in ("text", "bbox", "origin", "size", "flags")}
                                         for s in spans]
                block.update(type="formula", text="$$" + "".join(rendered).strip() + "$$",
                             original_range=None, math_method="pdf-span-superscript.v1")
                converted += 1
    return converted


def suggest_rtl_page_order(blocks, split):
    """Propose, never silently apply, a conservative geometry-only RTL order.

    Both columns need Persian/Arabic-script prose and overlapping vertical
    extent. Spanning blocks are accepted only as nonoverlapping band boundaries.
    Ambiguous geometry, same-column overlaps, and mixed-direction pages abstain.
    """
    from knowledge_ingest import _rtl_two_columns

    if len(blocks) < 4 or any(not b.get("bbox") for b in blocks):
        return None
    gap = 5
    left, right, spanning = [], [], []
    for block in blocks:
        x0, y0, x1, y1 = block["bbox"]
        if x1 <= split - gap:
            left.append(block)
        elif x0 >= split + gap:
            right.append(block)
        elif x0 < split - gap and x1 > split + gap:
            spanning.append(block)
        else:
            return None
    if min(len(left), len(right)) < 2:
        return None

    def rtl_prose(column):
        directions = Counter(unicodedata.bidirectional(c) for b in column
                             if b["type"] in ("paragraph", "heading") for c in b["text"])
        rtl = directions["R"] + directions["AL"]
        return rtl >= 20 and rtl >= 2 * directions["L"]

    if not rtl_prose(left) or not rtl_prose(right):
        return None
    if (max(min(b["bbox"][1] for b in left), min(b["bbox"][1] for b in right))
            >= min(max(b["bbox"][3] for b in left), max(b["bbox"][3] for b in right))):
        return None
    for column in (left, right, spanning):
        ordered = sorted(column, key=lambda b: b["bbox"][1])
        if any(a["bbox"][3] > b["bbox"][1] + 1 for a, b in zip(ordered, ordered[1:])):
            return None
    if any(s["bbox"][1] < b["bbox"][3] and s["bbox"][3] > b["bbox"][1]
           for s in spanning for b in left + right):
        return None
    native = [(*b["bbox"], b["text"], i, 0) for i, b in enumerate(blocks)]
    ordered = [blocks[b[5]]["id"] for b in _rtl_two_columns(native, split)]
    current = [b["id"] for b in blocks]
    if len(ordered) != len(current) or set(ordered) != set(current):
        return None
    return ordered if ordered != current else None


def pdf_layout_candidates(path, blocks):
    """Only unrotated PDF pages with an unambiguous alternative get a proposal."""
    import fitz

    pages = {}
    for block in blocks:
        if block.get("page"):
            pages.setdefault(block["page"], []).append(block)
    if not any(len(group) >= 4 for group in pages.values()):
        return []
    result = []
    with fitz.open(path) as pdf:
        for page, group in sorted(pages.items()):
            native = pdf[page - 1]
            if native.rotation:
                continue
            order = suggest_rtl_page_order(group, native.rect.width / 2)
            if order:
                result.append({"page": page, "ordered_ids": order,
                               "method": "rtl-two-columns-review.v1"})
    return result


def apply_layout_candidates(blocks, candidates):
    """A permutation of existing page blocks, not a transcription or text edit."""
    if not candidates:
        raise ValueError("layout_candidate_unavailable")
    result = list(blocks)
    seen = set()
    for candidate in candidates:
        page = candidate["page"]
        if page in seen:
            raise ValueError("invalid_layout_candidate")
        seen.add(page)
        positions = [i for i, b in enumerate(result) if b.get("page") == page]
        by_id = {result[i]["id"]: result[i] for i in positions}
        order = candidate["ordered_ids"]
        if len(positions) != len(by_id) or len(order) != len(positions) or set(order) != set(by_id):
            raise ValueError("invalid_layout_candidate")
        for i, ident in zip(positions, order, strict=True):
            result[i] = by_id[ident]
    return result


def split_cross_column_blocks(path, blocks):
    """Split only exactly aligned native text lines that span two columns.

    Keep the raw parent-relative ranges so the original extractor block can
    be reconstructed byte-for-byte, even after a later layout permutation.
    Never split formula/table blocks or ambiguous table-overlapping text.
    """
    import fitz
    from hashlib import sha256

    candidates = {}
    for block in blocks:
        if (block["type"] == "paragraph" and block.get("page") and block.get("bbox")
                and re.fullmatch(r"page:\d+:block:\d+", block["part"])
                and "\n" in block["text"].rstrip("\n")):
            candidates.setdefault(block["page"], []).append(block)
    if not candidates:
        return blocks
    replacements = {}
    with fitz.open(path) as pdf:
        for page_number, group in candidates.items():
            page = pdf[page_number - 1]
            if page.rotation:
                continue
            split = page.rect.width / 2
            crossing = [b for b in group if b["bbox"][0] < split - 5 and b["bbox"][2] > split + 5]
            if not crossing:
                continue
            tables = [b for b in blocks if b["type"] == "table" and b.get("page") == page_number and b.get("bbox")]
            flags = fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES
            native = {b["number"] + 1: b for b in page.get_text("dict", flags=flags)["blocks"]
                      if b.get("type") == 0}
            for block in crossing:
                if any(_overlap(block["bbox"], table["bbox"]) for table in tables):
                    continue
                number = int(block["part"].rsplit(":", 1)[1])
                lines = native.get(number, {}).get("lines", [])
                pieces, sides, start = [], set(), 0
                for index, line in enumerate(lines, 1):
                    box = line["bbox"]
                    if (tuple(line["dir"]) != (1.0, 0.0) or not _inside(box, block["bbox"])
                            or any(s["flags"] & 1 for s in line["spans"])):
                        break
                    if box[2] <= split - 5:
                        sides.add("left")
                    elif box[0] >= split + 5:
                        sides.add("right")
                    else:
                        break
                    text = "".join(s["text"] for s in line["spans"]) + "\n"
                    if block["text"][start:start + len(text)] != text:
                        break
                    pieces.append(dict(block, text=text, bbox=list(box),
                                       part=f'{block["part"]}:line:{index}',
                                       original_range=[0, len(text)],
                                       parent_part=block["part"],
                                       parent_range=[start, start + len(text)],
                                       parent_text_sha256=sha256(block["text"].encode()).hexdigest()))
                    start += len(text)
                else:
                    if sides == {"left", "right"} and start == len(block["text"]):
                        replacements[block["part"]] = pieces
    return [piece for block in blocks for piece in replacements.get(block["part"], [block])]
