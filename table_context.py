"""Exact, version-bound table witnesses; no synthetic quote or coordinate."""
import re

HEADER = ":table-header.v1"
ROW = ":table-row.v1"
LEGACY = ":table-row-span"


def cells(line):
    """Conservative outer-pipe Markdown parsing, including escaped pipes."""
    line = line.rstrip("\r\n").strip()
    if not line.startswith("|") or not line.endswith("|"):
        raise ValueError("embedding_table_structure_unverified")
    pieces, start, slashes = [], 0, 0
    for i, char in enumerate(line):
        if char == "|" and slashes % 2 == 0:
            pieces.append(line[start:i])
            start = i + 1
        slashes = slashes + 1 if char == "\\" else 0
    if start != len(line) or pieces[0] or len(pieces) < 3:
        raise ValueError("embedding_table_structure_unverified")
    return [p.strip() for p in pieces[1:]]


def header_width(text):
    lines = text.splitlines()
    if len(lines) != 2:
        raise ValueError("embedding_table_structure_unverified")
    names, separator = cells(lines[0]), cells(lines[1])
    if len(names) != len(separator) or not any(names) or not all(re.fullmatch(r":?-{3,}:?", p) for p in separator):
        raise ValueError("embedding_table_structure_unverified")
    return len(names)


def individual_row_spans(text):
    lines = text.splitlines(keepends=True)
    if len(lines) < 3:
        raise ValueError("embedding_table_structure_unverified")
    end = len(lines[0]) + len(lines[1])
    width = header_width(text[:end])
    result = [(0, end, HEADER)]
    for line in lines[2:]:
        if len(cells(line)) != width:
            raise ValueError("embedding_table_structure_unverified")
        start, end = end, end + len(line)
        result.append((start, end, ROW))
    if end != len(text):
        raise ValueError("embedding_table_structure_unverified")
    return result


def role(chunk):
    part = chunk.part or ""
    return next((suffix for suffix in (HEADER, ROW, LEGACY) if part.endswith(suffix)), None)


def group_key(chunk):
    suffix = role(chunk)
    if suffix not in (HEADER, ROW):
        return None
    return (chunk.source, chunk.sha256, chunk.line, chunk.part[:-len(suffix)],
            chunk.extractor, chunk.part_bbox)


def header_map(chunks):
    headers = {}
    for chunk in chunks:
        if role(chunk) == HEADER:
            key = group_key(chunk)
            if key in headers and headers[key] != chunk:
                raise ValueError("duplicate_table_header")
            headers[key] = chunk
    return headers


def linked_header(row, headers):
    if role(row) != ROW:
        return None
    header = headers.get(group_key(row))
    if header is None or header.end > row.start:
        return None
    if len(row.quote.splitlines()) != 1 or len(cells(row.quote)) != header_width(header.quote):
        return None
    return header


def validate_table_chunks(chunks):
    headers = header_map(chunks)
    groups = {}
    for chunk in chunks:
        if role(chunk) == ROW:
            if linked_header(chunk, headers) is None:
                raise ValueError("invalid_table_header_link")
            groups.setdefault(group_key(chunk), []).append(chunk)
    if groups.keys() != headers.keys():
        raise ValueError("incomplete_table_group")
    for key, rows in groups.items():
        end = headers[key].end
        for row in sorted(rows, key=lambda c: c.start):
            if row.start != end:
                raise ValueError("noncontiguous_table_rows")
            end = row.end


def append_linked_headers(hits, membership):
    headers = header_map(membership)
    result = list(hits)
    seen = {c.id for c, _ in result}
    for chunk, _ in hits:
        header = linked_header(chunk, headers)
        if header is not None and header.id not in seen:
            result.append((header, 0.0))
            seen.add(header.id)
    return result


def citation_pair(chunk, evidence):
    kind = role(chunk)
    if kind in (HEADER, LEGACY):
        return ()
    if kind == ROW:
        header = linked_header(chunk, header_map(evidence))
        return (chunk, header) if header is not None else ()
    return (chunk,)
