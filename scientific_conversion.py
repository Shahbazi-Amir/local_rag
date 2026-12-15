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
