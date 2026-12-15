from unittest import TestCase
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"packaging"))
from smoke_factory_local import latency_summary

class SerialLatencyTests(TestCase):
    def test_stratified_and_first(self):
        rows=[{"status":"answered","seconds":x} for x in (10,2,3,4,5)]
        rows += [{"status":"no_evidence","seconds":.01}]
        r=latency_summary(rows)
        self.assertEqual(r["answered"]["first_seconds"],10)
        self.assertEqual(r["answered"]["subsequent_p50_seconds"],3.5)
        self.assertEqual(r["answered"]["p50_seconds"],4)
        self.assertAlmostEqual(r["answered"]["p95_seconds"],9)
        self.assertIsNone(r["no_evidence"]["p95_seconds"])
    def test_empty(self):
        self.assertEqual(latency_summary([]),{})
