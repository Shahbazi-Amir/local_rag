"""Read the central roadmap without changing acceptance or inventing evidence."""
from collections import Counter
import argparse
import json
from pathlib import Path
import re

ROOT=Path(__file__).resolve().parents[1]
ROADMAP=ROOT/"docs/management/ROADMAP_AND_CHECKLIST_FA.md"
EXPECTED={f"R{g}-{i:02d}" for g,n in enumerate((8,6,7,5,5,4,4,4)) for i in range(1,n+1)}
GATES={"G0A",*(f"G{i}" for i in range(1,8))}
STATES={"DOCUMENTED","PARTIAL","TODO","VERIFIED","ACCEPTED","BLOCKED","FAIL"}


def audit(text):
    requirements={}
    gates={}
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells=[c.strip() for c in line.strip("|").split("|")]
        if not cells:
            continue
        ident=cells[0]
        if re.fullmatch(r"R\d+-\d+",ident):
            if ident in requirements or len(cells)<4 or cells[1] not in STATES:
                raise ValueError(f"invalid or duplicate requirement: {ident}")
            requirements[ident]={"status":cells[1],"criterion":cells[2],"basis":cells[3]}
        elif re.fullmatch(r"G\d+[A-Z]?",ident):
            if ident in gates or len(cells)<2 or not cells[1]:
                raise ValueError(f"invalid or duplicate gate: {ident}")
            gates[ident]={"criterion":cells[1],"acceptance":"NOT_INFERRED"}
    if set(requirements)!=EXPECTED or set(gates)!=GATES:
        raise ValueError("matrix identity mismatch")
    if any(not x["criterion"] or not x["basis"] for x in requirements.values()):
        raise ValueError("missing criterion or basis")
    return {"schema":"roadmap-audit.v1","requirements":requirements,"counts":dict(Counter(r["status"] for r in requirements.values())),
            "gates":gates,"acceptance":"requires separate owner evidence",
            "final_delivery_claim":False}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--roadmap",type=Path,default=ROADMAP)
    a=p.parse_args()
    print(json.dumps(audit(a.roadmap.read_text()),ensure_ascii=False,indent=2))
