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

    def test_bounded_schema_and_output_failures(self):
        from q04_model_comparison import bounded_schema, classify_output, chunks
        from generation import OUTPUT_SCHEMA
        case=CASES[0]
        evidence=chunks(case)
        schema=bounded_schema(evidence)
        ids=schema["properties"]["claims"]["items"]["properties"]["evidence_ids"]
        self.assertEqual(ids["items"]["enum"],["1","2","3"])
        self.assertNotIn("enum",OUTPUT_SCHEMA["properties"]["claims"]["items"]["properties"]["evidence_ids"]["items"])
        for raw,finish,error in (
            ('{}','length','incomplete'), ('{','stop','invalid_json'),
            ('{"status":"answered","status":"no_evidence","claims":[]}','stop','invalid_json'),
            ('{"status":"answered","claims":[{"text":"x","evidence_ids":["9"]}]}','stop','contract')):
            self.assertEqual(classify_output(raw,finish,case,evidence,256)[0],error)
        self.assertIsNone(classify_output('{"status":"no_evidence","claims":[]}',"stop",case,evidence,256)[0])
