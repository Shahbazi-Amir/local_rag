import copy
import unittest

from q04_pquad_supervised import (
    ARMS, FOLDS, RANK_FEATURES, VERIFY_FEATURES, Linear, calibrate, correct, features,
    fingerprint, fit, fit_rank, oof_rank_verifier, parse, prepare, prepare_cases, proposal, run,
)
from q04_pquad_witness import Witness

FIXTURE_RANGES = {"excluded_prior": (0, 2), "train": (2, 10), "calibration": (10, 12),
                  "holdout": (12, 14), "reserved": (14, 16)}


def articles():
    result = []
    for i in range(16):
        context = f"در آزمایش {i} مقدار جریان منفی ۲٫۵ آمپر ثبت شد. دمای هوا ۱۸ درجه بود."
        answer = "منفی ۲٫۵ آمپر"
        result.append({"title": f"عنوان {i}", "paragraphs": [{"context": context, "qas": [
            {"id": f"{i}-a", "question": "مقدار جریان چند آمپر ثبت شد؟", "is_impossible": False,
             "answers": [{"text": answer, "answer_start": context.index(answer)}]},
            {"id": f"{i}-b", "question": "رنگ دستگاه چه بود؟", "is_impossible": True, "answers": []},
        ]}]})
    return result


class SupervisedWitnessTests(unittest.TestCase):
    def test_feature_label_independent_exact_range(self):
        quote = "مقدار جريان منفی ۲٫۵ آمپر بود. دما ۱۸ درجه بود."
        f = features(quote, "مقدار جریان چند آمپر بود؟")
        self.assertEqual(len(f), 2)
        self.assertEqual(quote[f[0][0]:f[0][1]], "مقدار جريان منفی ۲٫۵ آمپر بود.")
        self.assertTrue(all(len(x) == len(RANK_FEATURES) for _, _, x in f))
        self.assertTrue(all(0 <= v <= 1 for _, _, x in f for v in x))
        self.assertGreater(f[0][2][0], f[1][2][0])
        ranked = Linear((1.,) + (0.,) * (len(RANK_FEATURES) - 1), 0.)
        w, vf = proposal(ranked, f)
        self.assertEqual((w.start, w.end), (f[0][0], f[0][1]))
        self.assertEqual(len(vf), len(VERIFY_FEATURES))

    def test_fit_deterministic_learns_and_fails_closed(self):
        rows = [((0., 0.), 0), ((.1, 0.), 0), ((1., 1.), 1), ((.9, 1.), 1)]
        a, b = fit(rows, 2), fit(rows, 2)
        self.assertGreater(a.score((1., 1.)), a.score((0., 0.)))
        self.assertEqual(fingerprint(a), fingerprint(b))
        with self.assertRaisesRegex(ValueError, "both_classes"):
            fit(rows[:2], 2)
        with self.assertRaisesRegex(ValueError, "invalid_features"):
            fit([((2., 0.), 1), ((0., 0.), 0)], 2)

    def test_reserved_and_previous_group_isolation(self):
        data = articles()
        plan, groups, _ = prepare(data, ranges=FIXTURE_RANGES)
        used = set(groups["train"] + groups["calibration"] + groups["holdout"])
        self.assertFalse(used & set(groups["excluded_prior"] + groups["reserved"]))
        from q04_pquad_witness import digest
        reserved = set(groups["reserved"])
        for article in data:
            if digest(article["title"].encode()) in reserved:
                article["paragraphs"] = None  # touching reserved content would fail
        prepare(data, ranges=FIXTURE_RANGES)
        self.assertEqual(len(plan["train"]), 16)

    def test_duplicate_context_excluded_before_labels(self):
        data = articles()
        _, groups, _ = prepare(data, ranges=FIXTURE_RANGES)
        from q04_pquad_witness import digest
        byhash = {digest(a["title"].encode()): a for a in data}
        a = byhash[groups["excluded_prior"][0]]["paragraphs"][0]
        b = byhash[groups["train"][0]]["paragraphs"][0]
        b["context"], b["qas"] = a["context"], None  # should never read duplicate labels
        plan, _, skipped = prepare(data, ranges=FIXTURE_RANGES)
        self.assertEqual(skipped["train"]["duplicate_contexts_excluded"], 1)
        self.assertEqual(len(plan["train"]), 14)

    def test_oof_verifier_has_disjoint_training_groups(self):
        plan, groups, _ = prepare(articles(), ranges=FIXTURE_RANGES)
        train = prepare_cases(parse(plan["train"]))
        rank, verifier, folds, rank_counts, verify_counts = oof_rank_verifier(train, groups["train"])
        self.assertEqual(len(rank.weights), len(RANK_FEATURES))
        self.assertEqual(len(verifier.weights), len(VERIFY_FEATURES))
        self.assertEqual(len(folds), FOLDS)
        self.assertEqual(sum(f["cases"] for f in folds), len(train))
        self.assertEqual(set(verify_counts), {0, 1})
        self.assertGreater(rank_counts[1], 0)
        for f in folds:
            self.assertFalse(set(f["train_groups"]) & set(f["validation_groups"]))

    def test_unmapped_positive_not_fitted_as_negative(self):
        plan, _, _ = prepare(articles(), ranges=FIXTURE_RANGES)
        train = parse(plan["train"])
        positive = next(c for c in train if c["spans"])
        invalid = {**positive, "spans": ()}
        _, with_invalid = fit_rank(prepare_cases(train + [invalid]))
        _, original = fit_rank(prepare_cases(train))
        self.assertEqual(with_invalid, original)
        self.assertEqual(correct(positive, *positive["spans"][0]), 1)

    def test_calibration_false_witness_never_preferred(self):
        plan, _, _ = prepare(articles(), ranges=FIXTURE_RANGES)
        pos, neg = sorted(parse(plan["train"][:2]), key=lambda c: c["impossible"])
        lo, hi = pos["spans"][0]
        same = Witness(lo, hi, .6)
        result = calibrate([(pos, same), (neg, same)])
        self.assertEqual(result["metrics"]["unsupported"], 0)
        self.assertEqual(result["metrics"]["witness_match"], 0)

    def test_holdout_mutation_has_no_effect_on_freeze(self):
        data = articles()
        first = run(data, ranges=FIXTURE_RANGES)
        _, groups, _ = prepare(data, ranges=FIXTURE_RANGES)
        from q04_pquad_witness import digest
        changed = copy.deepcopy(data)
        for article in changed:
            if digest(article["title"].encode()) in groups["holdout"]:
                article["paragraphs"][0]["qas"][0]["answers"] = []
        second = run(changed, ranges=FIXTURE_RANGES)
        self.assertEqual(first["frozen_sha256"], second["frozen_sha256"])
        for arm in ARMS:
            self.assertEqual(first["holdout"][arm]["reference_unmapped"], 0)
            self.assertGreater(second["holdout"][arm]["reference_unmapped"], 0)
            self.assertNotIn("context", first["holdout"][arm]["cases"][0])
            self.assertNotIn("question", first["holdout"][arm]["cases"][0])


if __name__ == "__main__":
    unittest.main()
