"""Acquire only two previously approved full PDFs from a pinned project receipt."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request,urlopen

ROOT=Path(__file__).resolve().parents[1]
PINS=ROOT/"docs/reports/execution/2026-12-15_Q02_TEXT_FLAGS_RECEIPT.json"


def acquire(folder):
    folder.mkdir(mode=0o700)
    pins=json.loads(PINS.read_text())["articles"]
    assert len(pins)==2 and len({p["doi"] for p in pins})==2
    rows=[]
    for n,pin in enumerate(pins,1):
        assert pin["license"]=="CC-BY-4.0" and pin["status"]=="MEASURED"
        row={k:pin[k] for k in ("doi","pdf_sha256","pdf_bytes","pages","license")}
        row["filename"]=f"paper-{n}.pdf"
        try:
            url=pin["pdf"]
            parsed=urlparse(url)
            assert parsed.scheme=="https" and parsed.hostname=="mj.tbzmed.ac.ir"
            with urlopen(Request(url,headers={"User-Agent":"Local-RAG-Q08-diagnostic/1.0"}),timeout=30) as resp:
                final=urlparse(resp.geturl())
                assert final.scheme=="https" and final.hostname==parsed.hostname
                raw=resp.read(pin["pdf_bytes"]+1)
            if len(raw)!=pin["pdf_bytes"] or sha256(raw).hexdigest()!=pin["pdf_sha256"] or not raw.startswith(b"%PDF-"):
                raise ValueError("pinned_pdf_changed")
            (folder/row["filename"]).write_bytes(raw)
            row["acquisition"]="verified"
        except Exception as exc:
            row["acquisition"]="BLOCKED_"+type(exc).__name__
        rows.append(row)
    (folder/"manifest.json").write_text(json.dumps(rows,indent=2))
    print("Q08_ACQUISITION "+json.dumps(rows),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--folder",type=Path,required=True)
    acquire(p.parse_args().folder)
