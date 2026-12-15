from unittest import TestCase
import importlib.util
import json
from pathlib import Path

root=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("q07_capacity",root/"packaging/q07_capacity.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
receipt=json.loads((root/"docs/reports/execution/2026-12-15_Q06_FULL_OFFLINE_REAL_RECEIPT.json").read_text())


class CapacityTests(TestCase):
    def test_sensitivity(self):
        r=m.estimate(receipt,100,8,2,.5)
        self.assertEqual(r["answer_samples"],1)
        self.assertTrue(r["within_assumed_utilization"])
        self.assertFalse(r["target_acceptance"])
        self.assertEqual(r["target_p95"],"NOT_MEASURED")
        self.assertEqual(r["cost"],"NOT_PROVIDED")
    def test_overload_and_explicit_cost(self):
        r=m.estimate(receipt,10000,8,2,.5,300,"TEST")
        self.assertFalse(r["within_assumed_utilization"])
        self.assertAlmostEqual(r["cost"]["server_only_per_answer"],.001)
    def test_reject(self):
        with self.assertRaises(ValueError):
            m.estimate(receipt,100,8,.5,.5)
        with self.assertRaises(ValueError):
            m.estimate(dict(receipt,exit=1),100,8,2,.5)
