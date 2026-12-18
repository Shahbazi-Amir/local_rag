import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from q04_persianqa_audit import Index, label_status, make_split, norm, passages, read_pinned


def article(i, title=None, context=None, question=None):
    text = context or f"زمینه مستقل برای نمونه شماره {i}."
    return {"title": title or f"موضوع {i}", "paragraphs": [{"context": text, "qas": [
        {"id": i, "question": question or f"پرسش اختصاصی {i} چیست؟",
         "is_impossible": False, "answers": [{"text": text[:4], "answer_start": 0}]}]}]}


class NoGold(dict):
    def __getitem__(self, key):
        if key in {"answers", "is_impossible"}:
            raise AssertionError("label read during membership freeze")
        return super().__getitem__(key)

    def get(self, key, *default):
        if key in {"answers", "is_impossible"}:
            raise AssertionError("label read during membership freeze")
        return super().get(key, *default)


class PersianQAAuditTests(unittest.TestCase):
    def test_pins(self):
        raw = json.dumps({"data": [article(1)]}).encode()
        pin = {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
               "git_blob": hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()}
        with tempfile.TemporaryDirectory() as work:
            file = Path(work) / "data.json"
            file.write_bytes(raw)
            self.assertEqual(read_pinned(file, pin), [article(1)])
            with self.assertRaises(ValueError):
                read_pinned(file, {**pin, "git_blob": "0" * 40})

    def test_normalization(self):
        self.assertEqual(norm("عليّ‌ كاظم، ۱۲۳"), norm("علی کاظم 123"))

    def test_prior_group_title_and_transitive_context(self):
        long = " ".join(f"واژه{i}" for i in range(32))
        old = [article(99, "قبلی", long)]
        new = [article(1, "تازه", long + " دنباله تازه"),
               article(2, "تازه", "متن کاملا دیگر"),
               article(3, "قبلي", "جدا"), article(4), article(5), article(6)]
        audit, _, _ = make_split(new, old, 1, 1)
        self.assertEqual(audit["excluded_prior_groups"], 2)
        self.assertEqual(audit["case_exclusions_exclusive"]["prior_group_overlap"], 3)
        self.assertEqual(audit["passages_matching_prior"]["prior_near_context"], 1)

    def test_internal_duplicate_context_stays_together(self):
        text = " ".join(f"کلمه{i}" for i in range(30))
        new = [article(1, context=text), article(2, context=text),
               article(3, context=text + " پایان"), article(4), article(5)]
        audit, manifest, split = make_split(new, [], 1, 1)
        names = {q["id"]: name for name, pairs in split.items() for _, q in pairs}
        self.assertEqual(names[1], names[2])
        self.assertEqual(names[2], names[3])
        self.assertEqual(audit["source_component_groups"], 3)

    def test_question_duplicate_excluded_and_empty(self):
        new = [article(1, question="همان پرسش؟"), article(2, question="همان پرسش"),
               article(3, question="قبلاً پرسیده شده"), article(4, question="؟"),
               article(5), article(6)]
        old = [article(7, question="قبلا پرسیده شده")]
        audit, _, _ = make_split(new, old, 1, 1)
        self.assertEqual(audit["case_exclusions_exclusive"], {
            "source_repeated_question": 2, "prior_question_overlap": 1,
            "source_empty_normalized_question": 1})

    def test_freeze_is_label_blind_and_order_independent(self):
        source = [article(i) for i in range(10)]
        before = make_split(source, [], 2, 2)[1]
        mutated = copy.deepcopy(source)
        for a in mutated:
            qa = a["paragraphs"][0]["qas"][0]
            qa["answers"] = []
            qa["is_impossible"] = True
            a["paragraphs"][0]["qas"][0] = NoGold(qa)
        after = make_split(list(reversed(mutated)), [], 2, 2)[1]
        self.assertEqual(before, after)
        hashed = [case for groups in before.values() for g in groups for case in g["cases"]]
        self.assertEqual(len(hashed), len(set(hashed)))

    def test_strict_spans_and_negatives(self):
        context = "الف ب"
        for qa, expected in [
            ({"is_impossible": False, "answers": [{"text": "ب", "answer_start": 4}]}, "positive_valid"),
            ({"is_impossible": False, "answers": [{"text": "ب", "answer_start": 3}]}, "positive_invalid_span"),
            ({"is_impossible": False, "answers": [{"text": "ب", "answer_start": 4, "answer_end": 4}]}, "positive_conflicting_end"),
            ({"is_impossible": False, "answers": []}, "positive_no_gold"),
            ({"is_impossible": True, "answers": []}, "negative_valid"),
            ({"is_impossible": True, "answers": [{"text": "ب"}]}, "negative_conflicting_gold"),
            ({"is_impossible": "false", "answers": []}, "invalid_schema"),
        ]:
            with self.subTest(expected=expected):
                self.assertEqual(label_status(context, qa), expected)

    def test_fail_closed_on_insufficient_groups_or_invalid_ids(self):
        with self.assertRaises(ValueError):
            make_split([article(1)], [], 1, 1)
        with self.assertRaises(ValueError):
            passages([article(1), article(1, title="متفاوت")])


if __name__ == "__main__":
    unittest.main()
