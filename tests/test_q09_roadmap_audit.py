from unittest import TestCase
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"packaging"))
from q09_roadmap_audit import audit, ROADMAP

class RoadmapAuditTests(TestCase):
    def test_exact_matrix_and_no_acceptance_inference(self):
        r=audit(ROADMAP.read_text())
        self.assertEqual(len(r["requirements"]),43)
        self.assertEqual(len(r["gates"]),8)
        self.assertFalse(r["final_delivery_claim"])
        self.assertEqual({x["acceptance"] for x in r["gates"].values()},{"NOT_INFERRED"})
    def test_missing_duplicate_and_bad_state(self):
        s=ROADMAP.read_text()
        line=next(x for x in s.splitlines() if x.startswith("| R0-01 |"))
        for bad in (s.replace(line,""),s+"\n"+line,s.replace(line,line.replace("DOCUMENTED","UNKNOWN")),s+"\n| G8 | fixture |"):
            with self.assertRaises(ValueError):
                audit(bad)
