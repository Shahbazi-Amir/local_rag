"""Optional comparative probe; no downloads. Run with locally installed dependencies.
python tests/scientific_probe.py --out /tmp/df-probe --font /path/NotoSansArabic-Regular.ttf --ocr
All text is synthetic. The results are diagnostic, not representative acceptance.
"""
import argparse
import importlib.metadata as md
import json
from pathlib import Path
import subprocess
import time
import unicodedata

import pymupdf as fitz
import pdfplumber
from pypdf import PdfReader

REFERENCE = "سلام جهان فارسی ۱۲۳ و دقت علمی ۴۲"
EXPECTED_TABLE = [["Item", "Value", "Unit"], ["Mass", "42", "kg"], ["Rate", "1.25", "%"]]


def norm(value):
    return " ".join(unicodedata.normalize("NFKC", value).split())


def distance(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        nextrow = [i]
        for j, y in enumerate(b, 1):
            nextrow.append(min(row[j] + 1, nextrow[-1] + 1, row[j - 1] + (x != y)))
        row = nextrow
    return row[-1]


def score(text):
    a, b = norm(REFERENCE), norm(text)
    return {"raw": text, "normalized": b, "cer": round(distance(a, b) / len(a), 4),
            "wer": round(distance(a.split(), b.split()) / len(a.split()), 4)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--font", type=Path, required=True)
    parser.add_argument("--ocr", action="store_true")
    args = parser.parse_args()
    base = args.out
    base.mkdir(parents=True, exist_ok=True)
    pdf, png = base / "fixture.pdf", base / "persian.png"
    font = args.font.resolve()
    with fitz.open() as d:
        page = d.new_page(width=600, height=220)
        css = '@font-face {font-family: fa; src: url("' + font.name + '");} p {font-family: fa; font-size: 24px;}'
        page.insert_htmlbox(fitz.Rect(35,25,565,180), f'<p dir="rtl">{REFERENCE}</p>',
                            css=css, archive=fitz.Archive(str(font.parent)))
        page.get_pixmap(dpi=250).save(png)
        page = d.new_page(width=500, height=420)
        for x in (45,170,295,420):
            page.draw_line((x,65),(x,155))
        for y in (65,95,125,155):
            page.draw_line((45,y),(420,y))
        for i,row in enumerate(EXPECTED_TABLE):
            for j,value in enumerate(row):
                page.insert_text((55+j*125,85+i*30),value,fontsize=12)
        page.insert_htmlbox(fitz.Rect(45,180,400,240), "<p>E = mc<sup>2</sup></p>")
        page.get_pixmap(dpi=150).save(base/"scientific.png")
        d.save(pdf)
    result = {"fixture":"synthetic; not representative of research corpus", "reference":REFERENCE,
              "versions":{x:md.version(x) for x in ("pymupdf","pdfplumber","pypdf")},
              "reference_table":EXPECTED_TABLE,"formula_reference":"E=mc^2"}
    t = time.monotonic()
    with fitz.open(pdf) as d:
        fa = d[0].get_text()
        tables = [x.extract() for x in d[1].find_tables().tables]
        formula = d[1].get_text()
        spans = [{"text":s["text"],"size":round(s["size"],2),"origin":s["origin"]}
                 for b in d[1].get_text("dict")["blocks"] for l in b.get("lines", [])
                 for s in l["spans"] if "mc" in s["text"] or s["text"] == "2"]
    result["pymupdf"] = {**score(fa),"tables":tables,"table_exact":tables == [EXPECTED_TABLE],
                          "formula_plain":formula.splitlines()[-2:],"formula_spans":spans,
                          "elapsed_ms":round((time.monotonic()-t)*1000,1)}
    t = time.monotonic()
    with pdfplumber.open(pdf) as d:
        fa = d.pages[0].extract_text() or ""
        tables = d.pages[1].extract_tables()
        plain = d.pages[1].extract_text() or ""
    result["pdfplumber"] = {**score(fa),"tables":tables,"table_exact":tables == [EXPECTED_TABLE],
                            "formula_plain":plain.splitlines()[-2:],"elapsed_ms":round((time.monotonic()-t)*1000,1)}
    t = time.monotonic()
    reader = PdfReader(pdf)
    result["pypdf"] = {**score(reader.pages[0].extract_text()),"formula_plain":reader.pages[1].extract_text().splitlines()[-2:],
                       "table_structured":False,"elapsed_ms":round((time.monotonic()-t)*1000,1)}
    if args.ocr:
        t = time.monotonic()
        proc = subprocess.run(["tesseract",str(png),"stdout","-l","fas","--psm","6"],
                              capture_output=True,text=True,timeout=25,check=True)
        result["tesseract_scan"] = {**score(proc.stdout),"elapsed_ms":round((time.monotonic()-t)*1000,1),
            "version":subprocess.check_output(["tesseract","--version"],text=True).splitlines()[0]}
    (base/"receipt.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__ == "__main__":
    main()
