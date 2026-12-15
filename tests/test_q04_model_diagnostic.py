"""Check diagnostic scoring separately from model output."""
import unittest
from q04_model_comparison import CASES, score, lexical_numbers

class ModelDiagnosticTests(unittest.TestCase):
    def test_authored_case_integrity(self):
        self.assertEqual(len({c["id"] for c in CASES}), len(CASES))
        for c in CASES:
            self.assertTrue(c["question"] and c["evidence"])
            self.assertEqual(len(c["gold"]),len(set(c["gold"])))
            self.assertTrue(all(1<=n<=len(c["evidence"]) for n in c["gold"]))
    def test_exact_witness_and_abstention_not_conflated(self):
        case={"gold":[1,2],"numbers":["13","26"]}
        self.assertFalse(score(case,"answered",[1],["۱۳ و ۲۶"])["witness_exact"])
        self.assertTrue(score(case,"answered",[1,2],["۱۳ و ۲۶"])["numeric_lexemes_exact"])
        self.assertTrue(score(case,"no_evidence",[],[])["false_abstention"])
        self.assertTrue(score({"gold":[],"numbers":[]},"answered",[1],["متن"])["false_answer"])
    def test_lexical_digits_not_semantic(self):
        self.assertEqual(lexical_numbers("منفی ۴٫۲ و ١٦:۴۵"),["4.2","16","45"])
