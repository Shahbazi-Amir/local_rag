"""Explicit, review-only corrections to existing PDF regions.

A correction is not a new native extraction. Source geometry and prior text
remain auditable; offsets of edited passages refer to the reviewed Markdown.
No inferred number, missing cell, or replacement locator is manufactured.
"""
from copy import deepcopy
from hashlib import sha256
import json
from math import isfinite
import re
from unicodedata import decimal

from document_conversion import render_blocks, table_markdown
from scientific_conversion import has_unmapped_glyphs

# Preserve notation that changes a numeric assertion even when digits do not.
# This is a conservative lexical guard, not a mathematical or linguistic parser.
NUMBER = re.compile(
    r"(?:(?<!\w)(?:منفی|مثبت|minus|plus)[ \t\u200c]+|[+\-−±∓][ \t]*)?"
    r"(?:[\^_][ \t]*\{?[ \t]*)?"
    r"(?:\d+(?:[.,٫٬/:]\d+)*(?:[eE][+\-−]?\d+)?"
    r"|[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻]+|[₀₁₂₃₄₅₆₇₈₉₊₋]+)"
    r"(?:[ \t]*[%٪])?",
    re.IGNORECASE,
)


def number_sequence(text):
    """Lexical audit only: digit script canonical; sign, notation and order retained."""
    return ["".join(str(decimal(c)) if c.isdecimal() else c for c in m.group())
            for m in NUMBER.finditer(text)]


def numeric_audit(before, after, confirmed):
    if type(confirmed) is not bool:
        raise ValueError("invalid_numeric_confirmation")
    old, new = number_sequence(before), number_sequence(after)
    changed = old != new
    if changed and not confirmed:
        raise ValueError("numeric_change_confirmation_required")

    def record(values):
        return {"count": len(values), "first_32": values[:32],
                "sha256": sha256(json.dumps(values, ensure_ascii=False,
                                            separators=(",", ":")).encode()).hexdigest()}

    return {"schema": "numeric-audit.v2", "changed": changed, "confirmed": confirmed if changed else False,
            "before": record(old), "after": record(new)}


def _located(row):
    box = row.get("bbox")
    return (isinstance(box, (tuple, list)) and len(box) == 4
            and all(type(v) in (int, float) and isfinite(v) for v in box)
            and box[0] < box[2] and box[1] < box[3])


def _remember(row):
    if "source_text" not in row:
        row["source_text"] = row["text"]
        row["source_range"] = row.get("original_range")
    row["original_range"] = None
    row["located_correction"] = True


def correct_located_pdf(sidecar, patch, confirmed):
    """Edit one existing located paragraph/formula or one actual table cell."""
    if not sidecar.get("parser", "").startswith("df-native.") or ":pdf." not in sidecar["parser"]:
        raise ValueError("located_pdf_required")
    if (not isinstance(patch, dict) or set(patch) - {"block_id", "cell_part", "text"}
            or not isinstance(patch.get("block_id"), str)
            or not isinstance(patch.get("text"), str)):
        raise ValueError("invalid_located_correction")
    value = patch["text"]
    if len(value.encode()) > 16384 or "\0" in value or has_unmapped_glyphs(value):
        raise ValueError("invalid_located_correction")
    blocks = deepcopy(sidecar["blocks"])
    matches = [b for b in blocks if b.get("id") == patch["block_id"]]
    if len(matches) != 1:
        raise ValueError("located_region_not_found")
    block = matches[0]
    if not block.get("page") or not _located(block):
        raise ValueError("located_region_not_found")
    target = block
    if block["type"] == "table":
        cells = [c for c in block.get("cells", []) if c.get("part") == patch.get("cell_part")]
        if len(cells) != 1 or not _located(cells[0]):
            raise ValueError("located_region_not_found")
        target = cells[0]
        row_ids = sorted({c["row"] for c in block["cells"]})
        row, col = row_ids.index(target["row"]), target["column"] - 1
        if not (0 <= row < len(block["rows"]) and 0 <= col < len(block["rows"][row])
                and block["rows"][row][col] == target["text"]):
            raise ValueError("invalid_table_cell_mapping")
    else:
        if "cell_part" in patch or block["type"] not in ("paragraph", "formula") or not value.strip():
            raise ValueError("invalid_located_correction")
        if block["type"] == "formula":
            if not (value.startswith("$$") and value.endswith("$$") and value.count("$$") == 2
                    and value[2:-2].strip()):
                raise ValueError("invalid_located_correction")
        elif re.search(r"\n[ \t]*\n", value.strip()):
            raise ValueError("invalid_located_correction")
    if value == target["text"]:
        raise ValueError("unchanged_correction")
    audit = numeric_audit(target["text"], value, confirmed)
    _remember(target)
    target["text"] = value
    if target is not block:
        _remember(block)
        block["rows"][row][col] = value
        block["text"] = table_markdown(block["rows"])
    markdown = render_blocks(blocks)
    # Recompute all previously edited ranges if a preceding block changes size.
    # Never present derived or reviewed text as a native source-character span.
    for b in blocks:
        if b.get("located_correction"):
            b["revision_range"] = list(b["markdown_range"])
    return blocks, markdown, {"block_id": block["id"], "part": target["part"],
                              "page": block["page"], "numbers": audit}
