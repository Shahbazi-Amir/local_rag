"""Measure structural vs fixed windows against original public DEV document offsets."""

from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median
import subprocess

from check_r1_project_docs import BASE, CORPORA, QRELS, ROOT
from local_rag import chunk_spans


LIMIT, OVERLAP = 320, 48


def paragraph_spans(text):
    start = 0
    for separator in re.finditer(r"(?:\r?\n)[ \t]*(?:\r?\n)+", text):
        yield start, separator.start()
        start = separator.end()
    yield start, len(text)


def windows(text, structural):
    if structural:
        return [(start + left, start + right) for start, end in paragraph_spans(text)
                for left, right in chunk_spans(text[start:end], LIMIT, OVERLAP)]
    spans = []
    for left in range(0, len(text), LIMIT - OVERLAP):
        right = min(left + LIMIT, len(text))
        spans.append((left, right))
        if right == len(text):
            break
    return spans


def scan(text, spans, anchors):
    coverage = [0] * len(text)
    for left, right in spans:
        assert 0 <= left < right <= len(text) and right - left <= LIMIT
        for position in range(left, right):
            coverage[position] += 1
    nonblank = [i for i, char in enumerate(text) if not char.isspace()]
    boundaries = [end for _, end in paragraph_spans(text)][:-1]
    full = []
    for anchor in anchors:
        assert text.count(anchor) == 1
        left = text.index(anchor)
        full.append(any(a <= left and left + len(anchor) <= b for a, b in spans))
    return {"chunks": len(spans), "nonblank": len(nonblank),
            "covered_nonblank": sum(coverage[i] > 0 for i in nonblank),
            "duplicated_nonblank": sum(coverage[i] > 1 for i in nonblank),
            "cross_paragraph_windows": sum(any(a < end < b for end in boundaries)
                                           for a, b in spans),
            "median_chars": median(b - a for a, b in spans),
            "anchors": len(anchors), "anchors_contained": sum(full)}


def main():
    qrels_bytes = QRELS.read_bytes()
    qrels = json.loads(qrels_bytes)
    reports = {}
    for corpus, (_, paths) in CORPORA.items():
        reports[corpus] = []
        for path in paths:
            raw = subprocess.check_output(["git", "show", f"{BASE}:{path}"], cwd=ROOT)
            text = raw.decode()
            anchors = [anchor for case in qrels["corpora"][corpus]
                       for source, anchor in case["evidence"]
                       if source == Path(path).stem + ".txt"]
            reports[corpus].append({
                "path": path, "sha256": sha256(raw).hexdigest(),
                **{name: scan(text, windows(text, structural), anchors)
                   for name, structural in (("fixed", False), ("structure", True))},
            })
    summary = {}
    for name in ("fixed", "structure"):
        rows = [r[name] for corpus in reports.values() for r in corpus]
        summary[name] = {key: sum(row[key] for row in rows) for key in
                         ("chunks", "nonblank", "covered_nonblank", "duplicated_nonblank",
                          "cross_paragraph_windows", "anchors", "anchors_contained")}
    assert all(v["covered_nonblank"] == v["nonblank"] for v in summary.values())
    assert summary["structure"]["cross_paragraph_windows"] == 0
    print(json.dumps({"document_revision": BASE, "qrels_sha256": sha256(qrels_bytes).hexdigest(),
                      "split": qrels["split"], "limit": LIMIT, "overlap": OVERLAP,
                      "summary": summary, "documents": reports, "exit": 0}, indent=2))


if __name__ == "__main__":
    main()
