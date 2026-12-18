from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from q04_pquad_witness import (ARMS, GRID, calibrate, cases, choose, evaluate,
                              grade, groups, read_source, run, sentence_ranges, tokens)


def make_articles():
    result = []
    for i in range(48):
        ctx = f"در آزمایش شماره {i}، مقدارِ ثبت شده منفی ۲٫۵ بود. گروه دیگر نتیجه نداشت."
        ans = "منفی ۲٫۵"
        result.append({"title": f"عنوان {i}", "paragraphs": [{"context": ctx, "qas": [
            {"id": f"{i}-a", "question": "مقدار ثبت شده چه بود؟", "is_impossible": False,
             "answers": [{"text": ans, "answer_start": ctx.index(ans)}]},
            {"id": f"{i}-b", "question": "رنگ دستگاه چیست؟", "is_impossible": True, "answers": []}]}]})
    return result


class PquadWitnessTests(unittest.TestCase):
    def test_exact_ranges_and_normalization(self):
        src = " \n  كیفیت ۴٫۲ بود.  میزان منفی ۲٫۵ بود؟\n پایانی  "
        spans = sentence_ranges(src)
        self.assertEqual([src[a:b] for a, b in spans],
                         ["كیفیت ۴٫۲ بود.", "میزان منفی ۲٫۵ بود؟", "پایانی"])
        self.assertIn("کیفیت", tokens(src))
        self.assertIn("4", tokens(src))
        self.assertIn("منفی", tokens(src))
        for arm in ARMS:
            proposal = choose(src, "میزان منفی چند بود؟", arm)
            self.assertEqual(src[proposal.start:proposal.end], "میزان منفی ۲٫۵ بود؟")

    def test_conflicting_sentences_lower_confidence(self):
        ctx = "مقدار جریان دستگاه ۳ بود. مقدار جریان دستگاه ۴ بود."
        q = "مقدار جریان دستگاه چند بود؟"
        literal = choose(ctx, q, "literal")
        contrast = choose(ctx, q, "distinctive_contrast")
        self.assertEqual(literal.score, 1)
        self.assertEqual(contrast.score, .5)
        self.assertIsNone(choose(ctx, "وزن بسته چیست؟", "literal"))

    def test_strict_span_and_no_answer(self):
        data = cases(make_articles()[:1])
        positive, negative = data
        hit = choose(positive["context"], positive["question"], "literal")
        self.assertEqual(grade(positive, hit, 0), "witness_match")
        self.assertEqual(grade(negative, hit, 0), "false_answer")
        self.assertEqual(grade(positive, hit, None), "false_abstention")
        self.assertEqual(grade(negative, None, 0), "correct_abstention")
        wrong = choose(positive["context"], "گروه دیگر نتیجه", "literal")
        self.assertEqual(grade(positive, wrong, 0), "wrong_witness")
        self.assertEqual(grade({**positive, "spans": ()}, hit, 0), "reference_unmapped")
        report = evaluate([(positive, hit), (negative, hit)], 0, details=True)
        self.assertEqual(report["unsupported"], 1)
        self.assertEqual(report["witness_match"], 1)
        self.assertNotIn("context", report["cases"][0])
        self.assertNotIn("question", report["cases"][0])

    def test_calibration_prefers_no_unsupported_not_all_answer(self):
        positive, negative = cases(make_articles()[:1])
        hit = choose(positive["context"], positive["question"], "literal")
        rows = [(positive, hit), (negative, hit)]
        frozen = calibrate(rows)
        self.assertIn(frozen["cutoff"], GRID)
        self.assertEqual(frozen["dev"]["unsupported"], 0)
        self.assertEqual(frozen["dev"]["false_abstention"], 1)

    def test_group_disjoint_and_prior_excluded(self):
        articles = make_articles()
        splits = groups(articles)
        self.assertEqual([len(splits[k]) for k in splits], [16, 16, 16])
        prior = {a["title"] for a in splits["excluded_prior"]}
        self.assertFalse(prior & {a["title"] for a in splits["holdout"] + splits["dev"]})
        splits["holdout"][0]["paragraphs"][0]["context"] = splits["dev"][0]["paragraphs"][0]["context"]
        with self.assertRaisesRegex(ValueError, "cross_split_context_overlap"):
            groups(articles)

    def test_freeze_and_holdout_not_retuned(self):
        data = make_articles()
        a = run(data)
        splits = groups(data)
        # Alter holdout gold only; frozen DEV calibration must be invariant.
        for article in splits["holdout"]:
            article["paragraphs"][0]["qas"][0]["answers"] = []
        splits["holdout"][0]["paragraphs"][0]["qas"][0]["answers"] = [
            {"text": "منفی ۲٫۵", "answer_start": splits["holdout"][0]["paragraphs"][0]["context"].index("منفی ۲٫۵")}]
        b = run(data)
        self.assertEqual(a["frozen_sha256"], b["frozen_sha256"])
        self.assertGreater(b["holdout"]["literal"]["reference_unmapped"], 0)
        self.assertEqual(a["holdout"]["literal"]["reference_unmapped"], 0)

    def test_source_digest_fail_closed(self):
        with TemporaryDirectory() as work:
            path = Path(work) / "validation.json"
            path.write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "pin_mismatch"):
                read_source(path)


if __name__ == "__main__":
    unittest.main()
