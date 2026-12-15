"""Run real pinned Persian OCR under Linux kernel isolation; authored DEV scan."""
import argparse
from hashlib import file_digest
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from collections import Counter

from check_q06_offline_install import prove_isolation
from check_lr01_ocr import distance
from factory_corrections import number_sequence
from knowledge import normalize_persian
from knowledge_ingest import ExtractedSource, extract_source
from persian_ocr import TesseractPersian

ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--runtime",type=Path,required=True)
    p.add_argument("--host-namespace",required=True)
    p.add_argument("--receipt",type=Path,required=True)
    args=p.parse_args()
    isolation=prove_isolation(args.host_namespace)
    pin=json.loads((ROOT/"packaging/model-manifest.json").read_text())["models"]["ocr_fas"]
    # Existing engine is used unchanged; hash is verified again inside it.
    language=args.runtime/"node_modules/@tesseract.js-data/fas/4.0.0_best_int/fas.traineddata.gz"
    with language.open("rb") as stream:
        assert file_digest(stream,"sha256").hexdigest()==pin["sha256"]
    import pymupdf as fitz
    texts=["جرم نمونه خیالی ۱۲٫۵ گرم است.", "دمای نمونه خیالی منفی ۳ درجه است.",
           "حجم ظرف ۳۵۰ میلی لیتر است.", "فشار نمونه ۸۳ کیلوپاسکال است."]
    reference=" ".join(normalize_persian(t,"persian.v2").text for t in texts)
    results=[]
    with TemporaryDirectory() as work:
        path=Path(work)/"authored-numeric-scan.pdf"
        with fitz.open() as vector,fitz.open() as scan:
            page=vector.new_page(width=800,height=700)
            for box,text in zip(((410,70,775,150),(410,160,775,240),
                                (25,70,390,150),(25,160,390,240)),texts,strict=True):
                page.insert_htmlbox(box,f'<p dir="rtl" style="font-size:20px">{text}</p>')
            image_page=scan.new_page(width=800,height=700)
            image_page.insert_image(image_page.rect,pixmap=page.get_pixmap(dpi=200,alpha=False))
            assert not image_page.get_text().strip()
            scan.save(path)
        with path.open("rb") as stream:
            source_sha=file_digest(stream,"sha256").hexdigest()
        for order in ("native","rtl-two-columns"):
            backend=TesseractPersian(args.runtime,pin["sha256"],dpi=200)
            start=perf_counter()
            result=extract_source(path,pdf_ocr_language="fas",pdf_ocr_backend=backend,pdf_order=order)
            assert isinstance(result,ExtractedSource),result
            assert len(result.parts)==len(result.bounds)>0
            assert all(key.startswith("page:1:ocr-block:") and 0<=box[0]<box[2]<=800.5 and 0<=box[1]<box[3]<=700.5 for key,box in result.bounds)
            observed=normalize_persian(" ".join(t for _,t in result.parts),"persian.v2").text
            expected_nums=number_sequence(reference)
            observed_nums=number_sequence(observed)
            results.append({"order":order,"cer":distance(reference,observed)/len(reference),
                "wer":distance(reference.split(),observed.split())/len(reference.split()),
                "expected_numeric_lexemes":expected_nums,"observed_numeric_lexemes":observed_nums,
                "numeric_sequence_exact":expected_nums==observed_nums,
                "numeric_multiset_matches":sum((Counter(expected_nums)&Counter(observed_nums)).values()),
                "locators":len(result.bounds),"elapsed_seconds":perf_counter()-start})
    report={"scope":"authored synthetic numeric scan, not real-paper OCR or scientific acceptance",
            "source_sha256":source_sha,"language_sha256":pin["sha256"],"isolation":isolation,
            "node":subprocess.check_output(["node","--version"],text=True).strip(),
            "pymupdf":fitz.VersionBind,"arms":results,"exit":0,"new_api_dispatches":0}
    args.receipt.write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print("Q02_REAL_OCR "+json.dumps(report,ensure_ascii=False),flush=True)


if __name__=="__main__":
    main()
