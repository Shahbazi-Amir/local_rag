"""Fixed real-article font audit; aggregate and locator statistics only."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic
from tempfile import TemporaryDirectory
from acquire_q08_diagnostic_articles import acquire
from pdf_digit_audit import audit_pdf


def run(receipt):
    started=monotonic()
    with TemporaryDirectory() as temp:
        folder=Path(temp)/"articles"
        acquire(folder)
        rows=json.loads((folder/"manifest.json").read_text())
        results=[]
        for row in rows:
            out={**row}
            if row["acquisition"]=="verified":
                path=folder/row["filename"]
                assert sha256(path.read_bytes()).hexdigest()==row["pdf_sha256"]
                audit=audit_pdf(path)
                assert len(audit["pages"])==row["pages"]
                # Numeric glyph labels are not published; retain hashes, page, bbox and counts.
                for page in audit["pages"]:
                    for item in page["disagreements"]:
                        item["mapping_sha256"]=sha256(json.dumps([item.pop("extracted_decimal"),item.pop("embedded_map_decimal")]).encode()).hexdigest()
                out["audit"]=audit
                out["eligible_decimal_glyphs"]=sum(p["eligible_decimal_glyphs"] for p in audit["pages"])
                out["disagreements"]=sum(len(p["disagreements"]) for p in audit["pages"])
                out["disagreement_pages"]=[p["page"] for p in audit["pages"] if p["disagreements"]]
            results.append(out)
    result={"scope":"two pinned complete PDFs; no automatic correction or visual adjudication",
            "articles":results,"elapsed_seconds":monotonic()-started,"new_api_dispatches":0}
    receipt.write_text(json.dumps(result,indent=2))
    print("DIGIT_AUDIT "+json.dumps(result),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--receipt",type=Path,required=True)
    run(p.parse_args().receipt)
